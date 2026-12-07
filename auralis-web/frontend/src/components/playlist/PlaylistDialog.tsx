import type { ReactNode } from 'react';
import { DialogContent } from '@mui/material';
import { StyledDialog, StyledDialogTitle } from '@/components/library/Styles/Dialog.styles';
import { PlaylistFormFields } from './PlaylistFormFields';
import { PlaylistDialogActions } from './PlaylistDialogActions';
import type { usePlaylistForm } from './usePlaylistForm';

interface PlaylistDialogProps {
  open: boolean;
  title: string;
  submitLabel: string;
  busyLabel: string;
  form: ReturnType<typeof usePlaylistForm>;
  /** Shown below the form fields. */
  note?: ReactNode;
}

/** PlaylistDialog - The shell shared by the create and edit playlist dialogs */
export const PlaylistDialog = ({
  open,
  title,
  submitLabel,
  busyLabel,
  form,
  note,
}: PlaylistDialogProps) => (
  <StyledDialog open={open} onClose={form.handleClose} maxWidth="sm" fullWidth>
    <StyledDialogTitle>{title}</StyledDialogTitle>
    <DialogContent>
      <PlaylistFormFields
        name={form.name}
        onNameChange={form.setName}
        description={form.description}
        onDescriptionChange={form.setDescription}
        loading={form.loading}
        onKeyDown={form.handleKeyPress}
      >
        {note}
      </PlaylistFormFields>
    </DialogContent>
    <PlaylistDialogActions
      loading={form.loading}
      nameEmpty={!form.name.trim()}
      submitLabel={submitLabel}
      busyLabel={busyLabel}
      onSubmit={form.handleSubmit}
      onCancel={form.handleClose}
    />
  </StyledDialog>
);
