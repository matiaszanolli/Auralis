/**
 * The album detail header's cover is decorative (#6467): the title is the adjacent h1, and the
 * alt used to read "Album 42 artwork", a database id that means nothing to the listener.
 */

import { afterEach, beforeEach, describe, it, expect, vi } from 'vitest';
import { render, waitFor } from '@/test/test-utils';
import { AlbumHeaderActions } from '../AlbumHeaderActions';

const album = {
  id: 42,
  title: 'Oktubre',
  artist_name: 'Patricio Rey',
  year: 1986,
  track_count: 8,
  total_duration: 2400,
  tracks: [],
} as unknown as Parameters<typeof AlbumHeaderActions>[0]['album'];

// ProgressiveImage mounts the <img> only once a preloading `new Image()` fires onload.
class LoadingImage {
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  set src(_url: string) {
    queueMicrotask(() => this.onload?.());
  }
}

describe('AlbumHeaderActions artwork alt (#6467)', () => {
  beforeEach(() => vi.stubGlobal('Image', LoadingImage));
  afterEach(() => vi.unstubAllGlobals());

  it('renders the cover with an empty alt and no id-derived text anywhere', async () => {
    const { container } = render(
      <AlbumHeaderActions album={album} isFavorite={false} savingFavorite={false} onPlay={() => {}} onToggleFavorite={() => {}} />,
    );

    await waitFor(() => expect(container.querySelector('img')).not.toBeNull());
    expect(container.querySelector('img')).toHaveAttribute('alt', '');
    const labels = Array.from(container.querySelectorAll('[alt],[aria-label]')).map(
      (el) => `${el.getAttribute('alt') ?? ''} ${el.getAttribute('aria-label') ?? ''}`,
    );
    expect(labels.filter((text) => /\b42\b/.test(text))).toEqual([]);
  });
});
