import { DialogActions } from '@mui/material';
import { CancelButton } from '@/components/library/Styles/Button.styles';
import { Button } from '@/design-system';

interface PlaylistDialogActionsProps {
  loading: boolean;
  nameEmpty: boolean;
  submitLabel: string;
  busyLabel: string;
  onSubmit: () => void;
  onCancel: () => void;
}

/**
 * PlaylistDialogActions - Cancel and submit buttons
 *
 * Submit is disabled while the name is empty; both are disabled while loading.
 */
export const PlaylistDialogActions = ({
  loading,
  nameEmpty,
  submitLabel,
  busyLabel,
  onSubmit,
  onCancel,
}: PlaylistDialogActionsProps) => {
  return (
    <DialogActions sx={{ p: 2, pt: 1 }}>
      <CancelButton onClick={onCancel} disabled={loading}>
        Cancel
      </CancelButton>
      <Button variant="primary" onClick={onSubmit} disabled={nameEmpty || loading}>
        {loading ? busyLabel : submitLabel}
      </Button>
    </DialogActions>
  );
};
