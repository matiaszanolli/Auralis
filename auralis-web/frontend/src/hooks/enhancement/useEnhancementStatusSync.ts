/**
 * useEnhancementStatusSync - keeps an EnhancementState in step with the server.
 *
 * Split out of useEnhancementControl.ts (#5840): the initial status GET (with
 * its module-level in-flight dedup) and the `enhancement_settings_changed`
 * WebSocket subscription.
 *
 * @module hooks/enhancement/useEnhancementStatusSync
 */

import { retryTransient } from '@/utils/retryTransient';
import { isAbortError } from '@/utils/errorGuards';
import { useCallback, useEffect, useRef, type Dispatch, type SetStateAction } from 'react';
import { useRestAPI } from '@/hooks/api/useRestAPI';
import { useWebSocketMessages } from '@/hooks/websocket/useWebSocketMessages';
import { isExternalChange, oncePerMessage } from './enhancementBroadcastReissue';
import type { EnhancementState } from './enhancementState';
import { isEnhancementStatusShape } from '@/api/responseGuards';
import type { ResponseValidationOptions } from '@/hooks/api/useRestAPI';

// Module-level in-flight dedup so multiple consumers mounting at once
// (EnhancementPane, Expanded, AlbumCharacterPane, ...) share a single GET to
// /api/player/enhancement/status instead of each firing their own (#3955).
// Only the in-flight promise is shared — it is cleared once settled, so a later
// mount re-fetches fresh state. The WS `enhancement_settings_changed` broadcast
// keeps every mounted consumer in sync after the initial load.
//
// The wire payload is EnhancementState minus lastUpdated — that field is set
// client-side by every consumer, so typing the fetch as the full state used to
// promise a `lastUpdated` the server never sends (#5637).
let _sharedStatusPromise: Promise<Omit<EnhancementState, 'lastUpdated'> | null> | null = null;

function _fetchEnhancementStatusOnce(
  getter: <T>(url: string, options?: ResponseValidationOptions<T>) => Promise<T | null>,
): Promise<Omit<EnhancementState, 'lastUpdated'> | null> {
  if (_sharedStatusPromise) {
    return _sharedStatusPromise;
  }
  // Validated: the fields go straight into state (#6454).
  const promise = getter<Omit<EnhancementState, 'lastUpdated'>>('/api/player/enhancement/status', {
    validate: isEnhancementStatusShape,
  })
    .finally(() => {
      // Clear once settled so the next (non-concurrent) mount fetches fresh.
      if (_sharedStatusPromise === promise) _sharedStatusPromise = null;
    });
  _sharedStatusPromise = promise;
  return promise;
}

// A POST and its echo have distinct object identities. Deduplicate across mounted controls.
let lastReissue: { server: string; revision: number } | undefined;

/** The broadcast's settings, as `onExternalChange` receives them. */
export type EnhancementSettingsChange = Partial<Pick<EnhancementState, 'enabled' | 'preset' | 'intensity'>>;

/**
 * `onExternalChange`: invoked with the broadcast's settings when the change
 * did NOT originate from this client's own REST commands (Settings saves,
 * another client). Both kinds of change need the active stream re-issued:
 * the loop stops when `enabled` flips false (#5864), and preset/intensity
 * are bound when the stream starts, so without a re-issue the running stream
 * and every later seek keep the old values (#5874).
 */
export function useEnhancementStatusSync(
  setState: Dispatch<SetStateAction<EnhancementState>>,
  onExternalChange?: (change: EnhancementSettingsChange) => void,
) {
  const { get } = useRestAPI();
  const getRef = useRef(get);
  getRef.current = get;

  const accepted = useRef<{ server: string; revision: number }>();
  const retired = useRef(new Set<string>());
  const acceptSnapshot = useCallback((value: unknown, source: 'ws' | 'post' | 'get' = 'post') => {
    if (!isEnhancementStatusShape(value) || value.revision === undefined || !value.server_instance_id) {
      // Do not let a late unversioned response displace a versioned snapshot.
      return accepted.current !== undefined;
    }
    const { revision, server_instance_id: server } = value;
    const previous = accepted.current;
    if (retired.current.has(server)) return true;
    if (previous && previous.server !== server) {
      if (source !== 'ws') return true;
      retired.current.add(previous.server);
    } else if (previous && revision <= previous.revision) {
      return true;
    }
    accepted.current = { server, revision };
    if (source !== 'get' && onExternalChange &&
        (lastReissue?.server !== server || revision > lastReissue.revision)) {
      lastReissue = { server, revision };
      onExternalChange(value);
    }
    setState({ ...value, lastUpdated: Date.now() });
    return true;
  }, [setState, onExternalChange]);

  /**
   * Subscribe to real-time enhancement setting changes via WebSocket
   */
  useWebSocketMessages(
    ['enhancement_settings_changed'],
    (message) => {
      if (acceptSnapshot(message.data, 'ws')) return;
      const enhancementMsg = message; // narrowed to EnhancementSettingsChangedMessage (#5636)

      // An externally-originated change (Settings save) must re-issue the
      // active stream (#5864, #5874). Local commands re-issue on their own,
      // so their confirmation broadcast is suppressed; several mounted
      // subscribers share one message instance, so the guard is once-per-
      // message. Runs BEFORE setState so the callback compares against the
      // prior state through its own refs.
      if (onExternalChange && isExternalChange()) {
        const { enabled, preset, intensity } = enhancementMsg.data;
        oncePerMessage(message, () => onExternalChange({ enabled, preset, intensity }));
      }

      setState((prevState) => ({
        ...prevState,
        enabled: enhancementMsg.data.enabled ?? prevState.enabled,
        preset: enhancementMsg.data.preset ?? prevState.preset,
        intensity: enhancementMsg.data.intensity ?? prevState.intensity,
        lastUpdated: Date.now(),
      }));
    }
  );

  /**
   * Fetch initial enhancement state on mount
   */
  useEffect(() => {
    let cancelled = false;
    const fetchInitialState = async () => {
      // Anything that writes the state - a WS broadcast or a local command - stamps lastUpdated.
      // The GET reports the server as of when it was asked, so it must not overwrite a newer write
      // that landed while it was in flight (#5655).
      const requestedAt = Date.now();
      try {
        // Shared module-level fetch — concurrent consumers dedupe to one GET (#3955). The GET
        // runs on whichever consumer mounted first; if that one unmounts mid-flight its hook
        // aborts the request, and everyone waiting on the shared promise sees the AbortError.
        // A consumer that is still mounted asks again with its own getter (#5655).
        let response;
        try {
          response = await retryTransient(() => _fetchEnhancementStatusOnce(getRef.current), {
            isCancelled: () => cancelled,
          });
        } catch (err) {
          if (cancelled || !isAbortError(err)) throw err;
          response = await _fetchEnhancementStatusOnce(getRef.current);
        }

        if (response && !cancelled && !acceptSnapshot(response, 'get')) {
          setState((prev) =>
            prev.lastUpdated > requestedAt
              ? prev
              : {
                  enabled: response.enabled,
                  preset: response.preset,
                  intensity: response.intensity,
                  lastUpdated: Date.now(),
                }
          );
        }
      } catch (err) {
        // An unmount (or a retry that was itself aborted) is not a failure.
        if (cancelled || isAbortError(err)) return;
        // Silently fail - user can still interact with defaults
        console.warn('Failed to fetch initial enhancement state:', err);
      }
    };

    fetchInitialState();
    return () => { cancelled = true; };
  }, [acceptSnapshot]);

  return acceptSnapshot;
}
