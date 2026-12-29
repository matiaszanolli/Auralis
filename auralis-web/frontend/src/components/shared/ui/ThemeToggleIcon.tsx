
import LightMode from '@mui/icons-material/LightMode';
import DarkMode from '@mui/icons-material/DarkMode';
import { ThemeToggleIconContainer } from './ThemeToggle.styles';
import { tokens, withOpacity } from '@/design-system';
import { themeVars } from '@/theme/semanticTheme';

interface ThemeToggleIconProps {
  isDark: boolean;
  iconSize: number;
}

/**
 * ThemeToggleIcon - Animated icon that shows light/dark mode
 *
 * Features:
 * - Rotates between light and dark mode icons
 * - Glow effect for active mode
 * - Smooth transition animation
 */
export const ThemeToggleIcon = ({ isDark, iconSize }: ThemeToggleIconProps) => {
  return (
    <ThemeToggleIconContainer sx={{ transform: isDark ? 'rotate(0deg)' : 'rotate(180deg)' }}>
      {isDark ? (
        <DarkMode
          sx={{
            fontSize: iconSize,
            color: themeVars.warning,
            filter: `drop-shadow(0 0 8px ${withOpacity(tokens.colors.semantic.warning, 0.6)})`,
            transition: tokens.transitions.state_inOut,
          }}
        />
      ) : (
        <LightMode
          sx={{
            fontSize: iconSize,
            color: tokens.colors.accent.primary,
            filter: `drop-shadow(0 0 8px ${tokens.colors.opacityScale.accent.veryStrong})`,
            transition: tokens.transitions.state_inOut,
          }}
        />
      )}
    </ThemeToggleIconContainer>
  );
};

export default ThemeToggleIcon;
