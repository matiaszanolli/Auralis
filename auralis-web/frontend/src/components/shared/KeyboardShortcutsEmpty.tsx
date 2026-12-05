
import { Typography } from '@mui/material';
import Keyboard from '@mui/icons-material/Keyboard';
import { EmptyStateBox } from './KeyboardShortcutsHelp.styles';

/**
 * KeyboardShortcutsEmpty - Empty state when no shortcuts are configured
 *
 * Displays:
 * - Large keyboard icon
 * - Helpful message explaining why no shortcuts are shown
 */
export const KeyboardShortcutsEmpty = () => {
  return (
    <EmptyStateBox>
      <Keyboard sx={{ fontSize: 64, mb: 2, opacity: 0.3 }} />
      <Typography variant="h6" gutterBottom>
        No keyboard shortcuts configured
      </Typography>
      <Typography variant="body2">
        No shortcuts are registered. Single-key shortcuts can be turned on in Settings, under Interface.
      </Typography>
    </EmptyStateBox>
  );
};

export default KeyboardShortcutsEmpty;
