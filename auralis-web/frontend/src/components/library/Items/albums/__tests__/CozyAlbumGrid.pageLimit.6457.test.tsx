/**
 * The album grid and the artist list page by LIBRARY_PAGE_LIMIT, not a hand-typed 50 (#6457).
 * The constant is overridden here so a literal that merely equals it fails.
 */
import { render, screen } from '@/test/test-utils';
import { CozyAlbumGrid } from '@/components/library/Items/albums/CozyAlbumGrid';
import { CozyArtistList } from '@/components/library/Items/artists/CozyArtistList';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/config/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/config/api')>()),
  LIBRARY_PAGE_LIMIT: 37,
}));
vi.mock('@/hooks/fingerprint/useAlbumFingerprint', () => ({
  useAlbumFingerprints: () => ({ fingerprints: new Map() }),
}));

describe('library list page size (#6457)', () => {
  let limits: Record<string, string | null>;

  beforeEach(() => {
    limits = {};
    vi.stubGlobal('IntersectionObserver', class {
      observe() {}
      unobserve() {}
      disconnect() {}
    });
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = new URL(String(input), 'http://localhost');
      limits[url.pathname] = url.searchParams.get('limit');
      const key = url.pathname === '/api/artists' ? 'artists' : 'albums';
      return Response.json({ [key]: [], has_more: false, limit: 37, offset: 0, total: 0 });
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('the album grid requests LIBRARY_PAGE_LIMIT albums per page', async () => {
    render(<CozyAlbumGrid />);

    await vi.waitFor(() => expect(limits['/api/albums']).toBe('37'));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('the artist list requests LIBRARY_PAGE_LIMIT artists per page', async () => {
    render(<CozyArtistList />);

    await vi.waitFor(() => expect(limits['/api/artists']).toBe('37'));
  });
});
