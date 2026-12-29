/**
 * LibraryDialogs - Lazy-loaded dialogs for the library view
 *
 * Hosts the Edit Metadata and Similar Tracks modals so CozyLibraryView stays
 * under the 300-line guideline (#6413). Both dialogs are lazy-loaded (#3956)
 * and stay mounted after close so their exit transitions play (#5397).
 *
 * All modal state is owned by CozyLibraryView (useMetadataEditing and
 * useSimilarTracksModal) and passed in as props; this component only renders.
 */
import { Suspense } from 'react';
import { EditMetadataDialog } from './EditMetadataDialog/EditMetadataDialog';
import { SimilarTracksModal } from '@/components/shared/SimilarTracksModal';

interface LibraryDialogsProps {
  /** Edit-dialog state, owned by CozyLibraryView (handleEditMetadata feeds TrackListView). */
  editingTrackId: number | null;
  editMetadataDialogOpen: boolean;
  editSession: number;
  handleCloseEditDialog: () => void;
  handleSaveMetadata: () => void;
  /** Similar-tracks modal state, owned by CozyLibraryView via useSimilarTracksModal. */
  similarTracksModalOpen: boolean;
  similarTrackId: number | null;
  similarTrackTitle: string;
  handleCloseSimilarTracksModal: () => void;
  handlePlaySimilarTrack: (trackId: number) => void;
}

export const LibraryDialogs = ({
  editingTrackId,
  editMetadataDialogOpen,
  editSession,
  handleCloseEditDialog,
  handleSaveMetadata,
  similarTracksModalOpen,
  similarTrackId,
  similarTrackTitle,
  handleCloseSimilarTracksModal,
  handlePlaySimilarTrack,
}: LibraryDialogsProps) => {
  return (
    <>
      {/* Edit Metadata Dialog — lazy-loaded (#3956). Mounted from the first
          open on and hidden via `open`, so the exit transition plays (#5397). */}
      {editingTrackId !== null && (
        <Suspense fallback={null}>
          <EditMetadataDialog
            key={editSession}
            open={editMetadataDialogOpen}
            trackId={editingTrackId}
            onClose={handleCloseEditDialog}
            onSave={handleSaveMetadata}
          />
        </Suspense>
      )}

      {/* Similar Tracks Modal — lazy-loaded, not mounted before its first open
          (#3956); stays mounted after close so the exit transition plays (#5397). */}
      {similarTrackId !== null && (
        <Suspense fallback={null}>
          <SimilarTracksModal
            open={similarTracksModalOpen}
            trackId={similarTrackId}
            trackTitle={similarTrackTitle}
            onClose={handleCloseSimilarTracksModal}
            onTrackPlay={handlePlaySimilarTrack}
            limit={20}
          />
        </Suspense>
      )}
    </>
  );
}
