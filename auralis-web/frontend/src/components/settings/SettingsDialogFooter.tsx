
import ResetIcon from '@mui/icons-material/RestartAlt';
import { CircularProgress } from '@mui/material';
import { SettingsDialogActions, SaveButtonGradient, FlexSpacer } from './SettingsDialog.styles';
import { Button } from '@/design-system';

interface SettingsDialogFooterProps {
  onReset: () => void;
  onCancel: () => void;
  onSave: () => void;
  isSaving?: boolean;
  /** Any settings mutation (save, reset, folder add/remove) is in flight (#6462). */
  isBusy?: boolean;
}

/**
 * SettingsDialogFooter - Dialog footer with action buttons
 *
 * Shows a saving spinner while the save request is in flight; Reset and Save are disabled while any
 * mutation is, so a double click cannot send a second reset (#6462).
 */
export const SettingsDialogFooter = ({
  onReset,
  onCancel,
  onSave,
  isSaving = false,
  isBusy = isSaving,
}: SettingsDialogFooterProps) => {
  return (
    <SettingsDialogActions>
      <Button onClick={onReset} startIcon={<ResetIcon />} variant="danger" disabled={isBusy}>
        Reset to Defaults
      </Button>
      <FlexSpacer />
      <Button onClick={onCancel} variant="ghost" disabled={isSaving}>
        Cancel
      </Button>
      <Button
        onClick={onSave}
        variant="primary"
        sx={SaveButtonGradient}
        disabled={isBusy}
        startIcon={isSaving ? <CircularProgress size={16} color="inherit" /> : undefined}
      >
        {isSaving ? 'Saving…' : 'Save Changes'}
      </Button>
    </SettingsDialogActions>
  );
};

export default SettingsDialogFooter;
