import { MouseEvent, useCallback, useEffect, useRef } from 'react';
import { useVirtualizer } from '@tanstack/react-virtual';
import { useAppScrollElement } from '@/components/library/Items/utilities/useGridVirtualizer';
import SelectableTrackRow from '@/components/library/Items/tracks/SelectableTrackRow';
import GridLoadingState from '@/components/library/Items/utilities/GridLoadingState';
import EndOfListIndicator from '@/components/library/Items/utilities/EndOfListIndicator';
import { ListViewContainer } from './TrackListView.styles';
import { useTrackGridNavigation } from './useTrackGridNavigation';
import type { LibraryTrack as Track } from '@/types/domain';

const ROW_HEIGHT = 56; // 44px row + 4px margin + 8px selectable padding

export interface TrackListViewContentProps {
  tracks: Track[];
  hasMore: boolean;
  isLoadingMore: boolean;
  totalTracks: number;
  currentTrackId?: number;
  isPlaying: boolean;
  selectedTracks: Set<number>;
  isSelected: (trackId: number) => boolean;
  onToggleSelect: (trackId: number, e: MouseEvent) => void;
  onTrackPlay: (track: Track) => void;
  onPause: () => void;
  onEditMetadata: (trackId: number) => void;
  onFindSimilar?: (trackId: number) => void;
  onLoadMore?: () => void;
}

/**
 * TrackListViewContent - Virtualized list layout for track rows
 *
 * Uses @tanstack/react-virtual to only render visible tracks (+ overscan buffer),
 * keeping DOM node count constant regardless of library size.
 */
export const TrackListViewContent = ({
  tracks,
  hasMore,
  isLoadingMore,
  totalTracks,
  currentTrackId,
  isPlaying,
  isSelected,
  onToggleSelect,
  onTrackPlay,
  onPause,
  onEditMetadata,
  onFindSimilar,
  onLoadMore,
}: TrackListViewContentProps) => {
  const listContainerRef = useRef<HTMLDivElement>(null);

  // Stable callback refs to avoid recreating row callbacks on every render
  const tracksRef = useRef(tracks);
  tracksRef.current = tracks;
  const onTrackPlayRef = useRef(onTrackPlay);
  onTrackPlayRef.current = onTrackPlay;

  const handlePlay = useCallback((trackId: number) => {
    const foundTrack = tracksRef.current.find((t) => t.id === trackId);
    if (foundTrack) onTrackPlayRef.current(foundTrack);
  }, []);

  // The app-level scroll container, resolved before paint so the virtualizer has it on mount.
  const scrollElement = useAppScrollElement();

  const virtualizer = useVirtualizer({
    count: tracks.length,
    getScrollElement: () => scrollElement,
    estimateSize: () => ROW_HEIGHT,
    overscan: 10,
    scrollMargin: listContainerRef.current?.offsetTop ?? 0,
  });

  // Trigger infinite scroll when near the end of the list
  const virtualItems = virtualizer.getVirtualItems();
  const firstItem = virtualItems[0];
  const lastItem = virtualItems[virtualItems.length - 1];

  const { activeIndex, handleGridKeyDown, handleGridFocus } = useTrackGridNavigation({
    tracks,
    containerRef: listContainerRef,
    scrollToIndex: (index) => virtualizer.scrollToIndex(index, { align: 'auto' }),
    onToggleSelect,
  });

  // Scrolling by wheel/scrollbar unmounts the active row, which left every
  // mounted row at tabIndex=-1 and Tab skipping the list. Park the tab stop on
  // the nearest mounted row instead; focusing it re-syncs activeIndex (#6069).
  const tabStopIndex = firstItem && lastItem
    ? Math.min(Math.max(activeIndex, firstItem.index), lastItem.index)
    : activeIndex;

  useEffect(() => {
    if (!lastItem) return;
    if (
      lastItem.index >= tracks.length - 10 &&
      hasMore &&
      !isLoadingMore &&
      onLoadMore
    ) {
      onLoadMore();
    }
  }, [lastItem?.index, tracks.length, hasMore, isLoadingMore, onLoadMore]);

  return (
    <ListViewContainer elevation={2}>
      <div
        ref={listContainerRef}
        // An APG grid with row focus, not a listbox: each row has its own controls, which
        // an option may not contain (#6409).
        role="grid"
        aria-label="Track list"
        aria-multiselectable="true"
        // Only a window of rows is mounted, so AT cannot count them (#5672).
        aria-rowcount={Math.max(totalTracks, tracks.length)}
        aria-colcount={6}
        // Row dimming reads this instead of a per-row isAnyPlaying prop
        // (#5660): one attribute flip on the container leaves every row's
        // props untouched, so memo'd rows do not re-render on play/pause.
        data-any-playing={isPlaying ? 'true' : undefined}
        onKeyDown={handleGridKeyDown}
        onFocus={handleGridFocus}
      >
        <div
          style={{
            height: virtualizer.getTotalSize(),
            width: '100%',
            position: 'relative',
          }}
        >
          {virtualItems.map((virtualRow) => {
            const track = tracks[virtualRow.index];
            return (
              <div
                key={track.id}
                style={{
                  position: 'absolute',
                  top: 0,
                  left: 0,
                  width: '100%',
                  height: `${virtualRow.size}px`,
                  transform: `translateY(${virtualRow.start - (virtualizer.options.scrollMargin ?? 0)}px)`,
                }}
              >
                <SelectableTrackRow
                  track={track}
                  index={virtualRow.index}
                  isSelected={isSelected(track.id)}
                  tabIndex={virtualRow.index === tabStopIndex ? 0 : -1}
                  onToggleSelect={onToggleSelect}
                  isPlaying={isPlaying && currentTrackId === track.id}
                  isCurrent={currentTrackId === track.id}
                  onPlay={handlePlay}
                  onPause={onPause}
                  onEditMetadata={onEditMetadata}
                  onFindSimilar={onFindSimilar}
                />
              </div>
            );
          })}
        </div>
      </div>

      {/* Loading indicator */}
      {isLoadingMore && (
        <GridLoadingState current={tracks.length} total={totalTracks} itemType="tracks" />
      )}

      {/* End of list indicator */}
      {!hasMore && tracks.length > 0 && (
        <EndOfListIndicator count={totalTracks} itemType="tracks" />
      )}
    </ListViewContainer>
  );
};

export default TrackListViewContent;
