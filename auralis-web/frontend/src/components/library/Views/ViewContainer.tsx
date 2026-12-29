/**
 * ViewContainer Component
 *
 * Reusable container for library views (albums, artists).
 * Handles layout, header with gradient title, and content scrolling.
 *
 * Layout:
 * - Main content area (full width if no right pane)
 * - Optional right pane (e.g., Album Character Pane)
 */

import { ReactNode, useEffect, useRef } from 'react';
import { Container, Box, Typography } from '@mui/material';
import { tokens } from '@/design-system';
import { themeVars } from '@/theme/semanticTheme';

interface ViewContainerProps {
  icon: string;
  title: string;
  subtitle: string;
  children: ReactNode;
  /** Optional right sidebar content (e.g., Album Character Pane) */
  rightPane?: ReactNode;
  /** Optional header actions (e.g., sort selector) */
  headerActions?: ReactNode;
}

export const ViewContainer = ({
  icon,
  title,
  subtitle,
  children,
  rightPane,
  headerActions,
}: ViewContainerProps) => {
  const titleRef = useRef<HTMLHeadingElement>(null);

  // Focus the view's heading when the container mounts. This covers returning
  // from any detail view (Back): the detail unmounts and focus would otherwise
  // fall to <body>, so landing on the grid heading keeps keyboard/screen-reader
  // navigation oriented (#6407). `tabIndex={-1}` keeps it off the Tab order.
  useEffect(() => {
    titleRef.current?.focus({ preventScroll: true });
  }, []);

  return (
    <Box
      sx={{
        display: 'flex',
        minHeight: '100%',
      }}
    >
      {/* Main content area — no overflow, scrolls within the app scroll container (APP_MAIN_SCROLL_ID) */}
      <Box
        sx={{
          flex: 1,
        }}
      >
        <Container
          maxWidth="xl"
          sx={{
            py: tokens.spacing.xl,
            px: { xs: tokens.spacing.lg, lg: tokens.spacing.section },
          }}
        >
          <Box sx={{
            mb: tokens.spacing.xl,
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
          }}>
            <Box>
              <Typography
                variant="h3"
                component="h1"
                gutterBottom
                ref={titleRef}
                tabIndex={-1}
                sx={{
                  fontWeight: tokens.typography.fontWeight.semibold,
                  color: themeVars.textPrimary,
                  letterSpacing: '-0.02em',
                  outline: 'none',
                }}>
                <Box component="span" aria-hidden="true" sx={{ color: themeVars.accent, mr: tokens.spacing.cluster }}>
                  {icon}
                </Box>
                {title}
              </Typography>
              <Typography variant="subtitle1" sx={{
                color: themeVars.textSecondary,
              }}>
                {subtitle}
              </Typography>
            </Box>
            {headerActions && (
              <Box sx={{ mt: tokens.spacing.sm }}>
                {headerActions}
              </Box>
            )}
          </Box>
          <Box sx={{ width: '100%' }}>
            {children}
          </Box>
        </Container>
      </Box>
      {/* Optional right pane */}
      {rightPane && (
        <Box
          sx={{
            flexShrink: 0,
            position: 'sticky',
            top: 0,
            alignSelf: 'flex-start',
            height: 'fit-content',
            maxHeight: '100vh',
            overflowY: 'auto',
            borderLeft: `1px solid ${themeVars.borderSubtle}`,
          }}
        >
          {rightPane}
        </Box>
      )}
    </Box>
  );
};
