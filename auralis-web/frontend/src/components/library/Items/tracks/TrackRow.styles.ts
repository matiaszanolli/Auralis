
import { tokens, mediaBelow } from '@/design-system';
import { themeVars } from '@/theme/semanticTheme';
import { IconButton } from '@/design-system';
import { Box, Typography, styled } from '@mui/material';

export const RowContainer = styled(Box)<{ iscurrent?: string }>(
  ({ iscurrent }) => ({
    display: 'flex',
    alignItems: 'center',
    height: '44px',                                      // Phase 2: Tighter vertical rhythm (was 48px)
    padding: `0 ${tokens.spacing.md}`,
    borderRadius: tokens.borderRadius.sm,
    cursor: 'pointer',
    transition: tokens.transitions.hover_out, // Smooth easing
    position: 'relative',
    marginBottom: tokens.spacing.xs,                     // Phase 2: Tighter spacing (was sm)

    // Playback Dominance (Phase 1): dim non-playing rows' artwork while any track is playing.
    // Read from the list container's data attribute (#5660), not a per-row prop (a prop
    // re-rendered every row on each play/pause). Only the artwork dims: element opacity on the
    // row also faded its text to 2.5-3.9:1, below WCAG AA (#6031).
    '[data-any-playing="true"] &': {
      '& .track-row-art': { opacity: iscurrent === 'false' ? 0.6 : 1 },
    },

    // Current track: Enhanced presence with glow and gradient (Phase 1)
    ...(iscurrent === 'true' && {
      background: `linear-gradient(90deg, ${tokens.colors.opacityScale.accent.light} 0%, transparent 100%)`,
      border: `1px solid ${tokens.colors.opacityScale.accent.standard}`,
      boxShadow: `
        0 4px 16px ${tokens.colors.opacityScale.accent.lighter},
        0 0 0 1px ${tokens.colors.opacityScale.accent.veryLight},
        inset 0 0 20px ${tokens.colors.opacityScale.accent.ultraLight}
      `,
      // Slow shimmer animation (Phase 1) - "the room lights dim when music starts"
      animation: 'playbackShimmer 4s ease-in-out infinite',
      '@keyframes playbackShimmer': {
        '0%, 100%': { transform: 'scale(1)' },
        '50%': { transform: 'scale(1.005)' },
      },
    }),

    // Non-current row: Transparent background
    ...(iscurrent === 'false' && {
      background: 'transparent',
      border: '1px solid transparent',
      boxShadow: 'none',
    }),

    '&:hover': {
      background: iscurrent === 'true'
        ? `linear-gradient(90deg, ${tokens.colors.opacityScale.accent.lighter} 0%, ${tokens.colors.opacityScale.accent.ultraLight} 100%)`
        : tokens.colors.opacityScale.accent.ultraLight,
      transform: 'translateX(4px) scale(1.005)', // Subtle scale for depth
      boxShadow: iscurrent === 'true'
        ? `0 6px 20px ${tokens.colors.opacityScale.accent.standard}, 0 0 0 1px ${tokens.colors.opacityScale.accent.veryLight}`
        : `0 2px 8px ${tokens.colors.opacityScale.dark.lighter}`,

      '& .track-number': {
        opacity: 0,
        transform: 'scale(0.8)',
      },

      '& .play-button': {
        opacity: 1,
        transform: 'scale(1)',
      },

      '& .more-button': {
        opacity: 1,
      },

      '& .track-title': {
        color: themeVars.accentText,
      },

      '& .track-row-art': {
        opacity: 1,
      },

      '& .album-art': {
        transform: 'scale(1.05)',
        boxShadow: `0 4px 12px ${tokens.colors.opacityScale.accent.strong}`,
      },
    },

    '&:active': {
      transform: 'translateX(2px) scale(0.995)',
    },

    // Keyboard focus ring (#2805, WCAG 2.1.1). The grid row around this box takes the focus.
    '[role="row"]:focus-visible &': {
      outline: `2px solid ${themeVars.accent}`,
      outlineOffset: '2px',
    },
    '[role="row"]:focus-within & .track-row-art': {  // keyboard focus undims like hover (#6031)
      opacity: 1,
    },
  })
);

export const ActiveIndicator = styled(Box)({
  position: 'absolute',
  left: 0,
  top: 0,
  bottom: 0,
  width: '3px',
  background: tokens.gradients.aurora,
  borderRadius: `0 ${tokens.borderRadius.sm} ${tokens.borderRadius.sm} 0`,
});

export const TrackNumberBox = styled(Box)({
  minWidth: '40px',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  position: 'relative',
});

export const TrackNumber = styled(Typography)<{ iscurrent?: string }>(({ iscurrent }) => ({
  fontSize: tokens.typography.fontSize.base,
  fontWeight: tokens.typography.fontWeight.medium,
  color: iscurrent === 'true' ? themeVars.accentText : themeVars.textSecondary,
  transition: tokens.transitions.hover_out,
}));

/**
 * PlayButton - Small icon button with play/pause state styling
 * 32px compact icon button with track-specific positioning and animations
 */
export const PlayButton = styled(IconButton)({
  width: '32px',
  height: '32px',
  minWidth: '32px',
  minHeight: '32px',
  padding: tokens.spacing.xs,
  flexShrink: 0,
  position: 'absolute',
  opacity: 0,
  transform: 'scale(0.8)',
  transition: tokens.transitions.hover_out,
  color: themeVars.accent,

  '& .MuiSvgIcon-root': {
    fontSize: tokens.typography.fontSize.lg,
  },

  '&:hover': {
    background: tokens.colors.opacityScale.accent.lighter,
    transform: 'scale(1.1)',
  },

  // #5342: opacity: 0 above hid this button from keyboard focus too — tabbing
  // onto it landed on an invisible control (WCAG 2.4.7). Same reveal pattern
  // as TrackTableRowItem's more-options button and SelectableTrackRow's
  // checkbox.
  '&:focus-visible, &.Mui-focusVisible': {
    opacity: 1,
    transform: 'scale(1)',
  },
});

export const AlbumArtThumbnail = styled(Box)({
  width: '40px',
  height: '40px',
  marginRight: tokens.spacing.md,
  borderRadius: tokens.borderRadius.sm,
  overflow: 'hidden',
  flexShrink: 0,
  background: tokens.gradients.aurora,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  transition: tokens.transitions.hover_out,

  '& img': {
    width: '100%',
    height: '100%',
    objectFit: 'cover',
    transition: tokens.transitions.transform,
  },
});

export const TrackInfo = styled(Box)({
  flex: 1,
  minWidth: 0,
  display: 'flex',
  flexDirection: 'column',
  justifyContent: 'center',
});

export const TrackTitle = styled(Typography)<{ iscurrent?: string }>(({ iscurrent }) => ({
  fontSize: tokens.typography.fontSize.base,
  fontWeight: iscurrent === 'true' ? tokens.typography.fontWeight.semibold : tokens.typography.fontWeight.medium,
  color: themeVars.textPrimary,
  opacity: iscurrent === 'true' ? 1 : 0.9,           // Phase 2: Subtle reduction for non-current (sheet music, not stage)
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
  lineHeight: 1.4,
  transition: `${tokens.transitions.color}, ${tokens.transitions.opacity}`,
}));

export const TrackArtist = styled(Typography)({
  fontSize: tokens.typography.fontSize.sm,
  fontWeight: tokens.typography.fontWeight.normal,
  color: themeVars.textSecondary,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
  lineHeight: 1.4,
});

export const TrackAlbum = styled(Typography)(
  {
    fontSize: tokens.typography.fontSize.sm,
    fontWeight: tokens.typography.fontWeight.normal,
    color: themeVars.textSecondary,
    minWidth: '200px',
    maxWidth: '300px',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    marginRight: tokens.spacing.md,
  },
  {
    [mediaBelow('md')]: {
      display: 'none',
    },
  }
);

export const TrackDuration = styled(Typography)({
  fontSize: tokens.typography.fontSize.sm,
  fontWeight: tokens.typography.fontWeight.normal,
  // #4635: was themeVars.textDisabled (40% white) AND opacity: 0.5, compounding
  // to ~20% effective alpha — roughly 1.9:1, near-invisible to everyone, on the
  // most-visited surface in the app. A duration is ordinary content, not a
  // disabled control, so AA's 4.5:1 applies with no exemption.
  //
  // The extra opacity is gone rather than retuned: textMuted is already the
  // intended third-level "ghosted" treatment, so multiplying it was double-
  // fading. Keeping the hierarchy (primary > secondary > muted) via the token
  // alone is what #4182 and #4451 did for the same pattern.
  color: themeVars.textMuted,
  minWidth: '50px',
  textAlign: 'right',
  marginRight: tokens.spacing.sm,
});

/**
 * MoreButton - Small icon button for track menu actions
 * 32px compact icon button with track-specific styling
 */
export const MoreButton = styled(IconButton)({
  width: '32px',
  height: '32px',
  minWidth: '32px',
  minHeight: '32px',
  padding: tokens.spacing.xs,
  flexShrink: 0,
  opacity: 0,
  transition: `opacity ${tokens.transitions.fast}`,
  color: themeVars.textSecondary,

  '& .MuiSvgIcon-root': {
    fontSize: tokens.typography.fontSize.lg,
  },

  '&:hover': {
    background: tokens.colors.opacityScale.accent.light,
    color: themeVars.accent,
  },

  // #5342: same invisible-on-focus gap as PlayButton above.
  '&:focus-visible, &.Mui-focusVisible': {
    opacity: 1,
  },
});
