/**
 * Timing policy shared across the frontend (#5800).
 *
 * Each of these was a literal re-typed at several call sites, which is how the
 * WebSocket reconnect backoff ended up 1.5x in the declared default and 2x in
 * the only caller. Request timeouts live with the request code
 * (`DEFAULT_TIMEOUT_MS` in `utils/apiRequest.ts`) and reconnect policy with
 * `WebSocketManager` (`utils/errorHandling.ts`).
 */

/** How long React Query treats fetched data as fresh. Fingerprints and the app default use it. */
export const QUERY_STALE_TIME_MS = 5 * 60 * 1000;

/**
 * How long React Query keeps an inactive query's cache before garbage
 * collecting it (the fingerprint hooks each re-typed 30 minutes, #6221).
 * Named to match #6064's proposal so that sweep and this constant converge
 * on one name.
 */
export const QUERY_GC_TIME_MS = 30 * 60 * 1000;

/** Keystrokes settle this long before a search request fires. */
export const SEARCH_DEBOUNCE_MS = 300;

/**
 * Bound on registering a scanned folder in the path allowlist (#5865): a
 * millisecond endpoint, dispatched beside the scan and non-fatal on failure (#6457).
 */
export const SCAN_FOLDER_REGISTRATION_TIMEOUT_MS = 5_000;

/**
 * The WebSocket reconnect budget every layer agrees on (#6220): the
 * WebSocketManager default (utils/errorHandling.ts), the production cap in
 * useWebSocketConnection, and the Redux slice's initial state (whose value
 * feeds canReconnect in selectors/connection.ts). Production slices and
 * manager must match or canReconnect lies about when the manager gives up;
 * DEV uses a smaller cap to reduce console spam.
 */
export const DEFAULT_MAX_RECONNECT_ATTEMPTS = 10;
export const DEV_MAX_RECONNECT_ATTEMPTS = 3;

/**
 * How often the WebSocket client sends a heartbeat. Mirrors the backend's
 * WS_HEARTBEAT_INTERVAL_SECONDS (config/limits.py); tests/backend/
 * test_frontend_stream_mirror_6634.py fails when the two drift.
 */
export const WS_HEARTBEAT_INTERVAL_MS = 30 * 1000;
