/**
 * Accent colour used as text must be the theme-aware `themeVars.accentText` (#6408).
 *
 * The brand fill `#7366F0` is 4.08:1 on the light canvas and 3.4-4.2:1 on the dark
 * raised surfaces, under the 4.5:1 normal-text floor. `accentText` is the text role:
 * `#5B4FD6` in light mode, the lighter `accent.primaryLight` tint in dark mode. A
 * static `color: tokens.colors.accent.primary` bypasses it, and inside a CSS rule it
 * also out-specifies a component's own `sx` colour.
 *
 * The scan flags every `color: ...tokens.colors.accent.primary`; the allowlist holds
 * the files where it paints an icon, spinner or checkbox, which are non-text.
 */

import { describe, expect, it } from 'vitest';
import { tokens } from '@/design-system';
import { contrastRatio } from '@/test/contrast';

const sources = import.meta.glob('/src/**/*.{ts,tsx}', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

// Not /g: a global regex's .test() is stateful across files.
const ACCENT_COLOR = /\bcolor:[^\n]*tokens\.colors\.accent\.primary\b/;

/** Files whose remaining `color: accent.primary` paints a non-text glyph or control. */
const NON_TEXT_USES = [
  'components/library/Items/tracks/SelectableTrackRow.styles.ts', // checked checkbox
  'components/library/Items/tracks/TrackPlayIndicator.tsx', // pause icon
  'components/library/SearchBar.tsx', // loading spinner
  'components/library/Search/SearchInput.tsx', // loading spinner
  'components/library/Views/ArtistTrackRow.tsx', // pause icon
  'components/settings/FingerprintCoverageCard.tsx', // progress spinner
  'components/settings/ScanStatusCard.tsx', // progress spinner
  'components/shared/DropZone/DropZoneIcon.tsx', // icon
  'components/shared/EnhancementToggle/EnhancementToggleStyles.ts', // icon button
  'components/shared/SimilarTracksModal/SimilarTrackRow.tsx', // play icon
  'components/shared/SimilarTracksModal/SimilarTracksModal.tsx', // spinner
  'components/shared/SimilarTracksModal/SimilarTracksModalHeader.tsx', // icon
  'components/shared/feedback/ProcessingStatsChips.tsx', // chip icon
  'components/shared/ui/ThemeToggleIcon.tsx', // icon
  'theme/themeComponents.ts', // slider rail
];

const isProduction = (path: string): boolean =>
  !path.includes('__tests__') &&
  !path.includes('/design-system/') &&
  !/\.(test|spec)\.tsx?$/.test(path);

const relative = (path: string): string => path.replace(/^\/src\//, '');

describe('accent colour as text (#6408)', () => {
  it('the pattern catches the shapes it exists for', () => {
    expect(ACCENT_COLOR.test('color: tokens.colors.accent.primary,')).toBe(true);
    expect(ACCENT_COLOR.test('sx={{ color: isOn ? tokens.colors.accent.primary : x }}')).toBe(true);
    expect(ACCENT_COLOR.test('backgroundColor: tokens.colors.accent.primary')).toBe(false);
    expect(ACCENT_COLOR.test('color: themeVars.accentText')).toBe(false);
  });

  it('no production file sets text to the static brand colour outside the non-text allowlist', () => {
    const offenders = Object.entries(sources)
      .filter(([path, text]) => isProduction(path) && ACCENT_COLOR.test(text))
      .map(([path]) => relative(path))
      .filter((path) => !NON_TEXT_USES.some((allowed) => path.endsWith(allowed)));

    expect(offenders).toEqual([]);
  });

  it('every allowlisted file still has a use to excuse (no stale entries)', () => {
    const stale = NON_TEXT_USES.filter(
      (allowed) =>
        !Object.entries(sources).some(
          ([path, text]) => relative(path).endsWith(allowed) && ACCENT_COLOR.test(text)
        )
    );

    expect(stale).toEqual([]);
  });

  it.each([
    ['bg.level1', tokens.colors.bg.level1],
    ['bg.level2', tokens.colors.bg.level2],
    ['bg.level3', tokens.colors.bg.level3],
  ])('dark-mode accent text is >= 4.5:1 on %s, where the brand fill is not', (_name, surface) => {
    expect(contrastRatio(tokens.colors.accent.primaryLight, surface)).toBeGreaterThanOrEqual(4.5);
  });

  it('the brand fill fails the text floor on a raised dark surface (why a separate role exists)', () => {
    expect(contrastRatio(tokens.colors.accent.primary, tokens.colors.bg.level3)).toBeLessThan(4.5);
  });
});
