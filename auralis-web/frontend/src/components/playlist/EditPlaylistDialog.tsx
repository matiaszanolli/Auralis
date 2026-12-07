import * as playlistService from '@/services/playlistService';
import { PlaylistDialog } from './PlaylistDialog';
import { TrackCountNote } from './TrackCountNote';
import { usePlaylistForm } from './usePlaylistForm';

interface EditPlaylistDialogProps {
  open: boolean;
  onClose: () => void;
  playlist: playlistService.Playlist | null;
  onPlaylistUpdated?: () => void;
}

/**
 * EditPlaylistDialog - Dialog for editing playlist name and description
 *
 * @example
 * <EditPlaylistDialog
 *   open={dialogOpen}
 *   onClose={() => setDialogOpen(false)}
 *   playlist={selectedPlaylist}
 *   onPlaylistUpdated={onRefresh}
 * />
 */
export const EditPlaylistDialog = ({
  open,
  onClose,
  playlist,
  onPlaylistUpdated,
}: EditPlaylistDialogProps) => {
  const form = usePlaylistForm({
    playlist,
    action: 'update',
    submit: async (fields) => {
      if (playlist) await playlistService.updatePlaylist(playlist.id, fields);
    },
    onSubmitted: onPlaylistUpdated,
    onClose,
  });

  if (!playlist) return null;

  return (
    <PlaylistDialog
      open={open}
      title="Edit Playlist"
      submitLabel="Save Changes"
      busyLabel="Saving..."
      form={form}
      note={<TrackCountNote count={playlist.track_count} suffix="in this playlist" />}
    />
  );
};

export default EditPlaylistDialog;
