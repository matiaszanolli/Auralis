/**
 * Button Styles - Dialog button styles for library components
 *
 * Primary actions use the design-system `<Button variant="primary">` as it is.
 * Color tokens are sourced from '@/design-system' for consistency.
 */

import { Button } from '@/design-system';
import { themeVars } from '@/theme/semanticTheme';
import { styled } from '@mui/material';
import { tokens } from '@/design-system';

/**
 * CancelButton - Secondary button with glass hover effect (Design Language v1.2.0)
 * Used in dialog action bars
 */
export const CancelButton = styled(Button)({
  color: themeVars.textSecondary,
  textTransform: 'none',
  borderRadius: tokens.borderRadius.md,                   // 12px - softer, more organic
  padding: `${tokens.spacing.xs} ${tokens.spacing.lg}`,  // 4px vertical, 20px horizontal

  '&:hover': {
    backgroundColor: themeVars.surfaceTranslucent,      // Glass effect on hover
    backdropFilter: tokens.glass.subtle.backdropFilter,   // 20px blur for glossy feel
    color: themeVars.textPrimary,
  },

  transition: `${tokens.transitions.all}, backdrop-filter ${tokens.transitions.base}`,
});
