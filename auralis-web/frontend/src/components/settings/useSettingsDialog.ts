import { useState, useEffect, useCallback, useRef } from 'react';
import { useLatestRequestGuard } from '@/hooks/shared/useLatestRequestGuard';
import { failureMessage } from '@/utils/errorGuards';
import { settingsService, UserSettings, SettingsUpdate, type OnSettingChange } from '@/services/settingsService';
import { getElectronAPI } from '@/utils/electron';
import { describeScanError } from '@/utils/scanErrors';

/** The one settings mutation in flight; the dialog runs at most one at a time (#6462). */
export type SettingsOperation = 'save' | 'reset' | 'add-folder' | 'remove-folder';

export interface UseSettingsDialogProps {
  open: boolean;
  onSettingsChange?: (settings: UserSettings) => void;
  onSettingsReset?: (settings: UserSettings) => void;
}

/**
 * The Electron folder picker's choice, or null when it was cancelled or is unavailable.
 * prompt() is not supported in Electron, so there is no browser fallback.
 */
async function pickFolder(): Promise<string | null> {
  const electronAPI = getElectronAPI();
  if (!electronAPI?.selectFolder) return null;
  try {
    const result = await electronAPI.selectFolder();
    return result?.[0] ?? null;
  } catch (err) {
    console.error('Electron folder picker failed:', err);
    return null;
  }
}

/**
 * useSettingsDialog - Manages settings dialog state and operations
 *
 * Handles:
 * - Loading settings
 * - Tracking pending changes
 * - Saving settings (with isSaving indicator); every mutation sets `isBusy`
 * - Resetting to defaults
 * - Folder operations (add, remove with confirm state)
 * - Triggering an immediate library scan
 */
export const useSettingsDialog = ({ open, onSettingsChange, onSettingsReset }: UseSettingsDialogProps) => {
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [loading, setLoading] = useState(true);
  const [pendingChanges, setPendingChanges] = useState<SettingsUpdate>({});
  const [operation, setOperation] = useState<SettingsOperation | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Folder pending removal — non-null means confirm dialog is open
  const [removeConfirmFolder, setRemoveConfirmFolder] = useState<string | null>(null);

  // A load overtaken by a later load, or by a mutation's result, drops its answer: closing and
  // reopening quickly started two loads, and the older one resolving last won (#6462).
  const beginLoad = useLatestRequestGuard();
  // Set synchronously, so a second click in the same tick is refused before state re-renders.
  const busyRef = useRef(false);

  const loadSettings = useCallback(async () => {
    const isStale = beginLoad();
    setLoading(true);
    setError(null);
    try {
      const data = await settingsService.getSettings();
      if (!isStale()) setSettings(data);
    } catch (err) {
      if (isStale()) return;
      console.error('Failed to load settings:', err);
      setError(failureMessage('Failed to load settings', err));
    } finally {
      if (!isStale()) setLoading(false);
    }
  }, [beginLoad]);

  /** Store a mutation's result; it is newer than any load still in flight. */
  const applySettings = useCallback(
    (next: UserSettings) => {
      beginLoad();
      setSettings(next);
      setLoading(false);
    },
    [beginLoad]
  );

  /** Run one mutation at a time: a call made while another is in flight is dropped (#6462). */
  const runExclusive = useCallback(
    async (op: SettingsOperation, mutation: () => Promise<void>) => {
      if (busyRef.current) return;
      busyRef.current = true;
      setOperation(op);
      try {
        await mutation();
      } finally {
        busyRef.current = false;
        setOperation(null);
      }
    },
    []
  );

  // Load settings when the dialog opens; discard unsaved edits when it closes.
  useEffect(() => {
    if (open) {
      loadSettings();
    } else {
      // #5618: Cancel, Esc and the backdrop click all just close the dialog
      // (SettingsDialog wires onCancel={onClose}), and ComfortableApp keeps
      // this hook mounted for the app lifetime — so without this, cancelled
      // edits survived in pendingChanges, getValue re-displayed them as if
      // stored, and the next Save silently committed them.
      setPendingChanges({});
      setError(null);
      setRemoveConfirmFolder(null);
    }
  }, [open, loadSettings]);

  const handleSettingChange = useCallback<OnSettingChange>((key, value) => {
    setPendingChanges((prev) => ({ ...prev, [key]: value }));
  }, []);

  const handleSave = useCallback(
    async (onClose: () => void) => {
      if (Object.keys(pendingChanges).length === 0) {
        onClose();
        return;
      }

      await runExclusive('save', async () => {
        setError(null);
        try {
          const result = await settingsService.updateSettings(pendingChanges);
          applySettings(result);
          setPendingChanges({});
          onSettingsChange?.(result);
          onClose();
        } catch (err) {
          console.error('Failed to save settings:', err);
          setError(failureMessage('Failed to save settings', err));
        }
      });
    },
    [pendingChanges, onSettingsChange, runExclusive, applySettings]
  );

  const handleReset = useCallback(
    () =>
      runExclusive('reset', async () => {
        setError(null);
        try {
          const result = await settingsService.resetSettings();
          applySettings(result.settings);
          setPendingChanges({});
          onSettingsReset?.(result.settings);
        } catch (err) {
          console.error('Failed to reset settings:', err);
          setError(failureMessage('Failed to reset settings', err));
        }
      }),
    [onSettingsReset, runExclusive, applySettings]
  );

  // Busy from the picker opening, so a second click cannot open a second picker.
  const handleAddScanFolder = useCallback(
    () =>
      runExclusive('add-folder', async () => {
        const folder = await pickFolder();
        if (!folder) return;
        setError(null);
        try {
          const result = await settingsService.addScanFolder(folder);
          applySettings(result.settings);
          onSettingsChange?.(result.settings);
          // Auto-scanner wakes up via reload_config() on the backend — no manual scan trigger needed
        } catch (err) {
          console.error('Failed to add scan folder:', err);
          setError(failureMessage('Failed to add scan folder', err));
        }
      }),
    [onSettingsChange, runExclusive, applySettings]
  );

  /** Open the remove-confirm dialog for the given folder */
  const handleRemoveScanFolder = useCallback((folder: string) => {
    setRemoveConfirmFolder(folder);
  }, []);

  /** Confirm and execute the pending folder removal */
  const handleConfirmRemove = useCallback(async () => {
    if (!removeConfirmFolder) return;
    const folder = removeConfirmFolder;
    setRemoveConfirmFolder(null);
    await runExclusive('remove-folder', async () => {
      setError(null);
      try {
        const result = await settingsService.removeScanFolder(folder);
        applySettings(result.settings);
        onSettingsChange?.(result.settings);
      } catch (err) {
        console.error('Failed to remove scan folder:', err);
        setError(failureMessage('Failed to remove scan folder', err));
      }
    });
  }, [removeConfirmFolder, onSettingsChange, runExclusive, applySettings]);

  const handleCancelRemove = useCallback(() => {
    setRemoveConfirmFolder(null);
  }, []);

  /** Trigger an immediate library scan on the currently configured folders */
  const handleScanNow = useCallback(async (folders: string[]) => {
    if (folders.length === 0) return;
    setError(null);
    try {
      await settingsService.triggerLibraryScan(folders);
    } catch (err) {
      // Keep the backend's reason (already scanning, rate limited, timed out…)
      // instead of one generic failure (#5914); "already scanning" is not a fault.
      const { message, informational } = describeScanError(err);
      if (!informational) console.error('Failed to trigger scan:', err);
      setError(message);
    }
  }, []);

  const getValue = useCallback(
    <K extends keyof SettingsUpdate>(key: K): SettingsUpdate[K] | null => {
      if (key in pendingChanges) {
        return pendingChanges[key];
      }
      return settings ? (settings[key as keyof UserSettings] as SettingsUpdate[K]) : null;
    },
    [settings, pendingChanges]
  );

  return {
    settings,
    loading,
    pendingChanges,
    operation,
    isSaving: operation === 'save',
    isBusy: operation !== null,
    error,
    removeConfirmFolder,
    handleSettingChange,
    handleSave,
    handleReset,
    handleAddScanFolder,
    handleRemoveScanFolder,
    handleConfirmRemove,
    handleCancelRemove,
    handleScanNow,
    getValue,
  };
};
