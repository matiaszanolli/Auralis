import { MouseEvent, memo } from 'react';
import PlayArrow from '@mui/icons-material/PlayArrow';
import Pause from '@mui/icons-material/Pause';
import { PlayButton } from './TrackRow.styles';

interface TrackRowPlayButtonProps {
  isCurrent: boolean;
  isPlaying: boolean;
  onClick: (e: MouseEvent) => void;
  /** Track title for accessible label */
  trackTitle?: string;
}

/**
 * TrackRowPlayButton - Play/pause button for track row
 *
 * Shows play icon normally, pause when track is current and playing.
 */
const TrackRowPlayButtonComponent = ({
  isCurrent,
  isPlaying,
  onClick,
  trackTitle,
}: TrackRowPlayButtonProps) => {
  const action = isCurrent && isPlaying ? 'Pause' : 'Play';
  const label = trackTitle ? `${action} ${trackTitle}` : action;

  return (
    // tabIndex -1 (#6409): Enter on the focused option plays; the listbox is one Tab stop.
    <PlayButton onClick={onClick} size="small" className="play-button" aria-label={label} tabIndex={-1}>
      {isCurrent && isPlaying ? <Pause /> : <PlayArrow />}
    </PlayButton>
  );
};

/**
 * Memoized TrackRowPlayButton with custom comparator
 * Only re-renders when isCurrent or isPlaying change
 * onClick is excluded as it's recreated on parent render but doesn't affect button state
 */
export const TrackRowPlayButton = memo<TrackRowPlayButtonProps>(
  TrackRowPlayButtonComponent,
  (prev, next) => {
    return (
      prev.isCurrent === next.isCurrent &&
      prev.isPlaying === next.isPlaying &&
      prev.trackTitle === next.trackTitle
    );
  }
);

export default TrackRowPlayButton;
