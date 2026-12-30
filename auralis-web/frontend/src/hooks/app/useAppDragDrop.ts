import { useCallback } from 'react';
import { DropResult } from '@hello-pangea/dnd';

import { get, post, put } from '@/utils/apiRequest';
import { isEditableQueue } from '@/api/responseGuards';
import { failureMessage } from '@/utils/errorGuards';

/**
 * Toast notification function signature.
 * Used to display feedback to the user about drag-drop operations.
 */
type ToastNotifier = (message: string) => void;

/**
 * Configuration for drag-drop API endpoints and error handling.
 */
export interface DragDropConfig {
  info: ToastNotifier;
  success: ToastNotifier;
  /** Failures: an error toast, not the informational one (#6452). */
  error: ToastNotifier;
}

/**
 * Custom hook to handle drag-and-drop operations for the Auralis player.
 * Manages:
 * - Adding tracks to queue
 * - Adding tracks to playlists
 * - Reordering queue items
 * - Reordering playlist items
 *
 * Makes appropriate API calls based on drop target and provides user feedback.
 *
 * @param config Configuration with toast notification functions
 * @returns Object with handleDragEnd callback
 *
 * @example
 * const { handleDragEnd } = useAppDragDrop({
 *   info: (msg) => showToast(msg),
 *   success: (msg) => showToast(msg, 'success'),
 *   error: (msg) => showToast(msg, 'error'),
 * });
 * // Use handleDragEnd in DragDropContext onDragEnd prop
 */
export const useAppDragDrop = ({ info, success, error }: DragDropConfig) => {
  const handleDragEnd = useCallback(
    async (result: DropResult) => {
      const { source, destination, draggableId } = result;

      // Dropped outside a valid droppable area
      if (!destination) {
        return;
      }

      // Dropped in the same position
      if (
        source.droppableId === destination.droppableId &&
        source.index === destination.index
      ) {
        return;
      }

      // Extract track ID from draggableId (format: "track-123")
      const trackId = parseInt(draggableId.replace('track-', ''), 10);
      // Each branch names its own action, so the toast reads "Failed to reorder
      // queue: <backend reason>" through the shared failureMessage (#3989, #6452).
      let failure = 'Failed to complete drag and drop operation';

      try {
        // A drag within one list reorders it; it must be tested before the drop-target
        // branches, which would otherwise treat "queue -> queue" as an add (#5189).
        if (destination.droppableId === source.droppableId) {
          if (source.droppableId === 'queue') {
            failure = 'Failed to reorder queue';
            await handleReorderQueue(trackId, source.index, destination.index, info);
          } else if (source.droppableId.startsWith('playlist-')) {
            const playlistId = parseInt(source.droppableId.replace('playlist-', ''), 10);
            failure = 'Failed to reorder playlist';
            await handleReorderPlaylist(playlistId, trackId, source.index, destination.index, info);
          }
        } else if (destination.droppableId === 'queue') {
          failure = 'Failed to add track to queue';
          await handleAddToQueue(trackId, destination.index, success);
        } else if (destination.droppableId.startsWith('playlist-')) {
          const playlistId = parseInt(destination.droppableId.replace('playlist-', ''), 10);
          failure = 'Failed to add track to playlist';
          await handleAddToPlaylist(trackId, playlistId, destination.index, success);
        }
      } catch (err) {
        console.error('Drag and drop error:', err);
        error(failureMessage(failure, err));
      }
    },
    [info, success, error]
  );

  return { handleDragEnd };
};

/**
 * Add a track to the queue at a specific position.
 */
async function handleAddToQueue(
  trackId: number,
  position: number,
  success: ToastNotifier
) {
  await post('/api/player/queue/add-track', { track_id: trackId, position });

  success(`Added track to queue at position ${position + 1}`);
}

/**
 * Add a track to a specific playlist.
 */
async function handleAddToPlaylist(
  trackId: number,
  playlistId: number,
  position: number,
  success: ToastNotifier
) {
  await post(`/api/playlists/${playlistId}/tracks/add`, { track_id: trackId, position });

  success('Added track to playlist');
}

/**
 * Reorder tracks within the queue.
 */
async function handleReorderQueue(
  trackId: number,
  fromIndex: number,
  toIndex: number,
  info: ToastNotifier
) {
  const queue = await get('/api/player/queue', { validate: isEditableQueue });
  if (!queue.revision || queue.tracks[fromIndex]?.id !== trackId) {
    throw new Error('Queue changed. Refresh before editing.');
  }
  await put(`/api/player/queue/move?revision=${encodeURIComponent(queue.revision)}`, {
    from_index: fromIndex, to_index: toIndex,
  });

  info('Queue reordered');
}

/**
 * Reorder tracks within a playlist.
 */
async function handleReorderPlaylist(
  playlistId: number,
  trackId: number,
  fromIndex: number,
  toIndex: number,
  info: ToastNotifier
) {
  const playlist = await get<{ revision: string; tracks: { id: number }[] }>(`/api/playlists/${playlistId}`);
  if (typeof playlist.revision !== 'string' || !playlist.revision || playlist.tracks[fromIndex]?.id !== trackId) {
    throw new Error('Playlist changed. Refresh before editing.');
  }
  await put(`/api/playlists/${playlistId}/tracks/reorder`, {
    expected_revision: playlist.revision,
    from_index: fromIndex,
    to_index: toIndex,
  });

  info('Playlist reordered');
}
