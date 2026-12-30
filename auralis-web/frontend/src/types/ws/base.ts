/**
 * WebSocket message types — base primitives domain.
 * Split from the former monolithic types/websocket.ts (#4081); consumers import
 * via the '@/types/websocket' barrel which re-exports every ws/* module.
 */


import type { WebSocketMessageType } from './registry';


// ============================================================================
// Base Message Interface
// ============================================================================

export interface WebSocketMessage<T = unknown> {
  type: WebSocketMessageType;
  data: T;
  timestamp?: number;
}


/**
 * WebSocket error message sent by backend security layer (#2874).
 *
 * Note: Does NOT extend WebSocketMessage because the backend schema uses
 * top-level `error`/`message` fields instead of a `data` wrapper.
 */
export interface WebSocketErrorMessage {
  type: 'error';
  error: string;   // e.g. "rate_limit_exceeded", "validation_error"
  message: string;  // Human-readable description
  /** Type of the client message this rejects, when known (#5885). */
  command?: string | null;
  request_id?: string | null;
  timestamp?: string;
}


// ============================================================================
// Helper Types from Backend
// ============================================================================

export interface TrackInfo {
  id: number;
  title: string;
  /** Every artist, as the library's TrackResponse sends them (#6508); `[]` when there is none. */
  artists?: string[];
  /** The artists joined for display; `''` when there is none (no sentinel since #6508). */
  artist: string;
  /** `null` when the track has no album (no "Unknown Album" sentinel since #6508). */
  album: string | null;
  duration: number;
  /**
   * #3634: backend's player_state TrackInfo declares filepath as
   * Field(exclude=True), so WS-sourced queue entries don't have it.
   *
   * #4586: REST endpoints don't return it either — `serialize_track()` defers
   * to `Track.to_dict()`, which omits `filepath` — so this is effectively
   * never populated. #3205 made that deliberate (no server-path leakage).
   * Use `format` for format-aware logic rather than parsing this.
   */
  filepath?: string;
  /** `null` for a track without artwork — the backend sends the key either way. */
  artwork_url?: string | null;
  /** Audio container/codec ("flac", "mp3"); `null` when unknown. */
  format?: string | null;
  /** Sent even without artwork, so art that appears later can be fetched by album (#6586). */
  album_id?: number | null;
}

