import { useState, useEffect, useCallback, useRef } from 'react';
import { get } from '@/utils/apiRequest';
import { optionalListGuard } from '@/api/responseGuards';
import { ENDPOINTS } from '@/config/api';
import { SEARCH_DEBOUNCE_MS } from '@/config/timing';
import { failureMessage } from '@/utils/errorGuards';

interface SearchResult {
  type: 'track' | 'album' | 'artist';
  id: number;
  title: string;
  subtitle?: string;
  albumId?: number;
}

interface UseSearchLogicReturn {
  query: string;
  setQuery: (query: string) => void;
  results: SearchResult[];
  loading: boolean;
  error: string | null;
  showResults: boolean;
  handleResultClick: (result: SearchResult) => void;
  handleClear: () => void;
  groupedResults: {
    tracks: SearchResult[];
    albums: SearchResult[];
    artists: SearchResult[];
  };
}

/**
 * useSearchLogic - Encapsulates global search logic
 *
 * Manages:
 * - Debounced search (300ms) across tracks, albums, artists
 * - Query state and results
 * - Result grouping by type
 * - Loading and visibility states
 *
 * Features:
 * - Server-side search via ?search= query param (5 results per type)
 * - Parallel API calls via Promise.all
 * - AbortController to cancel stale in-flight requests
 * - Debounced query to prevent excessive API calls
 * - Result grouping for UI organization
 */
export const useSearchLogic = (
  onResultClick?: (result: SearchResult) => void
): UseSearchLogicReturn => {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showResults, setShowResults] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  // Debounced search. Aborts any in-flight request when the query shortens
  // below the threshold, and on cleanup so a late response can't resurrect
  // the dropdown over a cleared box (#6412).
  useEffect(() => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;

    if (query.length < 2) {
      setResults([]);
      setShowResults(false);
      setError(null);
      return;
    }

    const timeoutId = setTimeout(() => {
      performSearch(query);
    }, SEARCH_DEBOUNCE_MS);

    return () => {
      clearTimeout(timeoutId);
      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
    };
  }, [query]);

  const performSearch = async (searchQuery: string) => {
    // Cancel any in-flight request before starting a new one
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    setLoading(true);
    setError(null);

    try {
      // #3633: typed responses so backend field renames produce TS errors
      // instead of silent `undefined` in search results.
      interface SearchTrackResponse {
        id: number;
        title: string;
        // Track.to_dict() emits artists[] (the singular `artist` key exists
        // only in the Mock fallback path) — read it like trackTransformer
        // does (#2263); the old inline `artist: string` rendered
        // "undefined • Album" for every real track (#5516).
        artists?: string[];
        artist?: string;
        album?: string | null;
        album_id?: number;
      }
      interface SearchAlbumResponse {
        id: number;
        title: string;
        artist: string;
      }
      interface SearchArtistResponse {
        id: number;
        name: string;
        album_count?: number;
        track_count?: number;
      }

      const encoded = encodeURIComponent(searchQuery);
      const [tracksData, albumsData, artistsData] = await Promise.all([
        get<{ tracks?: SearchTrackResponse[] }>(
          `${ENDPOINTS.LIBRARY_TRACKS}?search=${encoded}&limit=5`,
          { signal: controller.signal, validate: optionalListGuard<{ tracks?: SearchTrackResponse[] }>('tracks') }
        ),
        get<{ albums?: SearchAlbumResponse[] }>(
          `${ENDPOINTS.LIBRARY_ALBUMS}?search=${encoded}&limit=5`,
          { signal: controller.signal, validate: optionalListGuard<{ albums?: SearchAlbumResponse[] }>('albums') }
        ),
        get<{ artists?: SearchArtistResponse[] }>(
          `${ENDPOINTS.LIBRARY_ARTISTS}?search=${encoded}&limit=5`,
          { signal: controller.signal, validate: optionalListGuard<{ artists?: SearchArtistResponse[] }>('artists') }
        ),
      ]);

      if (controller.signal.aborted) return;

      const tracks: SearchResult[] = (tracksData.tracks ?? []).map((track) => {
        const artist = track.artists?.[0] ?? track.artist;
        return {
          type: 'track' as const,
          id: track.id,
          title: track.title,
          subtitle: [artist, track.album].filter(Boolean).join(' • '),
          albumId: track.album_id,
        };
      });

      const albums: SearchResult[] = (albumsData.albums ?? []).map((album) => ({
        type: 'album' as const,
        id: album.id,
        title: album.title,
        subtitle: album.artist,
        albumId: album.id,
      }));

      const artists: SearchResult[] = (artistsData.artists ?? []).map((artist) => ({
        type: 'artist' as const,
        id: artist.id,
        title: artist.name,
        subtitle: `${artist.album_count || 0} albums • ${artist.track_count || 0} tracks`,
      }));

      setResults([...tracks, ...albums, ...artists]);
      setShowResults(true);
    } catch (error) {
      if (controller.signal.aborted) return;
      setError(failureMessage('Search failed', error));
    } finally {
      // A superseded request must not clear loading while the newer one runs.
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  };

  const handleResultClick = useCallback((result: SearchResult) => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    if (onResultClick) {
      onResultClick(result);
    }
    setQuery('');
    setResults([]);
    setShowResults(false);
    setError(null);
    setLoading(false);
  }, [onResultClick]);

  const handleClear = useCallback(() => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setQuery('');
    setResults([]);
    setShowResults(false);
    setError(null);
    setLoading(false);
  }, []);

  // Group results by type
  const groupedResults = {
    tracks: results.filter(r => r.type === 'track'),
    albums: results.filter(r => r.type === 'album'),
    artists: results.filter(r => r.type === 'artist'),
  };

  return {
    query,
    setQuery,
    results,
    loading,
    error,
    showResults,
    handleResultClick,
    handleClear,
    groupedResults,
  };
};

export default useSearchLogic;
