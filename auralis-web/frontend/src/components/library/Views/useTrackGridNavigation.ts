import { FocusEvent, KeyboardEvent, MouseEvent, RefObject, useCallback, useEffect, useRef, useState } from 'react';
import type { LibraryTrack as Track } from '@/types/domain';

// Frames the roving-focus retry may wait for scrollToIndex to mount a row
// outside the overscan window. A handful is generous; more means the row is
// never coming and retrying would only spin at frame rate (#5634).
const MAX_FOCUS_RETRY_FRAMES = 5;

/** A row's own widgets, in column order: checkbox, Play, More. */
const controlsOf = (row: HTMLElement) => Array.from(row.querySelectorAll<HTMLElement>('input, button'));

interface TrackGridNavigationOptions {
  tracks: Track[];
  containerRef: RefObject<HTMLDivElement | null>;
  scrollToIndex: (index: number) => void;
  onToggleSelect: (trackId: number, e: MouseEvent) => void;
}

/**
 * Keyboard model of the track grid (WAI-ARIA APG grid with row focus, #5011, #6409).
 *
 * One Tab stop. On a row: ArrowUp/Down/Home/End move between rows, ArrowRight enters
 * its controls. On a control: ArrowLeft/Right/Home/End move within the row (ArrowLeft
 * from the first returns to it), ArrowUp/Down and Ctrl+Home/End keep the column.
 */
export const useTrackGridNavigation = ({
  tracks,
  containerRef,
  scrollToIndex,
  onToggleSelect,
}: TrackGridNavigationOptions) => {
  const [activeIndex, setActiveIndex] = useState(0);

  // Clamp when the list shrinks (filtering, deletion) so the roving stop
  // never points past the end.
  useEffect(() => {
    if (tracks.length === 0) return;
    setActiveIndex((current) => Math.min(current, tracks.length - 1));
  }, [tracks.length]);

  // Move actual DOM focus to the new active row once it exists, but only
  // when a keyboard-navigation action requested it -- not on mount or when
  // the clamp effect above adjusts activeIndex after the list shrinks,
  // neither of which should steal focus from wherever the user actually is.
  // scrollToIndex may need a frame to mount a row outside the current
  // overscan window, so retry via requestAnimationFrame rather than
  // assuming it's already in the DOM synchronously after the state update
  // that requested it. The retry is bounded and cancelled: an unbounded
  // loop kept polling at frame rate if the row never mounted (list
  // unmounted mid-navigation) (#5634).
  // The requested column: a control's position in its row, or -1 for the row.
  const pendingColumnRef = useRef<number | null>(null);
  const focusFrameRef = useRef<number | null>(null);
  useEffect(() => {
    const column = pendingColumnRef.current;
    if (column === null) return;
    pendingColumnRef.current = null;
    let attempts = 0;
    let cancelled = false;
    const tryFocus = () => {
      if (cancelled) return;
      const row = containerRef.current?.querySelector<HTMLElement>(
        `[data-track-index="${activeIndex}"]`
      );
      if (row) {
        (controlsOf(row)[column] ?? row).focus();
      } else if (attempts < MAX_FOCUS_RETRY_FRAMES) {
        attempts += 1;
        focusFrameRef.current = requestAnimationFrame(tryFocus);
      }
    };
    tryFocus();
    return () => {
      cancelled = true;
      if (focusFrameRef.current !== null) {
        cancelAnimationFrame(focusFrameRef.current);
        focusFrameRef.current = null;
      }
    };
  }, [activeIndex, containerRef]);

  const handleGridKeyDown = useCallback((e: KeyboardEvent<HTMLDivElement>) => {
    if (tracks.length === 0) return;
    // React bubbles along the React tree, not the DOM: a row's ContextMenu is a
    // portalled MUI Menu rendered inside this grid's component tree, so its
    // arrow keys arrive here. Only keys from inside the grid DOM count (#6024).
    const target = e.target as HTMLElement;
    if (!e.currentTarget.contains(target)) return;
    const row = target.closest<HTMLElement>('[data-track-index]');
    const controls = row ? controlsOf(row) : [];
    const column = controls.indexOf(target);
    const onControl = column >= 0;
    const modified = e.ctrlKey || e.metaKey || e.altKey;

    // Ctrl/Cmd+Space on a focused row toggles its selection (#6409). Only the
    // modifier flags are read, so the keyboard event stands in for the click.
    if (e.key === ' ' && (e.ctrlKey || e.metaKey) && row === target) {
      e.preventDefault();
      const toggled = tracks[Number(row.getAttribute('data-track-index'))];
      if (toggled) onToggleSelect(toggled.id, e as unknown as MouseEvent);
      return;
    }
    // Shift+Tab from a control would land on its own row; step to the row first
    // so the browser's default leaves the grid.
    if (e.key === 'Tab') {
      if (onControl && e.shiftKey) row?.focus();
      return;
    }
    if (row && !modified && (e.key === 'ArrowRight' || e.key === 'ArrowLeft')) {
      e.preventDefault();
      if (e.key === 'ArrowRight') controls[Math.min(column + 1, controls.length - 1)]?.focus();
      else if (column === 0) row.focus();
      else if (onControl) controls[column - 1].focus();
      return;
    }
    if (onControl && !modified && (e.key === 'Home' || e.key === 'End')) {
      e.preventDefault();
      controls[e.key === 'Home' ? 0 : controls.length - 1].focus();
      return;
    }

    let next = activeIndex;
    switch (e.key) {
      case 'ArrowDown':
        next = Math.min(activeIndex + 1, tracks.length - 1);
        break;
      case 'ArrowUp':
        next = Math.max(activeIndex - 1, 0);
        break;
      case 'Home':
        next = 0;
        break;
      case 'End':
        next = tracks.length - 1;
        break;
      default:
        return;
    }
    e.preventDefault();
    if (next === activeIndex) return;
    scrollToIndex(next);
    pendingColumnRef.current = column;
    setActiveIndex(next);
  }, [activeIndex, tracks, scrollToIndex, onToggleSelect]);

  // Keep the roving stop in sync with whatever row actually holds DOM focus
  // (e.g. a mouse click, on the row or one of its controls) -- otherwise
  // arrow keys would next move relative to a different row.
  const handleGridFocus = useCallback((e: FocusEvent<HTMLDivElement>) => {
    const row = (e.target as HTMLElement).closest('[data-track-index]');
    if (row) setActiveIndex(Number(row.getAttribute('data-track-index')));
  }, []);

  return { activeIndex, handleGridKeyDown, handleGridFocus };
};
