import { useCallback, useMemo, useRef, useState } from 'react';
import { post, del } from '@/utils/apiRequest';
import { ENDPOINTS } from '@/config/api';
import { useToast } from '@/components/shared/Toast';
import { addTracksToPlaylist } from '@/services/playlistService';
import { addTracksToQueue } from '@/services/queueService';
import { failureMessage } from '@/utils/errorGuards';

interface UseBatchOperationsProps {
  selectedTracks: Set<number>;
  selectedCount: number;
  onFetchTracks: () => Promise<void>;
  onClearSelection: () => void;
  /**
   * The tracks the selection indexes into. Only `id` and `favorite` are read —
   * `handleBulkToggleFavorite` needs each track's current favorite state to
   * pick POST (set) vs DELETE (clear), since the backend has no toggle
   * endpoint (#5118). Omitted/unknown tracks are treated as not-favorited,
   * which degrades to the previous set-only behaviour rather than throwing.
   */
  tracks?: readonly { id: number; favorite?: boolean }[];
}

/**
 * Report the outcome of a batch operation via toast.
 * Shows success if all passed, error if all failed, or a partial message otherwise.
 * An all-failed batch names the first rejection's reason (#6452).
 */
function reportBatchResult(
  results: PromiseSettledResult<unknown>[],
  successMsg: (n: number) => string,
  failMsg: string,
  toastSuccess: (msg: string) => void,
  toastError: (msg: string) => void
): void {
  const succeeded = results.filter(r => r.status === 'fulfilled').length;
  const failed = results.filter(r => r.status === 'rejected').length;

  if (failed === 0) {
    toastSuccess(successMsg(succeeded));
  } else if (succeeded === 0) {
    const firstRejection = results.find((r): r is PromiseRejectedResult => r.status === 'rejected');
    toastError(failureMessage(failMsg, firstRejection?.reason));
  } else {
    toastError(`${successMsg(succeeded)} — ${failed} failed`);
  }
}

export const useBatchOperations = ({
  selectedTracks,
  selectedCount,
  onFetchTracks,
  onClearSelection,
  tracks,
}: UseBatchOperationsProps) => {
  const { success, error } = useToast();

  // In-flight guard (#4443): bulk handlers fire N concurrent requests; a quick
  // double-click (or an interaction while a prior toast lingers) previously
  // fired a second full batch — duplicate favorite flips / queue insertions.
  // The ref blocks re-entrancy synchronously (state updates are async); the
  // state drives the toolbar's disabled UI.
  const isSubmittingRef = useRef(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const runExclusive = useCallback(async (op: () => Promise<void>): Promise<void> => {
    if (isSubmittingRef.current) return; // re-entrant call while a batch is in flight → no-op
    isSubmittingRef.current = true;
    setIsSubmitting(true);
    try {
      await op();
    } finally {
      isSubmittingRef.current = false;
      setIsSubmitting(false);
    }
  }, []);

  const handleBulkAddToQueue = useCallback(() => runExclusive(async () => {
    const trackIds = Array.from(selectedTracks);
    // #5651: one batch request, not N concurrent single-adds. Each single-add
    // awaited its DB lookup before taking the engine lock, so N parallel
    // requests appended in thread-pool completion order — the queue order was
    // not the selection order — and broadcast N whole-queue updates. The
    // batch endpoint appends in `trackIds` order under one lock, one
    // broadcast. Order still matters for favorites/remove, so those keep
    // their fan-out.
    if (trackIds.length === 0) {
      onClearSelection();
      return;
    }

    let result: Awaited<ReturnType<typeof addTracksToQueue>>;
    try {
      result = await addTracksToQueue(trackIds);
    } catch (err) {
      error(failureMessage('Failed to add tracks to queue', err));
      return;
    }

    const skipped = result.requested_count - result.added_count;
    if (skipped > 0) {
      error(`Added ${result.added_count} track${result.added_count !== 1 ? 's' : ''} to queue — ${skipped} not found`);
    } else {
      success(`Added ${result.added_count} track${result.added_count !== 1 ? 's' : ''} to queue`);
    }

    onClearSelection();
  }), [runExclusive, selectedTracks, onClearSelection, success, error]);

  const handleBulkAddToPlaylist = useCallback((playlistId: number, playlistName: string) => runExclusive(async () => {
    const trackIds = Array.from(selectedTracks);
    try {
      const addedCount = await addTracksToPlaylist(playlistId, trackIds);
      if (addedCount === trackIds.length) {
        success(`Added ${addedCount} track${addedCount !== 1 ? 's' : ''} to "${playlistName}"`);
      } else if (addedCount === 0) {
        error(`Failed to add tracks to "${playlistName}"`);
      } else {
        error(`Added ${addedCount} of ${trackIds.length} tracks to "${playlistName}"`);
      }
    } catch (err) {
      error(failureMessage(`Failed to add tracks to "${playlistName}"`, err));
    }

    onClearSelection();
  }), [runExclusive, selectedTracks, onClearSelection, success, error]);

  // Bulk remove is only wired for the favourites context — non-favourites
  // library removal has no backend deletion route yet (fixes #4240; the
  // toolbar's Remove button is hidden outside favourites so this branch
  // is unreachable rather than a silent no-op toast).
  const handleBulkRemove = useCallback(() => runExclusive(async () => {
    if (!confirm(`Remove ${selectedCount} tracks?`)) {
      return;
    }

    const trackIds = Array.from(selectedTracks);
    const results = await Promise.allSettled(
      trackIds.map(trackId => del(ENDPOINTS.TRACK_FAVORITE(trackId)))
    );

    reportBatchResult(
      results,
      n => `Removed ${n} track${n !== 1 ? 's' : ''} from favorites`,
      'Failed to remove tracks from favorites',
      success,
      error
    );

    onClearSelection();
    await onFetchTracks();
  }), [runExclusive, selectedTracks, selectedCount, onClearSelection, onFetchTracks, success, error]);

  const handleBulkToggleFavorite = useCallback(() => runExclusive(async () => {
    const trackIds = Array.from(selectedTracks);

    // #5118: POST sets favorite=true and DELETE sets it false — neither reads
    // prior state, so there is no toggle endpoint to call. Unconditionally
    // POSTing meant un-favoriting silently no-opped server-side while the
    // toast reported success. Flip each track against its own current state,
    // matching the single-track heart in useAlbumDetails.
    const favoriteById = new Map(tracks?.map(t => [t.id, t.favorite === true]));
    const results = await Promise.allSettled(
      trackIds.map(trackId =>
        favoriteById.get(trackId)
          ? del(ENDPOINTS.TRACK_FAVORITE(trackId))
          : post(ENDPOINTS.TRACK_FAVORITE(trackId))
      )
    );

    reportBatchResult(
      results,
      n => `Toggled favorite for ${n} track${n !== 1 ? 's' : ''}`,
      'Failed to toggle favorites',
      success,
      error
    );

    onClearSelection();
    await onFetchTracks();
  }), [runExclusive, selectedTracks, tracks, onClearSelection, onFetchTracks, success, error]);

  return useMemo(() => ({
    handleBulkAddToQueue,
    handleBulkAddToPlaylist,
    handleBulkRemove,
    handleBulkToggleFavorite,
    isSubmitting,
  }), [handleBulkAddToQueue, handleBulkAddToPlaylist, handleBulkRemove, handleBulkToggleFavorite, isSubmitting]);
};
