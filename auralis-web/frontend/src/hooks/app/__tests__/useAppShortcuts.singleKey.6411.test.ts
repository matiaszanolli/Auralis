/**
 * The single-key switch drops the unmodified character shortcuts (#6411)
 *
 * WCAG 2.1.4 (Level A): a shortcut made of one printable character must be switchable off. With
 * the switch off, m / 1 / 2 / 3 / / / ? are not registered at all; Space, the arrows, Escape and
 * Ctrl+, keep working.
 */

import { describe, it, expect, vi } from 'vitest';
import { renderHook } from '@testing-library/react';
import { useAppShortcuts } from '../useAppShortcuts';

function keysFor(singleKeyShortcuts?: boolean): string[] {
  const { result } = renderHook(() =>
    useAppShortcuts({
      session: { isCommandPending: false, handleMuteToggle: vi.fn().mockResolvedValue(true) },
      togglePlayPause: vi.fn(),
      isPlaying: false,
      nextTrack: vi.fn(),
      previousTrack: vi.fn(),
      getVolume: () => 50,
      setVolume: vi.fn(),
      info: vi.fn(),
      searchQuery: '',
      setSearchQuery: vi.fn(),
      settingsOpen: false,
      setSettingsOpen: vi.fn(),
      setCurrentView: vi.fn(),
      openHelpRef: { current: vi.fn() },
      ...(singleKeyShortcuts === undefined ? {} : { singleKeyShortcuts }),
    })
  );
  return result.current.map((s) => `${s.ctrl ? 'Ctrl+' : ''}${s.key}`);
}

describe('useAppShortcuts single-key switch (#6411)', () => {
  it('registers the character shortcuts by default', () => {
    expect(keysFor()).toEqual(expect.arrayContaining(['m', '1', '2', '3', '/', '?']));
  });

  it('drops exactly the unmodified character shortcuts when off', () => {
    const on = keysFor(true);
    const off = keysFor(false);

    expect(on.filter((key) => !off.includes(key)).sort()).toEqual(['/', '1', '2', '3', '?', 'm']);
    expect(off).toEqual(expect.arrayContaining([' ', 'ArrowRight', 'ArrowUp', 'Escape', 'Ctrl+,']));
  });
});
