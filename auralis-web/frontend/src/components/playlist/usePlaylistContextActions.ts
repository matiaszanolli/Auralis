import { useMemo, useRef, useEffect } from 'react';
import { getPlaylistContextActions } from '@/components/shared/ContextMenu';
import { useToast } from '@/components/shared/Toast';
import { usePlaybackControls } from '@/contexts/PlaybackSessionContext';
import { useQueueMutations } from '@/hooks/player/useQueueMutations';
import * as playlistService from '@/services/playlistService';
import { failureMessage } from '@/utils/errorGuards';
import { isAbortError } from '@/utils/errorGuards';

interface UsePlaylistContextActionsProps {
  playlist: playlistService.Playlist | null;
  onPlaylistSelect?: (playlistId: number) => void;
  onDelete: (playlistId: number, playlistName: string) => void;
  onEdit: (playlist: playlistService.Playlist) => void;
}

/**
 * usePlaylistContextActions - Generates context menu actions for playlist
 *
 * Creates playlist actions with toast notifications and callbacks.
 * Memoized to prevent unnecessary re-renders.
 */
export const usePlaylistContextActions = ({
  playlist,
  onPlaylistSelect,
  onDelete,
  onEdit,
}: UsePlaylistContextActionsProps) => {
  const { info, error: errorToast } = useToast();
  const { setQueue } = useQueueMutations();
  const { startTrack } = usePlaybackControls();

  // Abort in-flight playlist fetch on unmount (#6404).
  const getPlaylistControllerRef = useRef<AbortController | null>(null);
  useEffect(() => {
    return () => {
      getPlaylistControllerRef.current?.abort();
    };
  }, []);

  return useMemo(() => {
    if (!playlist) return [];

    return getPlaylistContextActions({
      onPlay: async () => {
        // Fetch the playlist's tracks, replace the queue, then start the
        // first track (#4040 — previously a stub that only toasted/navigated).
        getPlaylistControllerRef.current?.abort();
        getPlaylistControllerRef.current = new AbortController();
        const controller: AbortController | null = getPlaylistControllerRef.current;
        try {
          const full = await playlistService.getPlaylist(playlist.id, controller!.signal);
          const tracks = full.tracks ?? [];
          if (tracks.length === 0) {
            info(`Playlist "${playlist.name}" has no tracks`);
            return;
          }

          // setQueue dispatches the Redux queue action AND posts to the backend.
          await setQueue(tracks, 0);
          // Begin through the shared session so enabled/preset/intensity remain
          // live and the UI does not report success before stream confirmation
          // (#4812/#4813/#4829).
          await startTrack(tracks[0].id);

          if (onPlaylistSelect) {
            onPlaylistSelect(playlist.id);
          }
        } catch (err) {
          if (isAbortError(err)) return; // aborted — don't toast
          console.error('Failed to play playlist:', err);
          errorToast(failureMessage(`Failed to play playlist "${playlist.name}"`, err));
        } finally {
          if (getPlaylistControllerRef.current === controller) {
            getPlaylistControllerRef.current = null;
          }
        }
      },
      onEdit: () => {
        onEdit(playlist);
      },
      onDelete: () => {
        onDelete(playlist.id, playlist.name);
      },
    });
  }, [playlist, onPlaylistSelect, onDelete, onEdit, info, errorToast, setQueue, startTrack]);
};
