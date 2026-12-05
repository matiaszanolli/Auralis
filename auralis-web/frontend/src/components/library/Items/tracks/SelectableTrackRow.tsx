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
import { SelectableContainer, StyledCheckbox, TrackContainer } from './SelectableTrackRow.styles';
import { useTrackRowSelection } from './useTrackRowSelection';

import type { LibraryTrack as Track } from '@/types/domain';

interface SelectableTrackRowProps {
  track: Track;
  index: number;
  isSelected: boolean;
  /** Roving-tabindex focus stop (#5011) — see TrackRow's doc. */
  tabIndex?: number;
  /** Whole-list size for aria-setsize — see TrackRow (#5672). */
  setSize?: number;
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
  setSize,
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
    <SelectableContainer
      isSelected={isSelected}
      onClick={handleContainerClick}
    >
      <StyledCheckbox
        className={`selection-checkbox ${isSelected ? 'visible' : ''}`}
        checked={isSelected}
        onClick={handleCheckboxClick}
        size="small"
        // Pointer-only (#6409): the listbox is one Tab stop, and Ctrl/Cmd+Space on the focused
        // option toggles selection, so a checkbox that is not an option is hidden from AT.
        slotProps={{ input: { 'aria-label': `Select ${track.title}`, tabIndex: -1, 'aria-hidden': true } }}
      />
      <TrackContainer>
        <TrackRow
          track={track}
          index={index}
          isPlaying={isPlaying}
          isCurrent={isCurrent}
          isSelected={isSelected}
          tabIndex={tabIndex}
          setSize={setSize}
          onPlay={onPlay}
          onPause={onPause}
          onEditMetadata={onEditMetadata}
          onFindSimilar={onFindSimilar}
        />
      </TrackContainer>
    </SelectableContainer>
  );
};

export default memo(SelectableTrackRow);
