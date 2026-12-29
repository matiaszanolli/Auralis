/**
 * ViewContainer heading focus (#6407)
 *
 * Returning from any detail view mounts ViewContainer (track list, albums
 * grid, artists index), so focusing its h1 on mount keeps keyboard /
 * screen-reader focus on the grid heading instead of <body>. This covers all
 * three back handlers (handleBackFromAlbum, handleBackFromArtist,
 * onBackToSongs) uniformly.
 */

import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { ViewContainer } from '../ViewContainer';

describe('ViewContainer focus (#6407)', () => {
  it('focuses the level-one heading on mount', () => {
    render(
      <ViewContainer
        icon="🎵"
        title="Songs"
        subtitle="All tracks in your library"
      >
        content
      </ViewContainer>,
    );

    const heading = screen.getByRole('heading', { level: 1, name: 'Songs' });
    expect(heading).toHaveFocus();
    expect(heading).toHaveAttribute('tabindex', '-1');
  });

  it('still exposes exactly one level-one heading (#5013 parity)', () => {
    render(
      <ViewContainer icon="🎵" title="Songs" subtitle="All tracks">
        content
      </ViewContainer>,
    );

    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
  });
});
