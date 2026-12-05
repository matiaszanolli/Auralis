
import { Box, Divider, Typography } from '@mui/material';
import { tokens } from '@/design-system';
import { ShortcutDefinition } from '@/services/keyboardShortcutsService';
import {
  CategorySection,
  ShortcutRow,
  ShortcutDescription,
  ShortcutKey,
  CategoryTitle,
} from './KeyboardShortcutsHelp.styles';

/**
 * Keys that act on the focused row of a track list (#6409). They are handled by the list
 * itself, not the global shortcut table, so they are listed here rather than derived.
 */
const TRACK_LIST_KEYS: ReadonlyArray<readonly [description: string, keys: string]> = [
  ['Move between tracks', '↑ / ↓'],
  ['Reach the focused track\'s checkbox, Play and More controls', '← / →'],
  ['Play the focused track', 'Enter'],
  ['Select or deselect the focused track', 'Ctrl/⌘ + Space'],
  ['Open the focused track\'s menu', 'Shift + F10'],
];

interface ShortcutCategory {
  category: string;
  shortcuts: ShortcutDefinition[];
  icon: string;
}

interface KeyboardShortcutsListProps {
  categories: ShortcutCategory[];
  formatShortcut: (shortcut: ShortcutDefinition) => string;
}

/**
 * KeyboardShortcutsList - Renders grouped shortcut categories
 *
 * Displays:
 * - Category sections with icons
 * - Individual shortcuts with descriptions and key combinations
 * - Footer hint about showing dialog with ?
 */
export const KeyboardShortcutsList = ({
  categories,
  formatShortcut,
}: KeyboardShortcutsListProps) => {
  return (
    <>
      {categories.map((cat) => (
        <CategorySection key={cat.category} elevation={0}>
          <CategoryTitle>
            <span>{cat.icon}</span>
            {cat.category}
          </CategoryTitle>
          {cat.shortcuts.map((shortcut) => (
            <ShortcutRow key={shortcut.description}>
              <ShortcutDescription>
                {shortcut.description}
              </ShortcutDescription>
              <ShortcutKey>
                {formatShortcut(shortcut)}
              </ShortcutKey>
            </ShortcutRow>
          ))}
        </CategorySection>
      ))}

      <CategorySection elevation={0}>
        <CategoryTitle>
          <span>🎵</span>
          Track list
        </CategoryTitle>
        {TRACK_LIST_KEYS.map(([description, keys]) => (
          <ShortcutRow key={description}>
            <ShortcutDescription>{description}</ShortcutDescription>
            <ShortcutKey>{keys}</ShortcutKey>
          </ShortcutRow>
        ))}
      </CategorySection>

      <Divider sx={{ my: 3, borderColor: tokens.colors.opacityScale.accent.ultraLight }} />

      <Box sx={{ textAlign: 'center', color: tokens.colors.opacityScale.accent.standard }}>
        <Typography variant="body2">
          Press <strong>?</strong> anytime to show this dialog
        </Typography>
      </Box>
    </>
  );
};

export default KeyboardShortcutsList;
