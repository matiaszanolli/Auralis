import * as playlistService from '@/services/playlistService';
import { PlaylistDialog } from './PlaylistDialog';
import { TrackCountNote } from './TrackCountNote';
import { usePlaylistForm } from './usePlaylistForm';

interface CreatePlaylistDialogProps {
  open: boolean;
  onClose: () => void;
  onPlaylistCreated?: (playlist: playlistService.Playlist) => void;
  initialTrackIds?: number[];
}

/**
 * CreatePlaylistDialog - Dialog for creating new playlists
 *
 * @example
 * <CreatePlaylistDialog
 *   open={dialogOpen}
 *   onClose={() => setDialogOpen(false)}
 *   onPlaylistCreated={onRefresh}
 *   initialTrackIds={selectedTrackIds}
 * />
 */
export const CreatePlaylistDialog = ({
  open,
  onClose,
  onPlaylistCreated,
  initialTrackIds,
}: CreatePlaylistDialogProps) => {
  const form = usePlaylistForm({
    action: 'create',
    submit: (fields) =>
      playlistService.createPlaylist({ ...fields, track_ids: initialTrackIds }),
    onSubmitted: onPlaylistCreated,
    onClose,
  });

  return (
    <PlaylistDialog
      open={open}
      title="Create New Playlist"
      submitLabel="Create Playlist"
      busyLabel="Creating..."
      form={form}
      note={
        initialTrackIds?.length ? (
          <TrackCountNote count={initialTrackIds.length} suffix="will be added to this playlist" />
        ) : null
      }
    />
  );
};

export default CreatePlaylistDialog;
