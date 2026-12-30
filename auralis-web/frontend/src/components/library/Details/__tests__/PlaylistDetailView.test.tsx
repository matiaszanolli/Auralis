/**
 * PlaylistDetailView Component Tests (#6007)
 *
 * The view exists so that clicking a playlist in the sidebar shows only
 * that playlist's tracks under the playlist's own name — previously the
 * `playlist-N` view id fell through to the Songs config and paginated the
 * entire library.
 *
 * Covered:
 * - Fetches GET /api/playlists/{id} (not the library tracks endpoint)
 * - Renders the playlist name and its tracks
 * - Empty playlist state
 * - 404 -> "Playlist not found" with recovery framing (#4643 parity)
 */

import { vi } from 'vitest';
import { Profiler } from 'react';
import { fireEvent } from '@testing-library/react';

const similar = vi.fn();
vi.mock('@/components/shared/SimilarTracksModal', () => ({
  SimilarTracksModal: (props: unknown) => { similar(props); return null; },
}));
import { render, screen, waitFor } from '@/test/test-utils';
import { createTestStore } from '@/test/test-utils';
import PlaylistDetailView from '../PlaylistDetailView';

const { windowState } = vi.hoisted(() => ({ windowState: { first: 0, last: 19 } }));

vi.mock('@tanstack/react-virtual', () => ({
  useVirtualizer: () => ({
    getVirtualItems: () =>
      Array.from({ length: windowState.last - windowState.first + 1 }, (_, i) => ({ index: windowState.first + i })),
  }),
}));

const mockPlayTrack = vi.fn();
const mockPlayCollection = vi.fn();
vi.mock('@/hooks/player', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/hooks/player')>()),
  usePlayTrack: () => ({ playTrack: mockPlayTrack, playCollection: mockPlayCollection }),
}));

const mockFetch = vi.fn();
beforeAll(() => {
  global.fetch = mockFetch as any;
});
beforeEach(() => {
  vi.clearAllMocks();
});

const jsonResponse = (body: unknown, status = 200) =>
  Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  } as Response);

const mockPlaylist = {
  id: 7,
  name: 'Road Trip',
  description: null,
  is_smart: false,
  smart_criteria: null,
  auto_master_enabled: false,
  normalize_levels: false,
  track_count: 2,
  total_duration: 400,
  created_at: '2026-10-01T00:00:00Z',
  updated_at: '2026-10-01T00:00:00Z',
  tracks: [
    { id: 1, title: 'Drive', artist: 'Cars', duration: 200 },
    { id: 2, title: 'Highway Star', artist: 'Deep Purple', duration: 200 },
  ],
};

describe('PlaylistDetailView', () => {
  it('plays the complete playlist from the header', async () => {
    mockFetch.mockImplementation(() => jsonResponse(mockPlaylist));
    render(<PlaylistDetailView playlistId={7} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Play' }));
    expect(mockPlayCollection).toHaveBeenCalledWith([
      expect.objectContaining({ id: 1 }), expect.objectContaining({ id: 2 }),
    ]);
  });

  it.each([1, 91])('plays similar result %i even when outside the playlist', async id => {
    mockFetch.mockImplementation(() => jsonResponse(mockPlaylist));
    render(<PlaylistDetailView playlistId={7} />);
    await screen.findByText('Drive');
    similar.mock.lastCall![0].onTrackPlay(id);
    expect(mockPlayTrack).toHaveBeenCalledTimes(1);
    expect(mockPlayTrack).toHaveBeenCalledWith(expect.objectContaining({ id }));
  });

  it.each([200, 404])('preserves focus moved during loading (HTTP %i)', async status => {
    let resolve!: (response: Response | PromiseLike<Response>) => void;
    mockFetch.mockReturnValueOnce(new Promise<Response>(done => { resolve = done; }));
    render(<><button>Transport</button><PlaylistDetailView playlistId={7} /></>);
    expect(screen.getByRole('heading', { name: /Loading playlist/ })).toHaveFocus();
    const control = screen.getByRole('button', { name: 'Transport' });
    control.focus();
    resolve(jsonResponse(mockPlaylist, status));
    await screen.findByRole('heading', { level: 1, name: status === 200 ? 'Road Trip' : 'Playlist not found' });
    expect(control).toHaveFocus();
  });

  it('fetches the playlist endpoint, not the library tracks endpoint', async () => {
    mockFetch.mockImplementation(() =>
      jsonResponse(mockPlaylist));

    render(<PlaylistDetailView playlistId={7} />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Road Trip' })).toBeInTheDocument();
    });

    const urls = mockFetch.mock.calls.map((call: any[]) => String(call[0]));
    expect(urls.some((u) => u.includes('/api/playlists/7'))).toBe(true);
    expect(urls.some((u) => u.includes('/api/library/tracks'))).toBe(false);
  });

  it('renders the playlist tracks under the playlist name', async () => {
    mockFetch.mockImplementation(() => jsonResponse(mockPlaylist));

    render(<PlaylistDetailView playlistId={7} />);

    expect(await screen.findByText('Drive')).toBeInTheDocument();
    expect(screen.getByText('Highway Star')).toBeInTheDocument();
    expect(screen.getByText(/2 tracks/)).toBeInTheDocument();
  });

  it('shows an empty state for a playlist with no tracks', async () => {
    mockFetch.mockImplementation(() =>
      jsonResponse({ ...mockPlaylist, tracks: [], track_count: 0 }));

    render(<PlaylistDetailView playlistId={7} />);

    expect(await screen.findByText('This playlist is empty')).toBeInTheDocument();
  });

  it('renders "Playlist not found" for a 404 (stale sidebar link)', async () => {
    mockFetch.mockImplementation(() =>
      jsonResponse({ detail: 'Playlist not found' }, 404));

    render(<PlaylistDetailView playlistId={404} onBack={() => {}} />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 1, name: 'Playlist not found' })).toBeInTheDocument();
    });
    expect(screen.getByText('Back to Songs')).toBeInTheDocument();
  });

  it('navigates back via onBack', async () => {
    mockFetch.mockImplementation(() => jsonResponse(mockPlaylist));
    const onBack = vi.fn();

    render(<PlaylistDetailView playlistId={7} onBack={onBack} />);

    const backButton = await screen.findByRole('button', { name: 'Go back to songs' });
    backButton.click();
    expect(onBack).toHaveBeenCalledTimes(1);
  });
});

// ---------------------------------------------------------------------------
// Headings and focus (#6407)
// ---------------------------------------------------------------------------

describe('PlaylistDetailView headings and focus (#6407)', () => {
  it('renders an h1 in the loading state', () => {
    mockFetch.mockImplementation(() => jsonResponse(mockPlaylist));

    render(<PlaylistDetailView playlistId={7} />);

    // `loading` starts true, so the loading branch commits before the mocked
    // fetch resolves in a microtask.
    expect(screen.getByRole('heading', { level: 1, name: /Loading/ })).toBeInTheDocument();
  });

  it('renders an h1 in the not-found state', async () => {
    mockFetch.mockImplementation(() =>
      jsonResponse({ detail: 'Playlist not found' }, 404));

    render(<PlaylistDetailView playlistId={404} onBack={() => {}} />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 1, name: 'Playlist not found' }))
        .toBeInTheDocument();
    });
  });

  it('moves focus to the playlist heading when it opens', async () => {
    mockFetch.mockImplementation(() => jsonResponse(mockPlaylist));

    render(<PlaylistDetailView playlistId={7} />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 1, name: 'Road Trip' })).toHaveFocus();
    });
  });
});

// ---------------------------------------------------------------------------
// Virtualization (#6405)
// ---------------------------------------------------------------------------

describe('PlaylistDetailView virtualization (#6405)', () => {
  let scroller: HTMLDivElement;

  beforeEach(() => {
    scroller = document.createElement('div');
    scroller.id = 'app-main-content-scroll';
    document.body.appendChild(scroller);
  });
  afterEach(() => scroller.remove());

  it('mounts only a window of rows for a large playlist', async () => {
    const tracks = Array.from({ length: 5000 }, (_, i) => ({
      id: i + 1,
      title: `Track ${i + 1}`,
      artist: 'Artist',
      duration: 200,
    }));

    mockFetch.mockImplementation(() =>
      jsonResponse({ ...mockPlaylist, id: 7, tracks, track_count: 5000 })
    );

    const counts: number[] = [];
    render(<Profiler id="playlist" onRender={() => {
      counts.push(document.querySelectorAll('tbody tr[aria-label]').length);
    }}><PlaylistDetailView playlistId={7} /></Profiler>);

    // Wait for tracks to load
    await waitFor(() => {
      expect(screen.getByText('Track 1')).toBeInTheDocument();
    });

    // Far fewer than 5000 rows should be mounted (windowed to 20 rows)
    const rowCount = screen.getAllByRole('row').filter(
      (row) => row.getAttribute('aria-label')?.startsWith('Play ')
    ).length;
    expect(rowCount).toBe(20);
    expect(Math.max(...counts)).toBeLessThanOrEqual(24);
    expect(counts).toContain(20);
  });

  it('still highlights the current track in the windowed rows', async () => {
    const tracks = Array.from({ length: 5000 }, (_, i) => ({
      id: i + 1,
      title: `Track ${i + 1}`,
      artist: 'Artist',
      duration: 200,
    }));

    mockFetch.mockImplementation(() =>
      jsonResponse({ ...mockPlaylist, id: 7, tracks, track_count: 5000 })
    );

    const store = createTestStore({
      player: { currentTrack: { id: 3, title: 'Track 3', artist: 'Artist', album: 'Album', duration: 200, albumId: 1, artworkUrl: '' } },
    });
    render(<PlaylistDetailView playlistId={7} />, { store });

    // Wait for tracks to load
    await waitFor(() => {
      expect(screen.getByText('Track 1')).toBeInTheDocument();
    });

    // Track 3 (id=3, index=2) is within the windowed rows (0-19)
    expect(screen.getByRole('row', { name: 'Play Track 3 (now playing)' })).toBeInTheDocument();
  });
});
