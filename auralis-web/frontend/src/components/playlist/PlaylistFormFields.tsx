import { KeyboardEvent, ReactNode } from 'react';
import { StyledTextField } from '@/components/library/Styles/FormFields.styles';
import { DialogContentBox } from './PlaylistDialog.styles';

interface PlaylistFormFieldsProps {
  name: string;
  onNameChange: (value: string) => void;
  description: string;
  onDescriptionChange: (value: string) => void;
  loading: boolean;
  onKeyDown: (e: KeyboardEvent) => void;
  /** Shown below the inputs. */
  children?: ReactNode;
}

/**
 * PlaylistFormFields - Form inputs for playlist name and description
 *
 * Displays:
 * - Name input field (required, with autofocus)
 * - Description textarea (optional)
 * - Keyboard shortcut support (Enter to submit)
 */
export const PlaylistFormFields = ({
  name,
  onNameChange,
  description,
  onDescriptionChange,
  loading,
  onKeyDown,
  children,
}: PlaylistFormFieldsProps) => {
  return (
    <DialogContentBox>
      <StyledTextField
        autoFocus
        label="Playlist Name"
        fullWidth
        value={name}
        onChange={(e) => onNameChange(e.target.value)}
        onKeyDown={onKeyDown}
        disabled={loading}
        placeholder="Enter playlist name"
      />
      <StyledTextField
        label="Description (Optional)"
        fullWidth
        multiline
        rows={3}
        value={description}
        onChange={(e) => onDescriptionChange(e.target.value)}
        disabled={loading}
        placeholder="Add a description for your playlist"
      />
      {children}
    </DialogContentBox>
  );
};
