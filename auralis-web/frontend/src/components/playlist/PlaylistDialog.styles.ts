import { styled, Box } from '@mui/material';
import { tokens } from '@/design-system';
import { themeVars } from '@/theme/semanticTheme';

export const DialogContentBox = styled(Box)({
  paddingTop: tokens.spacing.md,
  display: 'flex',
  flexDirection: 'column',
  gap: tokens.spacing.md,
});

export const TrackCountBox = styled(Box)({
  padding: tokens.spacing.md,
  background: tokens.colors.opacityScale.accent.veryLight,
  borderRadius: tokens.borderRadius.sm,
  border: `1px solid ${tokens.colors.opacityScale.accent.standard}`,
});

export const TrackCountText = styled(Box)({
  color: themeVars.textSecondary,
  fontSize: tokens.typography.fontSize.base,
});
