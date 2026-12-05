/**
 * useMetadataForm Hook
 *
 * Manages metadata form state and operations:
 * - Fetch metadata from API
 * - Update metadata fields
 * - Save metadata with validation
 * - Handle loading/error/success states
 */

import { useState, useEffect, useRef } from 'react';
import { isAbortError } from '@/utils/errorGuards';
import { get, put, APIRequestError } from '@/utils/apiRequest';

export interface MetadataFields {
  title?: string;
  artist?: string;
  album?: string;
  albumartist?: string;
  year?: number | string;
  genre?: string;
  track?: number | string;
  disc?: number | string;
  comment?: string;
  bpm?: number | string;
  composer?: string;
  publisher?: string;
}

interface TrackMetadataResponse {
  metadata: MetadataFields | null;
}

/** The form reads `data.metadata`: an object, or null for a track with no tags (#6454). */
function isTrackMetadataResponse(v: unknown): v is TrackMetadataResponse {
  if (!v || typeof v !== 'object' || !('metadata' in v)) return false;
  const { metadata } = v as { metadata: unknown };
  return metadata === null || (typeof metadata === 'object' && !Array.isArray(metadata));
}

/**
 * Message to show for a failed request (#5019).
 *
 * The shared transport throws instead of returning a response to branch on, so
 * each call site that used to read `response.ok` maps the thrown error back to
 * the string it showed before: the backend's `detail` when there is one (what
 * the PUT path already did), the generic fallback for a `detail`-less HTTP
 * failure, and the underlying message for a transport failure (network error or
 * timeout, both statusCode 0).
 */
const messageFor = (err: unknown, fallback: string): string => {
  if (err instanceof APIRequestError) {
    return err.detail ?? (err.statusCode === 0 ? err.message : fallback);
  }
  return err instanceof Error ? err.message : fallback;
};

export const useMetadataForm = (
  trackId: number,
  initialMetadata?: MetadataFields,
  onSave?: (trackId: number, metadata: MetadataFields) => void
) => {
  const [metadata, setMetadata] = useState<MetadataFields>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  // #4175: cancel an in-flight PUT on unmount so saveMetadata never runs
  // setSuccess/setSaving/setError on a dead hook (and a reopened dialog can't
  // race a stale save). Mirrors the GET path's controller (#3601).
  const saveAbortRef = useRef<AbortController | null>(null);

  // What the server returned, so save can tell an untouched field from an edited
  // one. year and bpm arrive as raw tag text ("2020-05-01", "128.5") but the PUT
  // contract only carries integers, so re-sending an untouched one rewrote the
  // tag in the audio file as "2020" / "128" on every save (#5953).
  const loadedRef = useRef<MetadataFields>({});
  useEffect(() => () => saveAbortRef.current?.abort(), []);

  // #3601: AbortController on metadata fetch so unmount cancels the request
  // and we don't setState on a dead component. Also #3643: shape-guard the
  // response and surface an error instead of silently populating empty form
  // fields when the payload doesn't match { metadata: {...} }.
  useEffect(() => {
    if (!trackId) return;
    if (initialMetadata) {
      loadedRef.current = initialMetadata;
      setMetadata(initialMetadata);
      return;
    }

    const controller = new AbortController();
    const run = async () => {
      setLoading(true);
      setError(null);
      try {
        // #5019: shared transport — composes DEFAULT_TIMEOUT_MS with the
        // unmount signal, where the raw fetch() had cancellation but no bound.
        const data = await get<TrackMetadataResponse>(`/api/metadata/tracks/${trackId}`, {
          signal: controller.signal,
          validate: isTrackMetadataResponse,
        });
        if (controller.signal.aborted) return;
        const loaded = data.metadata ?? {};
        loadedRef.current = loaded;
        setMetadata(loaded);
      } catch (err) {
        // apiRequest rejects with an AbortError once the caller has cancelled (#5653, #6450).
        if (isAbortError(err)) return;
        console.error('Error fetching metadata:', err);
        setError(messageFor(err, 'Failed to fetch metadata'));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    };
    run();
    return () => controller.abort();
  }, [trackId, initialMetadata]);

  const updateField = (field: keyof MetadataFields, value: string) => {
    setMetadata((prev) => ({
      ...prev,
      [field]: value,
    }));
  };

  const saveMetadata = async () => {
    setSaving(true);
    setError(null);
    setSuccess(false);

    // Abort any prior in-flight save and track this one so unmount cancels it.
    saveAbortRef.current?.abort();
    const controller = new AbortController();
    saveAbortRef.current = controller;

    try {
      // Filter out empty values and convert numbers
      const updates: Partial<MetadataFields> = {};
      Object.entries(metadata).forEach(([key, value]) => {
        if (value !== undefined && value !== '') {
          // Convert numeric fields
          if (['year', 'track', 'disc', 'bpm'].includes(key)) {
            // An untouched year/bpm the integer contract cannot carry (a full
            // date, a fractional BPM) stays as it is in the file (#5953).
            const original = loadedRef.current[key as keyof MetadataFields];
            if (
              (key === 'year' || key === 'bpm') &&
              String(value) === String(original ?? '') &&
              !/^\d+$/.test(String(value).trim())
            ) {
              return;
            }
            const num = parseInt(String(value), 10);
            if (!isNaN(num)) {
              (updates as Record<string, string | number>)[key] = num;
            }
          } else {
            (updates as Record<string, string | number>)[key] = value;
          }
        }
      });

      if (Object.keys(updates).length === 0) {
        setError('No changes to save');
        setSaving(false);
        return;
      }

      // #5019: shared transport — same cancellation as before, plus the
      // DEFAULT_TIMEOUT_MS bound the raw fetch() lacked.
      await put(`/api/metadata/tracks/${trackId}`, updates as Record<string, unknown>, {
        signal: controller.signal,
      });

      // Bail before any setState if the dialog closed mid-request.
      if (controller.signal.aborted) return false;
      setSuccess(true);

      // Call onSave callback if provided
      if (onSave) {
        onSave(trackId, updates);
      }

      return true;
    } catch (err) {
      // Aborted by unmount — not user-facing; apiRequest rejects with an AbortError (#5653, #6450).
      if (isAbortError(err)) return false;
      console.error('Error saving metadata:', err);
      setError(messageFor(err, 'Failed to save metadata'));
      return false;
    } finally {
      if (!controller.signal.aborted) setSaving(false);
    }
  };

  return {
    metadata,
    loading,
    saving,
    error,
    success,
    updateField,
    saveMetadata,
    setSuccess,
    setError,
  };
};
