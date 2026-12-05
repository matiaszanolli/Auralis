import { KeyboardEvent, MouseEvent, ReactNode, memo } from 'react';
import { Box } from '@mui/material';
import MoreVert from '@mui/icons-material/MoreVert';
import { ContextMenu } from '@/components/shared/ContextMenu';
import {
  RowContainer,
  ActiveIndicator,
  TrackNumberBox,
  TrackNumber,
  MoreButton,
} from './TrackRow.styles';
import { SelectableContainer, TrackContainer } from './SelectableTrackRow.styles';
import TrackRowPlayButton from './TrackRowPlayButton';
import TrackRowAlbumArt from './TrackRowAlbumArt';
import TrackRowMetadata from './TrackRowMetadata';
import { useTrackRowHandlers } from './useTrackRowHandlers';
import { useTrackContextMenu } from './useTrackContextMenu';
import { useTrackImage } from './useTrackImage';
import { trackArtworkUrl } from '@/services/artworkService';
import { useArtworkRevision } from '@/hooks/library/useArtworkUpdates';
import { useTrackFormatting } from './useTrackFormatting';
import type { LibraryTrack } from '@/types/domain';

interface TrackRowProps {
  track: LibraryTrack;
  index: number;
  isPlaying?: boolean;
  isCurrent?: boolean;
  /** Batch-selection state (#5011) — reflected as aria-selected, distinct
   *  from roving-tabindex focus below. */
  isSelected?: boolean;
  /** Roving-tabindex focus stop (#5011): exactly one row in the grid is
   *  tabIndex=0 at a time; the rest are -1 so Tab enters/exits the list in
   *  one stop while the arrow keys move focus (useTrackGridNavigation).
   *  Defaults to 0 for callers (e.g. existing tests) that don't manage it. */
  tabIndex?: number;
  /** The batch-selection checkbox, rendered as the row's first cell. */
  selectionControl?: ReactNode;
  /** Click anywhere on the row frame, including around the track (selection). */
  onFrameClick?: (event: MouseEvent) => void;
  onPlay: (trackId: number) => void;
  onPause?: () => void;
  onDoubleClick?: (trackId: number) => void;
  onEditMetadata?: (trackId: number) => void;
  onFindSimilar?: (trackId: number) => void; // Phase 5: Find similar tracks
  onToggleFavorite?: (trackId: number) => void;
  onShowAlbum?: (albumId: number) => void;
  onShowArtist?: (artistName: string) => void;
  onShowInfo?: (trackId: number) => void;
  onDelete?: (trackId: number) => void;
}

const TrackRowComponent = ({
  track,
  index,
  isPlaying = false,
  isCurrent = false,
  isSelected = false,
  tabIndex = 0,
  selectionControl,
  onFrameClick,
  onPlay,
  onPause,
  onDoubleClick,
  onEditMetadata,
  onFindSimilar,
  onToggleFavorite,
  onShowAlbum,
  onShowArtist,
  onShowInfo,
  onDelete,
}: TrackRowProps) => {
  // Image state management
  const { handleImageError, shouldShowImage } = useTrackImage();

  // Play/pause and row click handlers
  const { handlePlayClick, handleRowClick, handleRowDoubleClick } =
    useTrackRowHandlers({
      trackId: track.id,
      isCurrent,
      onPlay,
      onPause,
      onDoubleClick,
    });

  // Duration formatting utility
  const { formatDuration } = useTrackFormatting();

  // Context menu and playlist operations
  const {
    contextMenuPosition,
    playlists,
    isLoadingPlaylists,
    handleMoreClick,
    handleTrackContextMenu,
    handleCloseContextMenu,
    fetchPlaylists,
    handleAddToPlaylist,
    handleCreatePlaylist,
    contextActions,
  } = useTrackContextMenu({
    track,
    onPlay,
    onEditMetadata,
    onFindSimilar,
    onToggleFavorite,
    onShowAlbum,
    onShowArtist,
    onShowInfo,
    onDelete,
  });

  const isCurrentStr = isCurrent ? 'true' : 'false';

  // The row thumbnail is 40×40; request an ~80px (retina) variant so the browser
  // doesn't decode/hold the full-resolution album bitmap per row (#4447).
  // Cache-bust on artwork_updated like the album views do (#5473), and fetch art
  // that appears after load by album id (#5894); revision 0 (no album) is a no-op.
  const artworkRevision = useArtworkRevision(track.albumId ?? 0);
  const rowArtworkUrl = trackArtworkUrl(track.artworkUrl, track.albumId, 80, artworkRevision);

  return (
    <>
      {/* The grid row (#6409): it takes the focus and owns every cell, the checkbox included. */}
      <SelectableContainer
        isSelected={isSelected}
        tabIndex={tabIndex}
        role="row"
        // The label names the row for AT, so the playing state must be in it
        // as well as in aria-current (#6068).
        aria-label={`${track.title} by ${track.artist}${isCurrent ? ', now playing' : ''}`}
        aria-current={isCurrent ? 'true' : undefined}
        aria-selected={isSelected}
        aria-rowindex={index + 1}
        data-track-index={index}
        onClick={onFrameClick}
        onContextMenu={handleTrackContextMenu}
        onKeyDown={(e: KeyboardEvent) => {
          // Keydown from the row's controls bubbles here. Their keyboard
          // activation must reach the controls themselves (#5658) — only
          // Enter/Space on the row starts playback.
          if (e.target !== e.currentTarget) return;
          // Ctrl/Cmd+Space toggles selection (the grid handles it), it does not play (#6409).
          if (e.key === ' ' && (e.ctrlKey || e.metaKey)) return;
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            handleRowClick();
          }
        }}
      >
        {selectionControl && (
          <Box role="gridcell" aria-colindex={1} sx={{ display: 'flex' }}>
            {selectionControl}
          </Box>
        )}
        <TrackContainer>
          <RowContainer
            iscurrent={isCurrentStr}
            onClick={handleRowClick}
            onDoubleClick={handleRowDoubleClick}
          >
            {isCurrent && <ActiveIndicator />}

            {/* Track Number / Play Button */}
            <TrackNumberBox role="gridcell" aria-colindex={2}>
              <TrackNumber className="track-number" iscurrent={isCurrentStr}>
                {index + 1}
              </TrackNumber>
              <TrackRowPlayButton
                isCurrent={isCurrent}
                isPlaying={isPlaying}
                onClick={handlePlayClick}
                trackTitle={track.title}
              />
            </TrackNumberBox>

            {/* Album Art Thumbnail */}
            <TrackRowAlbumArt
              albumArt={rowArtworkUrl}
              title={track.title}
              album={track.album}
              shouldShowImage={shouldShowImage(rowArtworkUrl)}
              onImageError={handleImageError}
            />

            {/* Track Metadata - Title, Artist, Album, Duration */}
            <TrackRowMetadata
              title={track.title}
              artist={track.artist}
              album={track.album}
              duration={formatDuration(track.duration)}
              isCurrent={isCurrent}
            />

            {/* More Button */}
            <Box role="gridcell" aria-colindex={6} sx={{ display: 'flex', flexShrink: 0 }}>
              <MoreButton
                className="more-button"
                onClick={handleMoreClick}
                size="small"
                aria-label={`More options for ${track.title}`}
                tabIndex={-1} // reached with the arrow keys, not Tab (#6409)
              >
                <MoreVert />
              </MoreButton>
            </Box>
          </RowContainer>
        </TrackContainer>
      </SelectableContainer>

      {/* Unified Track Context Menu */}
      <ContextMenu
        open={Boolean(contextMenuPosition)}
        anchorPosition={contextMenuPosition || undefined}
        onClose={handleCloseContextMenu}
        actions={contextActions}
        // Playlist support
        trackId={track.id}
        playlists={playlists}
        isLoadingPlaylists={isLoadingPlaylists}
        // Stable (useCallback []) on purpose: the menu re-runs its load effect
        // whenever this identity changes, so an inline arrow would refetch on
        // every render while the menu is open (#5617).
        onPlaylistsLoad={fetchPlaylists}
        onAddToPlaylist={handleAddToPlaylist}
        onCreatePlaylist={handleCreatePlaylist}
      />
    </>
  );
};

/**
 * Memoized TrackRow component.
 * Uses default shallow comparison so all props — including the 10 callback props
 * (onPlay, onPause, onDoubleClick, onEditMetadata, onFindSimilar, etc.) — are checked.
 * Parents must wrap callbacks in useCallback to avoid unnecessary re-renders.
 * The previous custom comparator silently dropped callback prop changes,
 * causing stale closure bugs (#2540).
 */
export const TrackRow = memo<TrackRowProps>(TrackRowComponent);

export default TrackRow;
