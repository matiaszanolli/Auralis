import { Box, styled } from '@mui/material';
import { tokens } from '@/design-system';
import { themeVars } from '@/theme/semanticTheme';

/** The glass surface of the library status cards in Settings. */
export const GlassStatusCard = styled(Box)({
  // #6056: glass.subtle.background is a dark tint with no light-mode variant
  // (secondary text fell to 3.5:1 on it); surfaceTranslucent resolves per mode (#4534).
  background: themeVars.surfaceTranslucent,
  backdropFilter: tokens.glass.subtle.backdropFilter,
  border: tokens.glass.subtle.border,
  boxShadow: tokens.glass.subtle.boxShadow,
  borderRadius: tokens.borderRadius.sm,
  overflow: 'hidden',
});
