/**
 * SelectableTrackRow Component
 *
 * Wrapper around TrackRow that adds selection checkbox and multi-select support.
 *
 * Usage:
 * ```tsx
 * <SelectableTrackRow
 *   track={track}
 *   index={index}
 *   isSelected={isSelected(track.id)}
 *   onToggleSelect={(e) => toggleTrack(track.id, e)}
 *   onPlay={handlePlay}
 *   onPause={handlePlayPause}
 * />
 * ```
 */

import { MouseEvent, memo, useCallback } from 'react';
import TrackRow from './TrackRow';
import { StyledCheckbox } from './SelectableTrackRow.styles';
import { useTrackRowSelection } from './useTrackRowSelection';

import type { LibraryTrack as Track } from '@/types/domain';

interface SelectableTrackRowProps {
  track: Track;
  index: number;
  isSelected: boolean;
  /** Roving-tabindex focus stop (#5011) — see TrackRow's doc. */
  tabIndex?: number;
  onToggleSelect: (trackId: number, event: MouseEvent) => void;
  isPlaying?: boolean;
  isCurrent?: boolean;
  onPlay: (trackId: number) => void;
  onPause?: () => void;
  onEditMetadata?: (trackId: number) => void;
  onFindSimilar?: (trackId: number) => void; // Phase 5: Find similar tracks
}

const SelectableTrackRow = ({
  track,
  index,
  isSelected,
  tabIndex,
  onToggleSelect,
  isPlaying,
  isCurrent,
  onPlay,
  onPause,
  onEditMetadata,
  onFindSimilar,
}: SelectableTrackRowProps) => {
  // Bind track.id to the selection handler so the parent can pass a
  // single stable callback for all rows (fixes inline arrow in #3413)
  const boundToggleSelect = useCallback(
    (event: MouseEvent) => onToggleSelect(track.id, event),
    [onToggleSelect, track.id]
  );

  const { handleContainerClick, handleCheckboxClick } = useTrackRowSelection({
    onToggleSelect: boundToggleSelect,
  });

  return (
    <TrackRow
      track={track}
      index={index}
      isPlaying={isPlaying}
      isCurrent={isCurrent}
      isSelected={isSelected}
      tabIndex={tabIndex}
      onPlay={onPlay}
      onPause={onPause}
      onEditMetadata={onEditMetadata}
      onFindSimilar={onFindSimilar}
      onFrameClick={handleContainerClick}
      selectionControl={
        <StyledCheckbox
          className={`selection-checkbox ${isSelected ? 'visible' : ''}`}
          checked={isSelected}
          onClick={handleCheckboxClick}
          size="small"
          // Out of the Tab order (#6409): ArrowRight from the row reaches it.
          slotProps={{ input: { 'aria-label': `Select ${track.title}`, tabIndex: -1 } }}
        />
      }
    />
  );
};

export default memo(SelectableTrackRow);
