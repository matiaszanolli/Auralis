/**
 * Artwork Service (Phase 5a)
 * ~~~~~~~~~~~~~~~~
 *
 * Builds album-artwork URLs, including the downscaled-thumbnail variants the
 * backend serves from cache buckets (#4447).
 */

import { API_BASE_URL } from '@/config/api';

// Only the two URL builders live here — they have real callers. There are
// no extract/download/delete wrappers (#5214): the artwork-management UI
// they were built for was never wired up, so add them only together with
// that UI (the backend endpoints are untouched).

export interface ArtworkUrlOptions {
  /**
   * Max dimension (px) hint for a downscaled thumbnail. The backend snaps this
   * up to a cache bucket and serves a size-appropriate image, so small
   * thumbnails don't force the browser to decode/hold full-resolution bitmaps
   * (#4447). Omit for full resolution (e.g. a detail hero).
   */
  size?: number;
  /** Cache-busting revision (from artwork_updated WS messages, #2867). */
  revision?: number;
}

/**
 * Get the artwork URL for an album, optionally requesting a downscaled variant.
 */
export function getArtworkUrl(albumId: number, options: ArtworkUrlOptions = {}): string {
  const params = new URLSearchParams();
  if (options.size && options.size > 0) params.set('size', String(Math.round(options.size)));
  if (options.revision && options.revision > 0) params.set('v', String(options.revision));
  const query = params.toString();
  return `${API_BASE_URL}/api/albums/${albumId}/artwork${query ? `?${query}` : ''}`;
}

/**
 * The artwork URL for a track-scoped view (track card, track row, player bar): the track's own URL,
 * sized and cache-busted, or - once `artwork_updated` has bumped the album's revision - one built
 * from the album id. A track whose album had no art at load has no URL to bump (#5894, #6586).
 */
export function trackArtworkUrl(
  url: string | null | undefined,
  albumId: number | null | undefined,
  size: number,
  revision: number
): string | undefined {
  if (url) return withArtworkSize(url, size, revision);
  return revision > 0 && albumId ? getArtworkUrl(albumId, { size, revision }) : undefined;
}

/**
 * Append a thumbnail `size` hint and/or cache-busting `v` revision to an
 * already-built artwork URL (e.g. a backend-provided `track.artworkUrl`).
 * No-op for empty/undefined URLs and when both additions are absent (#4447).
 *
 * The revision (from `useArtworkRevision`) lets track-scoped views cache-bust
 * on `artwork_updated` broadcasts the same way album-scoped views do (#5473).
 */
export function withArtworkSize(
  url: string | undefined,
  size: number,
  revision = 0
): string | undefined {
  // Only append to OUR artwork endpoints, which understand `size`. Leave data
  // URIs, already-sized URLs, and any absolute URL untouched.
  //
  // The guard used to be a bare `url.includes('/artwork')` (#4526). That held
  // only by luck: artist artwork is an external CDN URL rendered directly (the
  // one artwork field that is deliberately NOT rewritten to an /api path), and
  // any such URL containing the substring `/artwork` — a Discogs or Wikimedia
  // path segment is enough — would have had `?size=N` appended and been sent to
  // a third-party host that does not understand it. Requiring the `/api/`
  // prefix makes same-origin the actual condition rather than a coincidence.
  //
  // A backend-provided URL is relative, so it is resolved against API_BASE_URL
  // like getArtworkUrl's, or an absolute VITE_API_URL sends REST to the override
  // host while <img src> loads from the page origin (#6459).
  if (!url) return url;
  if (!url.startsWith('/api/')) return url;
  if (!url.includes('/artwork')) return url;
  const params = new URLSearchParams();
  if (size > 0 && !/[?&]size=/.test(url)) params.set('size', String(Math.round(size)));
  if (revision > 0 && !/[?&]v=/.test(url)) params.set('v', String(revision));
  const query = params.toString();
  const resolved = `${API_BASE_URL}${url}`;
  if (!query) return resolved;
  const separator = url.includes('?') ? '&' : '?';
  return `${resolved}${separator}${query}`;
}
