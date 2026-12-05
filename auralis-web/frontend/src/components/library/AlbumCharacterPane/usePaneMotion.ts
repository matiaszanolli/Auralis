import { useShowVisualizations } from '@/hooks/shared/useShowVisualizations';
import { usePlaybackWithDecay, type PlaybackDecayState } from './usePlaybackWithDecay';

export interface PaneMotionState extends PlaybackDecayState {
  /** The Settings 'Show visualizations' switch; false also unmounts the decorative particles. */
  showVisualizations: boolean;
}

/**
 * Playback-driven motion for AlbumCharacterPane, gated by the 'Show visualizations' switch (#6463).
 *
 * With the switch off, `isAnimating` is false, so the children drop every infinite CSS animation
 * (blur, drop-shadow and box-shadow keyframes repaint continuously on weak GPUs).
 */
export function usePaneMotion(isPlaying: boolean): PaneMotionState {
  const decay = usePlaybackWithDecay(isPlaying);
  const showVisualizations = useShowVisualizations();
  return { ...decay, isAnimating: decay.isAnimating && showVisualizations, showVisualizations };
}
