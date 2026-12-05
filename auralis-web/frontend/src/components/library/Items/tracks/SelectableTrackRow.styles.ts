/**
 * SelectableTrackRow Styled Components
 */

import { Box, Checkbox, styled } from '@mui/material';
import { tokens } from '@/design-system';

export const SelectableContainer = styled(Box, {
  shouldForwardProp: (prop) => prop !== 'isSelected',
})<{ isSelected: boolean }>(({ isSelected }) => ({
  display: 'flex',
  alignItems: 'center',
  gap: tokens.spacing.cluster,
  padding: `${tokens.spacing.xs} ${tokens.spacing.cluster}`,
  borderRadius: tokens.borderRadius.sm,
  backgroundColor: isSelected ? tokens.colors.opacityScale.accent.lighter : 'transparent',
  border: isSelected ? `1px solid ${tokens.colors.opacityScale.accent.strong}` : '1px solid transparent',
  transition: tokens.transitions.hover_out,
  cursor: 'pointer',
  // The row's focus ring is drawn on the track box (TrackRow.styles).
  '&:focus-visible': { outline: 'none' },
  '&:hover': {
    backgroundColor: isSelected ? tokens.colors.opacityScale.accent.standard : tokens.colors.opacityScale.accent.ultraLight,
    '& .selection-checkbox': {
      opacity: 1,
    },
  },
}));

export const StyledCheckbox = styled(Checkbox)({
  color: tokens.colors.opacityScale.accent.lighter,
  opacity: 0,
  transition: tokens.transitions.opacity,
  '&.Mui-checked': {
    color: tokens.colors.accent.primary,
    opacity: 1,
  },
  '&.visible': {
    opacity: 1,
  },
  '&.Mui-focusVisible': {
    opacity: 1,
  },
  '& .MuiSvgIcon-root': {
    fontSize: tokens.typography.fontSize.lg,
  },
});

export const TrackContainer = styled(Box)({
  flex: 1,
  minWidth: 0, // Allow text truncation
});
