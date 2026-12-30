/**
 * Runtime Response Shape Guards
 *
 * `Response.json()` is `Promise<any>`, so every typed API response in this app
 * is a compile-time-only contract — backend field drift surfaces as a downstream
 * `undefined`/NaN far from its cause rather than as an error at the boundary
 * (#3593, #3976, #4440, #4441 were all found that way, always after visible
 * breakage). These guards close that gap for the highest-traffic endpoints (#4607).
 *
 * Deliberately NOT a schema library. This is a localhost-only desktop app that
 * ships with the one backend it talks to, so full runtime validation would be
 * disproportionate. Each guard checks only the fields consumers actually depend
 * on — enough to catch a renamed, dropped, or retyped field, cheap enough to run
 * on every response.
 *
 * New guards belong here. Compose them from the factories at the end of this
 * file rather than re-spelling the object and field checks at a call site.
 *
 * Every guard is a type predicate tied to its wire type (#5637): passing a
 * guard to a call typed with a different response shape is a compile error,
 * and a passing guard narrows the parsed body so `apiRequest` can return it
 * without an unchecked `as T`. The predicates assert the full wire type while
 * runtime-checking only the subset documented per guard — the same
 * verified-subset convention as before, now visible in the signature. The
 * imported wire types are type-only, so none of these imports exist at
 * runtime and no import cycle is created.
 *
 * Pass one via the `validate` option on any `apiRequest`-backed call:
 * @example
 * get('/api/player/queue', { validate: isQueueResponseShape });
 */

import type {
  AlbumsApiResponse,
  AlbumTracksResponse,
  ArtistDetailApiResponse,
  ArtistsApiResponse,
  TracksApiResponse,
} from '@/api/transformers';
import type { TrackApiResponse } from '@/api/transformers/types';
import type { EnhancementState } from '@/hooks/enhancement/enhancementState';
import type { ArtistTracksResponse } from '@/services/libraryService';
import type { CreatePlaylistResponse, PlaylistWire, PlaylistsResponse } from '@/services/playlistService';
import type { QueueResponse } from '@/services/queueService';
import type { UserSettings } from '@/services/settingsService';
import type { CacheStats } from '@/types/api';
import { isRepeatMode, type LibraryStats } from '@/types/domain';

/** Narrow an unknown value to an indexable object. */
function asObject(v: unknown): Record<string, unknown> | null {
  return v && typeof v === 'object' && !Array.isArray(v)
    ? (v as Record<string, unknown>)
    : null;
}

/**
 * True when `v` is an array whose entries all look like library items —
 * an object carrying a numeric `id`.
 */
function isItemArray(v: unknown): boolean {
  return (
    Array.isArray(v) &&
    v.every((item) => {
      const o = asObject(item);
      return o !== null && typeof o.id === 'number';
    })
  );
}

/**
 * Shape of a paginated library list response under a given collection key.
 *
 * The backend returns `{ tracks: [...], total, offset }` (or `albums`/`artists`)
 * and never a generic `items` key (routers/pagination.py deliberately does not
 * emit one), so the guard reads its one real collection key — a payload
 * carrying anything else fails loudly rather than passing as a naming variant.
 */
function makeListGuard(collectionKey: string) {
  return function isListShape(v: unknown): boolean {
    const o = asObject(v);
    if (!o) return false;

    const collection = o[collectionKey];
    if (!isItemArray(collection)) return false;

    // `total` is optional across these endpoints, but must be numeric when present.
    if (o.total !== undefined && typeof o.total !== 'number') return false;
    if (o.offset !== undefined && typeof o.offset !== 'number') return false;

    return true;
  };
}

const tracksListOk = makeListGuard('tracks');
const albumsListOk = makeListGuard('albums');
const artistsListOk = makeListGuard('artists');

/** `GET /api/library/tracks` — see #4611 for the transformer this feeds. */
export function isTracksListShape(v: unknown): v is TracksApiResponse {
  return tracksListOk(v);
}

/** `GET /api/albums` — see `useLibraryQuery.ts`'s `QUERY_TYPE_ENDPOINT` (NOT `/api/library/albums`, renamed per #2379). */
export function isAlbumsListShape(v: unknown): v is AlbumsApiResponse {
  return albumsListOk(v);
}

/** `GET /api/artists` — see `useLibraryQuery.ts`'s `QUERY_TYPE_ENDPOINT` (NOT `/api/library/artists`, renamed per #2379). */
export function isArtistsListShape(v: unknown): v is ArtistsApiResponse {
  return artistsListOk(v);
}

/**
 * `GET /api/player/queue`.
 *
 * This endpoint returns a bare object, never an array — the assumption that it
 * returned an array is exactly what made `getQueue()` discard every real
 * response for a hardcoded empty queue (#4441). Guarding it means that class of
 * mismatch fails loudly at the boundary instead of rendering an empty queue.
 */
export function isQueueResponseShape(v: unknown): v is QueueResponse {
  const o = asObject(v);
  if (!o || !isItemArray(o.tracks) || !Number.isInteger(o.current_index)) return false;
  if (o.track_count !== null && !Number.isInteger(o.track_count)) return false;
  if (o.current_track != null && !isItemArray([o.current_track])) return false;
  for (const flag of [o.shuffle_enabled, o.has_next, o.has_previous]) {
    if (flag != null && typeof flag !== 'boolean') return false;
  }
  if (o.repeat_mode != null && !isRepeatMode(o.repeat_mode)) return false;
  return o.revision == null || typeof o.revision === 'string';
}

export function isEditableQueue(v: unknown): v is QueueResponse & { revision: string } {
  return isQueueResponseShape(v) && typeof v.revision === 'string'
    && v.revision.trim().length > 0 && v.revision.length <= 64;
}

/** `GET /api/artists/{id}/tracks` — consumers read `tracks` and `name`. */
export function isArtistTracksResponseShape(v: unknown): v is ArtistTracksResponse {
  const o = asObject(v);
  if (!o) return false;
  if (typeof o.id !== 'number') return false;
  if (typeof o.name !== 'string') return false;
  return isItemArray(o.tracks);
}

/** A single playlist — consumers read `id`, `name` and `track_count`. */
export function isPlaylistShape(v: unknown): v is PlaylistWire {
  const o = asObject(v);
  if (!o) return false;
  if (typeof o.id !== 'number') return false;
  if (typeof o.name !== 'string') return false;
  if (o.track_count !== undefined && typeof o.track_count !== 'number') return false;
  return true;
}

/**
 * `GET /api/playlists`.
 *
 * `GET /api/playlists` answers only the `{ playlists: [...] }` paginated
 * envelope (routers/playlists_crud.py); a bare array or a generic `items`
 * key fails the guard rather than passing as an older serializer.
 */
export function isPlaylistsListShape(v: unknown): v is PlaylistsResponse {
  const o = asObject(v);
  if (!o) return false;
  return Array.isArray(o.playlists) && o.playlists.every(isPlaylistShape);
}

/**
 * `GET /api/settings`.
 *
 * Checks only the handful of fields consumers branch on; the settings payload
 * is broad and mostly optional, so a strict check would be brittle. The
 * endpoint returns a single object (`response_model=SettingsResponse`), so an
 * array payload fails the guard rather than passing the old array tolerance —
 * the same fail-loudly-at-the-boundary rule as #4441.
 */
export function isUserSettingsShape(v: unknown): v is UserSettings {
  const o = asObject(v);
  if (!o) return false;
  if (o.scan_folders !== undefined && !Array.isArray(o.scan_folders)) return false;
  if (o.auto_scan !== undefined && typeof o.auto_scan !== 'boolean') return false;
  if (o.volume !== undefined && typeof o.volume !== 'number') return false;
  return true;
}

/**
 * `GET /api/albums/{id}/tracks` — the album detail view reads `tracks` (optional, an
 * array when present) and `total_tracks` (numeric when present), then maps each track
 * through the canonical transformer (#6063).
 */
export function isAlbumTracksShape(v: unknown): v is AlbumTracksResponse {
  const o = asObject(v);
  if (!o) return false;
  if (o.tracks !== undefined && !isItemArray(o.tracks)) return false;
  if (o.total_tracks !== undefined && typeof o.total_tracks !== 'number') return false;
  return true;
}

/** `GET /api/artists/{id}` — the artist page reads `id`, `name` and the `albums` list (#6063). */
export function isArtistDetailShape(v: unknown): v is ArtistDetailApiResponse {
  const o = asObject(v);
  if (!o) return false;
  if (typeof o.id !== 'number' || typeof o.name !== 'string') return false;
  return Array.isArray(o.albums);
}

/** `POST /api/playlists` — the created playlist inside a `{ message, playlist }` envelope (#6063). */
export function isCreatePlaylistResponseShape(v: unknown): v is CreatePlaylistResponse {
  const o = asObject(v);
  return o !== null && isPlaylistShape(o.playlist);
}

/**
 * A guard for an envelope whose one collection key is optional but an array of id-carrying
 * items when present, e.g. the search lookups that read `data.tracks ?? []` (#6063).
 */
export function optionalListGuard<T extends object>(collectionKey: string) {
  return (v: unknown): v is T => {
    const o = asObject(v);
    return o !== null && (o[collectionKey] === undefined || isItemArray(o[collectionKey]));
  };
}

/** `GET /api/library/stats` — the track counter every consumer reads; the rest are display extras (#6063). */
export function isLibraryStatsShape(v: unknown): v is LibraryStats {
  const o = asObject(v);
  if (!o) return false;
  return typeof o.total_tracks === 'number';
}

/** `GET /api/library/tracks/{id}` — `transformTrack` reads `id` and `title` unconditionally (#6454). */
export function isTrackResponseShape(v: unknown): v is TrackApiResponse {
  const o = asObject(v);
  return o !== null && typeof o.id === 'number' && typeof o.title === 'string';
}

/** `GET /api/player/enhancement/status` — written straight into the enhancement state (#6454). */
export function isEnhancementStatusShape(v: unknown): v is Omit<EnhancementState, 'lastUpdated'> {
  const o = asObject(v);
  if (!o) return false;
  const legacy = o.revision === undefined && o.server_instance_id === undefined;
  const stamped = typeof o.revision === 'number' && Number.isSafeInteger(o.revision) && o.revision >= 0
    && typeof o.server_instance_id === 'string' && o.server_instance_id.length > 0;
  return (legacy || stamped) && typeof o.enabled === 'boolean'
    && typeof o.preset === 'string' && typeof o.intensity === 'number';
}

/**
 * A `{ fingerprint: {...} }` envelope: the track and album fingerprint endpoints both hand
 * `data.fingerprint` to the gradient renderer, so a body without that object is drift (#6063, #6454).
 */
export function hasFingerprintObject<T extends { fingerprint: object }>(v: unknown): v is T {
  const o = asObject(v);
  return o !== null && asObject(o.fingerprint) !== null;
}

/**
 * `GET /api/cache/stats`: the payload arrives bare, not wrapped in a success
 * envelope, so the three sections are checked at the top level (#4440).
 */
export function isCacheStatsShape(v: unknown): v is CacheStats {
  const o = asObject(v);
  if (!o) return false;
  return asObject(o.tier1) !== null && asObject(o.tier2) !== null && asObject(o.overall) !== null;
}

/** A guard for an object whose named fields are all numbers. */
export function hasNumericField<T extends object>(...keys: Array<keyof T & string>) {
  return (v: unknown): v is T => {
    const o = asObject(v);
    return o !== null && keys.every((key) => typeof o[key] === 'number');
  };
}

/** A guard for an object whose named field is an array. */
export function hasArrayField<T extends object>(key: keyof T & string) {
  return (v: unknown): v is T => Array.isArray(asObject(v)?.[key]);
}

/** A guard for an object whose named field is present and is an object or null. */
export function hasNullableObjectField<T extends object>(key: keyof T & string) {
  return (v: unknown): v is T => {
    const o = asObject(v);
    return o !== null && key in o && (o[key] === null || asObject(o[key]) !== null);
  };
}
