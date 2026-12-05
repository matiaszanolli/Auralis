/**
 * useBooleanUserSetting: a boolean switch for components outside the Settings dialog (#6411)
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';

let nextSettings: () => Promise<unknown> = () => Promise.resolve({});
vi.mock('@/services/settingsService', () => ({
  SETTINGS_CHANGED_EVENT: 'auralis:settings-changed',
  getSettings: () => nextSettings(),
}));

import { useBooleanUserSetting } from '../useBooleanUserSetting';
import { SETTINGS_CHANGED_EVENT } from '@/services/settingsService';

describe('useBooleanUserSetting (single_key_shortcuts)', () => {
  beforeEach(() => {
    nextSettings = () => Promise.resolve({});
  });

  it('starts on, and turns off when the stored setting is off', async () => {
    nextSettings = () => Promise.resolve({ single_key_shortcuts: false });

    const { result } = renderHook(() => useBooleanUserSetting('single_key_shortcuts'));

    expect(result.current).toBe(true);
    await waitFor(() => expect(result.current).toBe(false));
  });

  it('keeps the fallback when the field is absent (an older backend)', async () => {
    nextSettings = () => Promise.resolve({ show_visualizations: false });

    const { result } = renderHook(() => useBooleanUserSetting('single_key_shortcuts'));

    await waitFor(() => expect(result.current).toBe(true));
  });

  it('follows a save made in the Settings dialog', async () => {
    const { result } = renderHook(() => useBooleanUserSetting('single_key_shortcuts'));

    act(() => {
      window.dispatchEvent(
        new CustomEvent(SETTINGS_CHANGED_EVENT, { detail: { single_key_shortcuts: false } })
      );
    });
    expect(result.current).toBe(false);

    act(() => {
      window.dispatchEvent(
        new CustomEvent(SETTINGS_CHANGED_EVENT, { detail: { single_key_shortcuts: true } })
      );
    });
    expect(result.current).toBe(true);
  });
});
