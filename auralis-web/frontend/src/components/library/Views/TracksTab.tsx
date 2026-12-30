
import { Table, TableBody, TableRow, TableCell, Typography } from '@mui/material';
import { useVirtualTrackRows } from '@/components/library/Items/utilities/useVirtualTrackRows';
import { TracksTableContainer } from '@/components/library/Styles/ArtistDetail.styles';
import { usePlaybackState } from '@/components/library/usePlaybackState';
import TracksTableHeader from './TracksTableHeader';
import ArtistTrackRow from './ArtistTrackRow';
import useDurationFormatter from './useDurationFormatter';
import type { DetailTrack as Track } from '@/types/domain';

interface TracksTabProps {
  tracks: Track[];
  onTrackClick: (track: Track) => void;
}

/**
 * TracksTab - Table of all tracks for artist detail view
 *
 * Displays:
 * - Track number/play indicator
 * - Track title (bold if current)
 * - Album name
 * - Duration in MM:SS format
 * - Empty state message
 *
 * Rows are windowed against the shared `#app-main-content-scroll` element with spacer rows above
 * and below, so an artist with thousands of tracks mounts a screenful of rows, not all of them
 * (#6023).
 */
export const TracksTab = ({
  tracks,
  onTrackClick,
}: TracksTabProps) => {
  const { formatDuration } = useDurationFormatter();
  // Read playback state from Redux directly instead of prop-drilling (#4154).
  const { currentTrackId, isPlaying } = usePlaybackState();

  const { containerRef, measureRow, firstIndex, visible, spacerBefore, spacerAfter } =
    useVirtualTrackRows(tracks ?? []);

  if (!tracks || tracks.length === 0) {
    return (
      <TableRow>
        <TableCell colSpan={4} align="center" sx={{ py: 4 }}>
          <Typography sx={{
            color: "text.secondary"
          }}>
            No tracks found for this artist
          </Typography>
        </TableCell>
      </TableRow>
    );
  }

  return (
    <TracksTableContainer ref={containerRef}>
      <Table>
        <TracksTableHeader />
        <TableBody>
          {spacerBefore > 0 && <TableRow aria-hidden style={{ height: spacerBefore }}><TableCell colSpan={4} sx={{ p: 0, border: 0 }} /></TableRow>}
          {visible.map((track, offset) => {
            const index = firstIndex + offset;
            const isCurrentTrack = currentTrackId === track.id;
            return (
              <ArtistTrackRow
                key={track.id}
                rowRef={offset === 0 ? measureRow : undefined}
                track={track}
                index={index}
                isCurrentTrack={isCurrentTrack}
                // A row reads isPlaying only when it is the current track; handing the global flag to
                // every row changed their props on each play/pause and defeated memo (#6023).
                isPlaying={isCurrentTrack && isPlaying}
                onTrackClick={onTrackClick}
                formatDuration={formatDuration}
              />
            );
          })}
          {spacerAfter > 0 && <TableRow aria-hidden style={{ height: spacerAfter }}><TableCell colSpan={4} sx={{ p: 0, border: 0 }} /></TableRow>}
        </TableBody>
      </Table>
    </TracksTableContainer>
  );
};

export default TracksTab;
