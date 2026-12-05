/**
 * Table Styles - Reusable table component styles for detail views
 *
 * Consolidates styled table components used in track listings.
 */

import { Box, TableRow, styled } from '@mui/material';
import { tokens } from '@/design-system';
import { themeVars } from '@/theme/semanticTheme';

/**
 * StyledTableRow - Interactive table row with hover effects and current track highlighting
 * Used in AlbumDetailView and ArtistDetailView for track listings
 */
export const StyledTableRow = styled(TableRow)({
  cursor: 'pointer',
  transition: tokens.transitions.background,
  '&:hover': {
    backgroundColor: tokens.colors.opacityScale.accent.ultraLight,
    '& .play-icon': {
      opacity: 1
    }
  },
  '&.current-track': {
    backgroundColor: tokens.colors.opacityScale.accent.lighter,
    // accentText, not the brand fill: the fill is 4.08:1 on the light canvas (#6408).
    '& .track-number': {
      color: themeVars.accentText
    },
    '& .track-title': {
      color: themeVars.accentText,
      fontWeight: tokens.typography.fontWeight.bold
    }
  }
});

/**
 * PlayIcon - Icon container that appears on row hover
 * Animates in/out when hovering over track rows
 */
export const PlayIcon = styled(Box)({
  opacity: 0,
  transition: tokens.transitions.opacity,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center'
});
