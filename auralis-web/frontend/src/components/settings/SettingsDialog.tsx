import { useState } from 'react';
import {
  Alert,
  Skeleton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogContentText,
  DialogActions,
} from '@mui/material';
import { Button } from '@/design-system';
import { UserSettings } from '@/services/settingsService';
import { StyledDialog } from '@/components/library/Styles/Dialog.styles';
import { SettingsDialogContent as StyledContent } from './SettingsDialog.styles';
import { SETTINGS_PANEL_ID, SettingsTabNav, settingsTabId } from './SettingsTabNav';
import SettingsDialogHeader from './SettingsDialogHeader';
import SettingsDialogContentComponent from './SettingsDialogContent';
import SettingsDialogFooter from './SettingsDialogFooter';
import { useSettingsDialog } from './useSettingsDialog';
import { useScanProgress } from '@/hooks/library/useScanProgress';

interface SettingsDialogProps {
  open: boolean;
  onClose: () => void;
  /** Called after a successful save. */
  onSettingsChange?: (settings: UserSettings) => void;
  /** Called after settings are reset to defaults (not a save, so not `onSettingsChange`). */
  onSettingsReset?: (settings: UserSettings) => void;
}

export const SettingsDialog = ({
  open,
  onClose,
  onSettingsChange,
  onSettingsReset,
}: SettingsDialogProps) => {
  const [activeTab, setActiveTab] = useState(0);

  const {
    loading,
    isSaving,
    isBusy,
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
    error,
  } = useSettingsDialog({ open, onSettingsChange, onSettingsReset });

  const { isScanning } = useScanProgress();

  const handleScanNowClick = () => {
    const folders: string[] = getValue('scan_folders') ?? [];
    handleScanNow(folders);
  };

  return (
    <>
      <StyledDialog open={open} onClose={onClose} maxWidth="md" fullWidth>
        <SettingsDialogHeader onClose={onClose} />

        {error && <Alert severity="error" sx={{ mx: 3, mt: 2 }}>{error}</Alert>}

        <SettingsTabNav
          activeTab={activeTab}
          onTabChange={(_e, v) => setActiveTab(v)}
          isScanning={isScanning}
        />

        {loading ? (
          // The tabs point at this panel (aria-controls), so it exists while loading too (#6074).
          <StyledContent>
            <div role="tabpanel" id={SETTINGS_PANEL_ID} aria-labelledby={settingsTabId(activeTab)} aria-busy="true">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton
                  key={i}
                  variant="rectangular"
                  height={48}
                  sx={{ mb: 2, borderRadius: 1 }}
                />
              ))}
            </div>
          </StyledContent>
        ) : (
          <SettingsDialogContentComponent
            activeTab={activeTab}
            getValue={getValue}
            onSettingChange={handleSettingChange}
            onAddFolder={handleAddScanFolder}
            onRemoveFolder={handleRemoveScanFolder}
            foldersBusy={isBusy}
            onScanNow={handleScanNowClick}
          />
        )}

        <SettingsDialogFooter
          onReset={handleReset}
          onCancel={onClose}
          onSave={() => handleSave(onClose)}
          isSaving={isSaving}
          isBusy={isBusy}
        />
      </StyledDialog>

      {/* Folder removal confirmation dialog */}
      <Dialog open={removeConfirmFolder !== null} onClose={handleCancelRemove} maxWidth="xs">
        <DialogTitle>Remove folder?</DialogTitle>
        <DialogContent>
          <DialogContentText>
            <strong>{removeConfirmFolder}</strong>
            <br />
            Files will remain on disk. Tracks from this folder will be removed from the library.
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button variant="ghost" onClick={handleCancelRemove}>Cancel</Button>
          <Button variant="danger" onClick={handleConfirmRemove}>Remove</Button>
        </DialogActions>
      </Dialog>
    </>
  );
};

export default SettingsDialog;
