/**
 * Reset, Save and the folder add/remove buttons are disabled while any settings mutation is in
 * flight (#6462). Reset was disabled only by isSaving, which a reset never set, so a double click
 * sent two resets.
 */

import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@/test/test-utils';
import SettingsDialogFooter from '../SettingsDialogFooter';
import FoldersList from '../FoldersList';

const footer = { onReset: vi.fn(), onCancel: vi.fn(), onSave: vi.fn() };

describe('settings buttons while a mutation is in flight (#6462)', () => {
  it('disables Reset and Save, but not Cancel, during a non-save mutation', () => {
    render(<SettingsDialogFooter {...footer} isBusy />);

    expect(screen.getByRole('button', { name: /reset to defaults/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /save changes/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /cancel/i })).toBeEnabled();
  });

  it('leaves the footer enabled when idle', () => {
    render(<SettingsDialogFooter {...footer} />);

    expect(screen.getByRole('button', { name: /reset to defaults/i })).toBeEnabled();
    expect(screen.getByRole('button', { name: /save changes/i })).toBeEnabled();
  });

  it('disables adding and removing folders', () => {
    render(<FoldersList scanFolders={['/music']} onAddFolder={vi.fn()} onRemoveFolder={vi.fn()} disabled />);

    expect(screen.getByRole('button', { name: /add folder/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /remove this folder/i })).toBeDisabled();
  });
});
