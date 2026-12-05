/**
 * useSettingsDialog cancelled-edit tests (#5618)
 *
 * The hook is mounted once for the app lifetime (ComfortableApp toggles the
 * dialog's `open`), so its state must not carry unsaved edits across a close:
 * Cancel/Esc/backdrop all land on `open: false`, and `getValue` prefers
 * `pendingChanges` — without the reset, a cancelled edit re-displayed as
 * stored and the next Save silently committed it.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useSettingsDialog } from '../useSettingsDialog';
import { settingsService } from '@/services/settingsService';
import type { UserSettings } from '@/services/settingsService';
import { APIRequestError } from '@/utils/apiRequestTypes';

const { selectFolder } = vi.hoisted(() => ({ selectFolder: vi.fn() }));
vi.mock('@/utils/electron', () => ({ getElectronAPI: () => ({ selectFolder }) }));

vi.mock('@/services/settingsService', () => ({
  settingsService: {
    getSettings: vi.fn(),
    updateSettings: vi.fn(),
    resetSettings: vi.fn(),
    addScanFolder: vi.fn(),
    removeScanFolder: vi.fn(),
    triggerLibraryScan: vi.fn(),
  },
}));

const mockSettings: UserSettings = {
  id: 1,
  scan_folders: ['/music'],
  file_types: ['flac'],
  auto_scan: true,
  scan_interval: 3600,
  volume: 0.8,
  output_device: 'default',
  bit_depth: 16,
  sample_rate: 44100,
  theme: 'dark',
  language: 'en',
  show_visualizations: true,
  mini_player_on_close: false,
  single_key_shortcuts: true,
  default_preset: 'adaptive',
  auto_enhance: false,
  enhancement_intensity: null,
  cache_size: 1024,
  max_concurrent_scans: 4,
  enable_analytics: false,
  debug_mode: false,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

describe('useSettingsDialog cancelled-edit reset (#5618)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(settingsService.getSettings).mockResolvedValue(mockSettings);
  });

  it('discards pending edits when the dialog closes, so a reopen shows stored values', async () => {
    const { result, rerender } = renderHook(
      ({ open }: { open: boolean }) => useSettingsDialog({ open }),
      { initialProps: { open: true } }
    );

    // Settings load and the edit lands.
    await act(async () => {});
    act(() => {
      result.current.handleSettingChange('cache_size', 512);
    });
    expect(result.current.getValue('cache_size')).toBe(512);

    // Cancel / Esc / backdrop — all just close the dialog.
    rerender({ open: false });
    rerender({ open: true });
    await act(async () => {});

    expect(result.current.getValue('cache_size')).toBe(1024);
    expect(result.current.pendingChanges).toEqual({});
  });

  it('clears transient error and remove-confirm state on close', async () => {
    const { result, rerender } = renderHook(
      ({ open }: { open: boolean }) => useSettingsDialog({ open }),
      { initialProps: { open: true } }
    );

    await act(async () => {});
    act(() => {
      result.current.handleSettingChange('volume', 0.5);
      result.current.handleRemoveScanFolder('/music');
    });
    expect(result.current.removeConfirmFolder).toBe('/music');

    rerender({ open: false });
    rerender({ open: true });
    await act(async () => {});

    expect(result.current.removeConfirmFolder).toBeNull();
  });

  it('still commits a normal edit on Save', async () => {
    vi.mocked(settingsService.updateSettings).mockResolvedValue({
      ...mockSettings,
      cache_size: 512,
    });
    const onClose = vi.fn();
    const { result } = renderHook(() => useSettingsDialog({ open: true }));

    await act(async () => {});
    act(() => {
      result.current.handleSettingChange('cache_size', 512);
    });
    await act(async () => {
      await result.current.handleSave(onClose);
    });

    expect(settingsService.updateSettings).toHaveBeenCalledWith({ cache_size: 512 });
    expect(result.current.pendingChanges).toEqual({});
    expect(onClose).toHaveBeenCalled();
  });
});

describe('useSettingsDialog save vs reset notifications (#5804)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(settingsService.getSettings).mockResolvedValue(mockSettings);
  });

  it('reports a save through onSettingsChange only', async () => {
    const saved = { ...mockSettings, cache_size: 512 };
    vi.mocked(settingsService.updateSettings).mockResolvedValue(saved);
    const onSettingsChange = vi.fn();
    const onSettingsReset = vi.fn();
    const { result } = renderHook(() =>
      useSettingsDialog({ open: true, onSettingsChange, onSettingsReset })
    );

    await act(async () => {});
    act(() => result.current.handleSettingChange('cache_size', 512));
    await act(async () => {
      await result.current.handleSave(vi.fn());
    });

    expect(onSettingsChange).toHaveBeenCalledWith(saved);
    expect(onSettingsReset).not.toHaveBeenCalled();
  });

  it('reports a reset through onSettingsReset, not as a save', async () => {
    // The app used to toast "Settings saved successfully" for a reset because
    // both went through onSettingsChange.
    vi.mocked(settingsService.resetSettings).mockResolvedValue({
      message: 'reset',
      settings: mockSettings,
    } as Awaited<ReturnType<typeof settingsService.resetSettings>>);
    const onSettingsChange = vi.fn();
    const onSettingsReset = vi.fn();
    const { result } = renderHook(() =>
      useSettingsDialog({ open: true, onSettingsChange, onSettingsReset })
    );

    await act(async () => {});
    await act(async () => {
      await result.current.handleReset();
    });

    expect(onSettingsReset).toHaveBeenCalledWith(mockSettings);
    expect(onSettingsChange).not.toHaveBeenCalled();
  });
});

describe('useSettingsDialog Scan Now errors (#5914)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(settingsService.getSettings).mockResolvedValue(mockSettings);
  });

  const scanNowWith = async (rejection: unknown) => {
    vi.mocked(settingsService.triggerLibraryScan).mockRejectedValue(rejection);
    const { result } = renderHook(() => useSettingsDialog({ open: true }));
    await act(async () => {});
    await act(async () => {
      await result.current.handleScanNow(['/music']);
    });
    return result.current.error;
  };

  it('reports a 409 as "Scan already in progress"', async () => {
    expect(await scanNowWith(new APIRequestError('x', 409, 'Scan already in progress'))).toBe(
      'Scan already in progress'
    );
  });

  it('shows the backend detail for other rejections', async () => {
    expect(await scanNowWith(new APIRequestError('x', 429, 'Rate limit exceeded'))).toBe(
      'Scan failed: Rate limit exceeded'
    );
  });

  it('reports a transport failure as an unreachable backend', async () => {
    expect(await scanNowWith(new APIRequestError('timeout', 0))).toBe(
      'Error scanning folder — check the backend is reachable'
    );
  });

  it('clears the error when the next scan starts', async () => {
    vi.mocked(settingsService.triggerLibraryScan).mockRejectedValueOnce(
      new APIRequestError('x', 409, 'Scan already in progress')
    );
    vi.mocked(settingsService.triggerLibraryScan).mockResolvedValueOnce(undefined);
    const { result } = renderHook(() => useSettingsDialog({ open: true }));
    await act(async () => {});

    await act(async () => {
      await result.current.handleScanNow(['/music']);
    });
    expect(result.current.error).toBe('Scan already in progress');
    await act(async () => {
      await result.current.handleScanNow(['/music']);
    });
    expect(result.current.error).toBeNull();
  });
});

describe('scan folders', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(settingsService.getSettings).mockResolvedValue(mockSettings);
  });

  async function openSettings() {
    const onSettingsChange = vi.fn();
    const hook = renderHook(() => useSettingsDialog({ open: true, onSettingsChange }));
    await act(async () => {});
    return { ...hook, onSettingsChange };
  }

  it('adds the selected folder and publishes the updated settings', async () => {
    const settings = { ...mockSettings, scan_folders: ['/music', '/albums'] };
    selectFolder.mockResolvedValue(['/albums']);
    vi.mocked(settingsService.addScanFolder).mockResolvedValue({ message: 'added', settings });
    const { result, onSettingsChange } = await openSettings();

    await act(() => result.current.handleAddScanFolder());

    expect(settingsService.addScanFolder).toHaveBeenCalledWith('/albums');
    expect(result.current.getValue('scan_folders')).toEqual(settings.scan_folders);
    expect(onSettingsChange).toHaveBeenCalledWith(settings);
  });

  it.each(['cancel', 'throw'])('leaves folders alone when the picker returns %s', async (outcome) => {
    const pickerError = new Error('picker failed');
    selectFolder.mockImplementation(async () => {
      if (outcome === 'throw') throw pickerError;
      return [];
    });
    const { result, onSettingsChange } = await openSettings();

    await act(() => result.current.handleAddScanFolder());

    expect(selectFolder).toHaveBeenCalledTimes(1);
    expect(settingsService.addScanFolder).not.toHaveBeenCalled();
    expect(onSettingsChange).not.toHaveBeenCalled();
    expect(result.current.error).toBeNull();
  });

  it('shows a failed add without publishing a folder change', async () => {
    selectFolder.mockResolvedValue(['/albums']);
    vi.mocked(settingsService.addScanFolder).mockRejectedValue(new Error('permission denied'));
    const { result, onSettingsChange } = await openSettings();

    await act(() => result.current.handleAddScanFolder());

    expect(result.current.error).toMatch(/permission denied/);
    expect(result.current.getValue('scan_folders')).toEqual(['/music']);
    expect(onSettingsChange).not.toHaveBeenCalled();
  });

  it('discards a cancelled removal', async () => {
    const { result } = await openSettings();
    act(() => result.current.handleRemoveScanFolder('/music'));
    expect(result.current.removeConfirmFolder).toBe('/music');
    act(() => result.current.handleCancelRemove());
    await act(() => result.current.handleConfirmRemove());

    expect(result.current.removeConfirmFolder).toBeNull();
    expect(settingsService.removeScanFolder).not.toHaveBeenCalled();
  });

  it.each([true, false])('closes confirmation and reports the removal outcome (success: %s)', async (ok) => {
    const settings = { ...mockSettings, scan_folders: [] };
    const remove = vi.mocked(settingsService.removeScanFolder);
    if (ok) remove.mockResolvedValue({ message: 'removed', settings });
    else remove.mockRejectedValue(new Error('removal failed'));
    const { result, onSettingsChange } = await openSettings();

    act(() => result.current.handleRemoveScanFolder('/music'));
    expect(remove).not.toHaveBeenCalled();
    await act(() => result.current.handleConfirmRemove());

    expect(remove).toHaveBeenCalledWith('/music');
    expect(result.current.removeConfirmFolder).toBeNull();
    expect(result.current.getValue('scan_folders')).toEqual(ok ? [] : ['/music']);
    expect(result.current.error).toBe(ok ? null : 'Failed to remove scan folder: removal failed');
    expect(onSettingsChange.mock.calls).toEqual(ok ? [[settings]] : []);
  });
});

describe('useSettingsDialog in-flight state and stale loads (#6462)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(settingsService.getSettings).mockResolvedValue(mockSettings);
  });

  it('sends one reset for two clicks in the same tick, and is busy until it settles', async () => {
    let finish!: (value: { message: string; settings: UserSettings }) => void;
    vi.mocked(settingsService.resetSettings).mockImplementation(
      () => new Promise((resolve) => { finish = resolve; })
    );
    const { result } = renderHook(() => useSettingsDialog({ open: true }));
    await act(async () => {});

    let first!: Promise<void>;
    act(() => {
      first = result.current.handleReset();
      void result.current.handleReset();
    });

    expect(settingsService.resetSettings).toHaveBeenCalledTimes(1);
    expect(result.current.isBusy).toBe(true);
    expect(result.current.isSaving).toBe(false); // not reported as a save

    await act(async () => {
      finish({ message: 'reset', settings: mockSettings });
      await first;
    });
    expect(result.current.isBusy).toBe(false);
  });

  it('refuses a folder removal while another mutation is in flight', async () => {
    let finish!: (value: { message: string; settings: UserSettings }) => void;
    vi.mocked(settingsService.resetSettings).mockImplementation(
      () => new Promise((resolve) => { finish = resolve; })
    );
    const { result } = renderHook(() => useSettingsDialog({ open: true }));
    await act(async () => {});

    let reset!: Promise<void>;
    act(() => {
      reset = result.current.handleReset();
      result.current.handleRemoveScanFolder('/music');
    });
    await act(async () => {
      await result.current.handleConfirmRemove();
    });

    expect(settingsService.removeScanFolder).not.toHaveBeenCalled();
    await act(async () => {
      finish({ message: 'reset', settings: mockSettings });
      await reset;
    });
  });

  it('keeps the newer settings when an older load resolves last', async () => {
    const older = { ...mockSettings, cache_size: 111 };
    const newer = { ...mockSettings, cache_size: 222 };
    let resolveOlder!: (value: UserSettings) => void;
    vi.mocked(settingsService.getSettings)
      .mockImplementationOnce(() => new Promise((resolve) => { resolveOlder = resolve; }))
      .mockResolvedValueOnce(newer);

    const { result, rerender } = renderHook(
      ({ open }: { open: boolean }) => useSettingsDialog({ open }),
      { initialProps: { open: true } }
    );
    // Close and reopen before the first load answers.
    rerender({ open: false });
    rerender({ open: true });
    await act(async () => {});
    expect(result.current.getValue('cache_size')).toBe(222);

    await act(async () => {
      resolveOlder(older);
    });

    expect(result.current.getValue('cache_size')).toBe(222);
    expect(result.current.loading).toBe(false);
  });
});
