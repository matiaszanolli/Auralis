/**
 * useQueueFetch Hook
 * ~~~~~~~~~~~~~~~~~~
 *
 * Fetches the initial playback queue on mount and dispatches it into Redux.
 * Extracted from usePlaybackQueue (#4292) to give the fetch path its own
 * focused, independently-testable home.
 *
 * @module hooks/player/useQueueFetch
 */

import { useEffect } from 'react';
import { useDispatch, useStore } from 'react-redux';
import { useRestAPI } from '@/hooks/api/useRestAPI';
import { isQueueResponseShape } from '@/api/responseGuards';
import {
  setQueue as reduxSetQueue,
  setCurrentIndex as reduxSetCurrentIndex,
  setIsShuffled as reduxSetIsShuffled,
  setRepeatMode as reduxSetRepeatMode,
  isRepeatMode,
} from '@/store/slices/queueSlice';
import type { AppDispatch, RootState } from '@/store';
import { mapTrackInfoToTrack } from './trackInfoMapper';
import { retryTransient } from '@/utils/retryTransient';
import { reconcileQueueIndex } from './queueIndexReconciliation';
import type { QueueResponse } from '@/services/queueService';

/**
 * Fetch the current queue from the backend on mount and seed Redux with it.
 *
 * Gated on a per-effect `isActive` flag (fixes #3925): without it, React 18
 * Strict Mode's mount->cleanup->remount double-invoke fires two overlapping
 * requests, and whichever resolves last wins — a stale first response can
 * overwrite freshly-mounted Redux state if it resolves after the second.
 *
 * #6396: the engine's `current_index` can lag client navigation (the pointer
 * only moves on the next play command), so it is routed through
 * `reconcileQueueIndex` before being written to Redux — the same treatment
 * `useQueueSubscription` and `playerStateSnapshot` already apply. If the WS
 * subscription has already populated the queue, the GET is a stale snapshot
 * and is skipped entirely.
 */
export function useQueueFetch(): void {
  const { get } = useRestAPI();
  const dispatch = useDispatch<AppDispatch>();
  const store = useStore<RootState>();

  useEffect(() => {
    const initial = store.getState().queue;
    if (initial.tracks.length) return;
    let isActive = true;

    const fetchInitialQueue = async () => {
      try {
        // Typed as the wire shape (queueService.QueueResponse) so the fields
        // read directly — this used to be `get<Record<string, unknown>>` with
        // a per-field `as` before every read, which is how the phantom
        // is_shuffled/isShuffled keys survived for months (#4787/#5637).
        const response = await retryTransient(
          () => get<QueueResponse>('/api/player/queue', { validate: isQueueResponseShape }),
          { isCancelled: () => !isActive },
        );

        if (response && isActive) {
          // If the WS subscription already populated the queue, don't
          // overwrite it with the GET's potentially-stale snapshot (#6396).
          const live = store.getState();
          if (live.queue.orderVersion !== initial.orderVersion || live.queue.tracks.length) return;
          const playingTrackId = live.player?.currentTrack?.id;

          // Backend sends snake_case (#5009: mapped via the same helper
          // usePlayerStateSync uses, not a raw cast — the resulting Redux
          // queue.tracks entries are read as-is by the track_changed WS
          // handler, so a caller-mapped shape here directly determines what
          // that live path dispatches).
          const tracks = (response.tracks ?? []).map(mapTrackInfoToTrack);
          dispatch(reduxSetQueue(tracks));

          // #5601: engine current_index can lag client navigation. Reconcile
          // it against the playing track before writing Redux — same rule
          // useQueueSubscription and playerStateSnapshot already apply.
          const reconciled = reconcileQueueIndex(
            tracks,
            response.current_index ?? 0,
            playingTrackId,
          );
          if (reconciled != null) {
            dispatch(reduxSetCurrentIndex(reconciled));
          }

          // The backend (QueueManager.get_queue_info) emits only shuffle_enabled.
          dispatch(reduxSetIsShuffled(response.shuffle_enabled ?? false));
          const initialRepeatMode = isRepeatMode(response.repeat_mode)
            ? response.repeat_mode
            : 'off';
          dispatch(reduxSetRepeatMode(initialRepeatMode));
        }
      } catch (err) {
        // Silently fail - user can still interact with empty queue
        console.warn('Failed to fetch initial queue:', err);
      }
    };

    fetchInitialQueue();

    return () => {
      isActive = false;
    };
  }, [get, dispatch, store]);
}
