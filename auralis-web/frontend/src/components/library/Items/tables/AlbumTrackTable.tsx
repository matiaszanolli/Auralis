/**
 * AlbumTrackTable - Track listing for album detail view
 *
 * Extracted from AlbumDetailView to reduce component size
 * and improve maintainability. Handles track table rendering
 * with play indicators, duration formatting, and click handlers.
 */

import { useCallback, useRef, useState } from 'react';
import { Table, TableBody, TableContainer, TableRow, Paper, Typography, TableCell } from '@mui/material';
import { tokens } from '@/design-system';
import { themeVars } from '@/theme/semanticTheme';
import { usePlaybackState } from '@/components/library/usePlaybackState';
import { useVirtualizer } from '@tanstack/react-virtual';
import { useAppScrollElement } from '@/components/library/Items/utilities/useGridVirtualizer';
import TrackTableHeader from './TrackTableHeader';
import TrackTableRowItem from './TrackTableRowItem';

import type { DetailTrack as Track } from '@/types/domain';

interface AlbumTrackTableProps {
  tracks: Track[];
  onTrackClick: (track: Track) => void;
  onFindSimilar?: (trackId: number) => void; // Phase 5: Find similar tracks
  formatDuration: (seconds: number) => string;
  /** When true, rows are windowed against the app scroll container so very
   * long playlists mount only a screenful of rows (#6405). Album detail views
   * keep the unwindowed path — their track counts are small by design. */
  virtualized?: boolean;
}

// Seeds the window before a row has been measured; every row is one line of
// the same height.
const ESTIMATED_ROW_HEIGHT = 56;
const OVERSCAN_ROWS = 12;

export const AlbumTrackTable = ({
  tracks,
  onTrackClick,
  onFindSimilar,
  formatDuration,
  virtualized = false,
}: AlbumTrackTableProps) => {
  // Read playback state from Redux directly instead of prop-drilling it through
  // the detail-view chain (#4154).
  const { currentTrackId, isPlaying } = usePlaybackState();

  if (virtualized) {
    return <VirtualizedAlbumTrackTable tracks={tracks} onTrackClick={onTrackClick} onFindSimilar={onFindSimilar} formatDuration={formatDuration} />;
  }

  return (
    <TableContainer
      component={Paper}
      sx={{
        background: `color-mix(in srgb, ${themeVars.surfaceSecondary} 92%, transparent)`,
        borderRadius: tokens.borderRadius.lg,
        backdropFilter: 'blur(12px)',
        border: `1px solid ${tokens.colors.border.light}`,
        boxShadow: tokens.shadows.md,
        overflow: 'hidden',
      }}
    >
      <Table>
        <TrackTableHeader />
        <TableBody>
          {tracks && tracks.length > 0 ? (
            tracks.map((track, index) => (
              <TrackTableRowItem
                key={track.id}
                track={track}
                index={index}
                isCurrentTrack={currentTrackId === track.id}
                isPlaying={isPlaying}
                onTrackClick={onTrackClick}
                onFindSimilar={onFindSimilar}
                formatDuration={formatDuration}
              />
            ))
          ) : (
            <TableRow>
              <TableCell colSpan={5} align="center" sx={{
                py: tokens.spacing.xl,
                borderTop: `1px solid ${tokens.colors.border.light}`,
              }}>
                <Typography sx={{
                  color: themeVars.textMuted,
                  fontSize: tokens.typography.fontSize.md,
                }}>
                  No tracks found for this album
                </Typography>
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    </TableContainer>
  );
};

function VirtualizedAlbumTrackTable({
  tracks,
  onTrackClick,
  onFindSimilar,
  formatDuration,
}: {
  tracks: Track[];
  onTrackClick: (track: Track) => void;
  onFindSimilar?: (trackId: number) => void;
  formatDuration: (seconds: number) => string;
}) {
  const { currentTrackId, isPlaying } = usePlaybackState();

  const containerRef = useRef<HTMLDivElement>(null);
  const scrollElement = useAppScrollElement();
  const [rowHeight, setRowHeight] = useState(ESTIMATED_ROW_HEIGHT);
  const count = tracks?.length ?? 0;

  const measureRow = useCallback((element: HTMLTableRowElement | null) => {
    const height = element?.getBoundingClientRect().height ?? 0;
    if (height > 0) setRowHeight((previous) => (Math.abs(previous - height) < 1 ? previous : height));
  }, []);

  const virtualizer = useVirtualizer({
    count,
    getScrollElement: () => scrollElement,
    estimateSize: () => rowHeight,
    overscan: OVERSCAN_ROWS,
    scrollMargin: containerRef.current?.offsetTop ?? 0,
  });

  if (!tracks || tracks.length === 0) {
    return (
      <TableRow>
        <TableCell colSpan={5} align="center" sx={{ py: tokens.spacing.xl }}>
          <Typography sx={{ color: themeVars.textMuted, fontSize: tokens.typography.fontSize.md }}>
            No tracks found for this album
          </Typography>
        </TableCell>
      </TableRow>
    );
  }

  const windowed = scrollElement !== null ? virtualizer.getVirtualItems() : null;
  const firstIndex = windowed?.[0]?.index ?? 0;
  const lastIndex = windowed ? (windowed[windowed.length - 1]?.index ?? -1) : count - 1;
  const visible = tracks.slice(firstIndex, lastIndex + 1);
  const spacerBefore = windowed ? firstIndex * rowHeight : 0;
  const spacerAfter = windowed ? Math.max(0, (count - 1 - lastIndex) * rowHeight) : 0;

  return (
    <TableContainer
      component={Paper}
      ref={containerRef}
      sx={{
        background: `color-mix(in srgb, ${themeVars.surfaceSecondary} 92%, transparent)`,
        borderRadius: tokens.borderRadius.lg,
        border: `1px solid ${tokens.colors.border.light}`,
        boxShadow: tokens.shadows.md,
        overflow: 'hidden',
      }}
    >
      <Table>
        <TrackTableHeader />
        <TableBody>
          {spacerBefore > 0 && <TableRow aria-hidden style={{ height: spacerBefore }}><TableCell colSpan={5} sx={{ p: 0, border: 0 }} /></TableRow>}
          {visible.map((track, offset) => {
            const index = firstIndex + offset;
            const isCurrentTrack = currentTrackId === track.id;
            return (
              <TrackTableRowItem
                key={track.id}
                rowRef={offset === 0 ? measureRow : undefined}
                track={track}
                index={index}
                isCurrentTrack={isCurrentTrack}
                isPlaying={isCurrentTrack && isPlaying}
                onTrackClick={onTrackClick}
                onFindSimilar={onFindSimilar}
                formatDuration={formatDuration}
              />
            );
          })}
          {spacerAfter > 0 && <TableRow aria-hidden style={{ height: spacerAfter }}><TableCell colSpan={5} sx={{ p: 0, border: 0 }} /></TableRow>}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export default AlbumTrackTable;
