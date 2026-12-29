/**
 * useLibrarySearch - Client-side filter for library views
 *
 * Runs an instant client-side filter over loaded tracks while the top-bar
 * search query debounces before hitting the backend. Once the debounce
 * settles, the server result is the authoritative answer.
 *
 * Extracted from CozyLibraryView.tsx (#6413) to keep the orchestrator under
 * the 300-line guideline.
 *
 * @param searchQuery - Raw top-bar search query
 * @param debouncedSearch - Debounced query (server-side search uses this)
 * @param tracks - Currently loaded library tracks
 * @returns Tracks filtered by the raw query for instant feedback
 */
import { useMemo } from 'react';
import type { LibraryTrack } from '@/types/domain';

export function useLibrarySearch(
  searchQuery: string,
  debouncedSearch: string,
  tracks: LibraryTrack[]
): LibraryTrack[] {
  // Instant feedback only while the query debounces: once it settles, the
  // server's page is the answer (it matches every artist and casefolds; this
  // overlay sees artists[0] only, #6567).
  return useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query || searchQuery === debouncedSearch) return tracks;
    return tracks.filter((track) =>
      track.title.toLowerCase().includes(query) ||
      track.artist.toLowerCase().includes(query) ||
      (track.album ?? '').toLowerCase().includes(query)
    );
  }, [searchQuery, debouncedSearch, tracks]);
}
