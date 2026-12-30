---
description: "Deep security audit aligned with OWASP Top 10 (2021) — across backend, library, frontend"
argument-hint: "[--focus <categories>] [--depth shallow|deep] [--limit <N>]"
---

# Security-Focused Audit (OWASP Top 10)

Perform a deep security audit of the Auralis music player aligned with the OWASP Top 10 (2021).

**Architecture**: This is an orchestrator. Each OWASP category runs as an Agent-tool subagent (`subagent_type: general-purpose`, `model: sonnet`). Max 3 run concurrently.

See `.claude/commands/_audit-common.md` for project layout, severity framework, methodology, context management rules, deduplication, and finding format.

## Parameters (from $ARGUMENTS)

- `--focus <categories>`: Comma-separated OWASP categories (e.g., `A01,A03,A07`). Default: all 10.
- `--depth shallow|deep`: `shallow` = check key patterns only; `deep` = trace full data flows. Default: `deep`.
- `--limit <N>`: Stop after N findings. Default: unlimited.

## Severity Examples

| Severity | Security-Specific Examples |
|----------|--------------------------|
| **CRITICAL** | Path traversal to arbitrary files, unvalidated FFmpeg args allowing code execution, exposed debug endpoints |
| **HIGH** | WebSocket connect check bypassable, unvalidated file uploads, CORS `allow_credentials=True` with `["*"]` origins, a file route bypassing `path_security.py` |
| **MEDIUM** | Missing input sanitization, overly broad file access, insufficient rate limiting |
| **LOW** | Missing security headers, undocumented API surface, verbose error messages leaking internals |

## OWASP Top 10 Checklist

For each category, check the specific items listed. Do NOT limit yourself to these — they are starting points.

### A01: Broken Access Control
- [ ] WebSocket connections — the connect-time Origin check is `ConnectionManager.connect()` in `auralis-web/backend/websocket/connection_manager.py` (`ALLOWED_WS_ORIGINS`, built from `config/origins.py`; an empty Origin is accepted only from a loopback client host, #3845; a denial does a bare `accept()`, `close(1008)` and raises `WebSocketOriginRejected` without registering the socket or reading from it, so the browser sees 1008 rather than 1006, #4703 / #5883). The same method caps open sockets at `WS_MAX_CONNECTIONS` (16, `config/limits.py`), counted under the manager's lock after `accept()`, and refuses the next with 1013 (#6171 part, f75423015; the issue stays open for the paused-stream slot hold, whose pause wait is unbounded by design; idle per-IP limiter buckets are swept, 7d3d02cdb). `ws_handlers/connection.py:setup_connection` only delegates to it. Can it be bypassed (missing/spoofed Origin, subprotocol, query param, a proxied non-loopback `client.host`)? Uvicorn runs with `proxy_headers=False` (#6168), so `X-Forwarded-For` cannot rewrite `client.host` into a loopback address. `auralis-web/backend/websocket/rate_limiter.py` and `auralis-web/backend/websocket/message_validation.py` are NOT connect checks: they are the per-message rate limiter and the size/JSON-depth validator, called from `routers/system.py` (see A07).
- [ ] All 20 registered routers (list them from `auralis-web/backend/config/routes.py`) — which have NO auth checks? `OriginCheckMiddleware` (`config/middleware/origin_check.py`) is the REST-side gate: a POST/PUT/DELETE/PATCH under `/api` needs a trusted Origin (empty only from loopback, #4893), and since #6158 a GET under `/api` that the browser marks `Sec-Fetch-Site: cross-site` or `same-site` is refused unless its Origin or Referer is trusted. Does a state-changing or expensive GET exist that a no-cors cross-origin fetch could still fire (a client sending no `Sec-Fetch-Site` is deliberately unaffected)?
- [ ] File-reading endpoints — `routers/files.py` is upload + formats only (`files_upload.py`: file-count and byte caps, extension and magic-byte checks, `uuid4` destination; plus a per-request total of `MAX_UPLOAD_REQUEST_BYTES` and an uploads-directory ceiling of `MAX_UPLOAD_DIR_BYTES` enforced by `UploadBudget` in `files_upload_budget.py`, #6167, a65783dd8, `tests/backend/test_upload_budgets_6167.py`). Uploads land in `uploads_dir()` (`auralis/library/data_dir.py`, follows `AURALIS_DATA_DIR`), which `get_allowed_directories()` lists as that one directory, never the whole data dir, so path-validated routes accept the tracks an upload creates (#6513, 776f39ca2; `tests/backend/test_uploads_on_path_allowlist_6513.py`). Removing a track, a prune or a library reset unlinks the upload files it owned through a Session `after_commit` listener, and `after_rollback` discards the list (`release_uploaded_files` in `track_deletion.py`, #6453, 8e1ea5024; `tests/auralis/library/test_upload_release_6453.py`): can it unlink a file outside `uploads_dir()`? `routers/processing_upload.py` budgets its inputs under the temp dir with its own `MAX_PROCESSING_UPLOAD_DIR_BYTES` (2 GiB), and `discard_upload_input` (`core/job_cleanup.py`) removes a FAILED or CANCELLED job's input (#6517, 2e441c716; `tests/backend/test_upload_input_release_6517.py`). The routes that serve a file back are `routers/artwork.py` (`FileResponse`) and `routers/processing_jobs.py` `download_result` (hand-rolled containment under `tempfile.gettempdir()`, #2561); lyrics/metadata routes (`routers/tracks.py`, `metadata_deps.py`, `metadata_batch.py`) call `validate_file_path`. Can a user request files outside the music library? Does each route use `auralis-web/backend/security/path_security.py`, or hand-roll containment correctly?
- [ ] `path_security.py` itself (the allowlist registry is `path_allowlist.py` and the error types plus `@_logs_rejections` are `path_errors.py`, split out in #6271) — does containment survive symlinks, `..` after normalization, UNC/drive-relative paths, and case-insensitive filesystems? The `validate_file_path` docstring is the canonical list of who validates and who deliberately does not (the playback load path and the streamlined cache worker, #5303 / #5322). Do not re-report a listed non-caller; report a caller missing from both lists.
- [ ] Library scanner (`auralis/library/scanner/`) — it follows symlinked subdirectories with only cycle detection, and that is a decision (#4823 closed as keep-current-behavior), not a finding. Scan roots have no allowlist either: `validate_user_chosen_directory` rejects `..` before `resolve(strict=True)` and refuses OS system trees (87b33dcb) and, since 01bb6478a (#6164), the system temp directory itself and the app data directory (`_is_app_scratch_root`, `tests/backend/test_scan_root_app_scratch_6164.py`). `trusted_scan_folders()` (`security/path_security.py`) re-applies the same system-tree and scratch-root checks to the *persisted* list when it is read, dropping and logging each entry, and startup registration and the auto-scanner (scan and watchdog) both read through it (#6525, c5da71c31; `tests/backend/test_persisted_scan_folders_rechecked_6525.py`); existence is not required, so an unmounted drive stays trusted. Check that every scan-folder entry point goes through it or `validate_directory_list`: `routers/settings.py` calls them directly, and `routers/library_scan.py` relies on the `LibraryScanRequest` validator in `schemas/library.py`.
- [ ] Artwork endpoints — path traversal via metadata manipulation? Folder-cover lookup goes through `folder_artwork.read_folder_artwork` (`auralis/library/folder_artwork.py`): `lstat`, a regular file within the size cap, a bounded read and a magic-byte check, so a symlinked or FIFO `cover.jpg` is refused (#6160). The caches follow the open database through `auralis/library/data_dir.py` (default `~/.auralis`, `AURALIS_DATA_DIR` override, #5751): can a path derived from a library or album id leave that root?
- [ ] Streaming endpoints — can a user stream any file on the filesystem? Stream requests resolve a track and validate its path in `auralis-web/backend/core/stream_track_resolution.py` — is every stream path (enhanced, normal, seek) routed through it?

### A02: Cryptographic Failures
- [ ] Are any API keys, tokens, or secrets hardcoded in the codebase? The artwork API credentials come from `AURALIS_DISCOGS_TOKEN` / `AURALIS_LASTFM_KEY` via `resolve_credentials()` in `auralis/cli/fetch_artwork.py` (the `--discogs-token` / `--lastfm-key` arguments still work but warn that `ps` and shell history expose them), and the Discogs token is an unredirected `Authorization` header so a redirect to another host does not replay it (#6182, 75e05d8e). The Last.fm key stays in the query string because that API takes it nowhere else. Does any other client put a credential on a command line or in a header urllib would copy across a redirect?
- [ ] SQLite database at `~/.auralis/library.db` — is it world-readable? The owner-only chmods on the data dir, the library file, its `-wal` / `-shm` sidecars and the migration backup all call `restrict_to_owner()` (`auralis/library/database_engine.py`), which logs one WARNING naming the file and the OS reason when the chmod is refused instead of swallowing it (#6543, 1852ed6ff; `tests/auralis/library/test_owner_only_chmod_warns_6543.py`). Does a new site `chmod` and swallow `OSError` itself?
- [ ] WebSocket traffic — is it encrypted (WSS vs WS)?
- [ ] Any sensitive data stored in localStorage or sessionStorage?
- [ ] `.env` files — excluded from git? Check `.gitignore`.

### A03: Injection
- [ ] SQL injection — all queries via SQLAlchemy ORM, or is there raw SQL?
- [ ] Command injection — FFmpeg invocations in `auralis/io/` — are file paths sanitized?
- [ ] Path traversal — `unified_loader.py` — can a crafted filename escape the library root?
- [ ] Template/XSS — does the frontend render user-supplied metadata (track names, album art URLs) unsafely?
- [ ] Audio metadata — can malicious ID3 tags trigger injection when displayed or processed? Tag text is bounded before storage (genre length and count #6165, artist tag before the featuring regexes #6154, track/disc numbers, d8ae6c314); repeated ARTIST/GENRE values are all kept since #5732 (a77915ef9, `MULTI_VALUED_FIELDS` in `metadata_extractor.py`, pinned by `tests/auralis/library/test_id3_multivalue_6133.py`) — does a file with thousands of repeated tags still stay within the length and count bounds); a corrupt file answers one fixed 422 on every metadata route with no path in the body (#5993, `routers/errors.py`). Repeated tag values are bounded and de-duplicated in linear time (#6510, f66ea5f6b; `tests/auralis/library/test_tag_value_caps_6510.py`), and tag text read from a file is cut to the library's caps before it is stored or served (#6515, dc5509c96; `tests/backend/test_tag_text_caps_6515.py`). Tag text that reaches a MusicBrainz search is one quoted phrase through `musicbrainz_phrase()` (`auralis/utils/artwork_security.py`, #6516, 372d77aaa; `tests/regression/test_musicbrainz_query_escaping_6516.py`): does any other provider interpolate tags into a query string?
- [ ] libsndfile exposure — `auralis/io/sndfile_guard.py` wraps `soundfile.SoundFile`'s read-mode open (which `sf.info`, `sf.read` and `sf.blocks` go through), reads the header first, and lets only WAV/RF64/BW64/RIFX, AIFF/AIFC, FLAC, AU, Ogg and MPEG through, refusing IMA-ADPCM WAV with `UnsupportedAudioContainer`; `auralis.io` installs it on import (#6512, 4647609cd; `tests/auralis/io/test_sndfile_guard_6512.py`). The bundled libsndfile 1.2.2 has memory-safety CVEs in readers Auralis does not need, and libsndfile picks its reader from content, not the extension. Does a decode path open audio without importing `auralis.io`, or call a libsndfile binding other than `soundfile`?

### A04: Insecure Design
- [ ] Player state machine — can invalid transitions cause undefined behavior?
- [ ] Chunked processor — what happens with malformed audio chunks? Artwork images are bounded by `open_bounded_image` in `auralis/utils/artwork_security.py` (`MAX_ARTWORK_PIXELS` 8192x8192 from the header, `MAX_LOCAL_ARTWORK_BYTES` 16 MiB): a decompression bomb is dropped by the extractor and downloader and answers 404 from the thumbnail route, never the original (#6153).
- [ ] Queue controller — can queue manipulation cause out-of-bounds access?
- [ ] Fingerprint system — can a specially crafted file cause excessive resource consumption?

### A05: Security Misconfiguration
- [ ] CORS settings in `auralis-web/backend/config/middleware/` (`__init__.py` wires CORSMiddleware, `hosts.py` builds the list; NOT `main.py` — it moved), with the allowed origins built by `auralis-web/backend/config/origins.py` (loopback origin policy) — `allow_credentials=True` with `["*"]` origins? Does the allow-origins builder widen the set more than the localhost/dev-port case requires?
- [ ] `SecurityHeadersMiddleware` — which headers does it actually set, and are any (CSP, X-Frame-Options) missing or permissive?
- [ ] Middleware ordering — `add_middleware` is LIFO. The documented inbound order in `setup_middleware()` is CORS → SecurityHeaders → NoCache → OriginCheck → TrustedHost → RateLimit → UnhandledException. Does a security middleware end up running *after* something it should gate, and does a short-circuit 400/403/429 — or the generic 500 `UnhandledExceptionMiddleware` answers for an escaped route exception (#5986) — still carry the security headers and CORS? `LoggingTrustedHostMiddleware` / `LoggingCORSMiddleware` (`config/middleware/logged_rejections.py`) leave a WARNING for a refused Host header or CORS preflight (#6186). CORS `allow_headers` must list every custom header the frontend sends (`X-Confirm-Reset`, #5989).
- [ ] Debug/development endpoints accessible in production?
- [ ] `--dev` flag behavior — what security features does it disable? Dev mode is `--dev` or `AURALIS_DEV_MODE` (`is_dev_mode()` in `auralis-web/backend/config/app.py`; it re-enables Swagger/ReDoc/OpenAPI and widens the origin allow-lists, #4802). The Electron development spawn sets `AURALIS_DEV_MODE=1` and the production spawn forces `0` (`buildBackendEnv` in `desktop/backend-env.js`, #5373 / #4898), so a packaged build never inherits an ambient value: check both branches. It also skips the StaticFiles mount: `mount_frontend()` in `auralis-web/backend/config/fallback_routes.py`, moved out of `main.py` in 3d69275a.
- [ ] Catch-all routes (`register_fallback_routes()`, same file) — unmatched `/api` paths and unregistered WebSocket paths must answer before the StaticFiles mount sees them, and the frontend-missing page must not disclose the install path (#4351). Is the registration order in `main.py` (routers → fallbacks → mount) intact?
- [ ] Default configuration values — any that are insecure? The fixed-name temp directories under the OS temp root are created by `create_secure_temp_dir()` (`config/limits.py`): owner-only 0o700, refusing a symlink, a non-directory or a directory owned by another user (#4855, #6155). The chunk-cache owner marker sits directly in the shared temp root, so `read_owned_marker()` / `write_owned_marker()` (`config/startup/owner_marker.py`) open it with `O_NOFOLLOW` and trust only a regular file owned by this user (#6514, b63293e57; `tests/backend/test_chunk_owner_marker_hardened_6514.py`). Does another file written directly under `tempfile.gettempdir()` use plain `read_text()` / `write_text()`? The caches and temp dirs are pruned and swept by `core/dir_sweep.py`, which ages and sizes entries by `lstat` and never follows a symlink (#6629, 6c6a2084e).
- [ ] Error responses (`auralis-web/backend/routers/errors.py` and the exception handlers in `auralis-web/backend/config/app.py`) — do they leak stack traces, file paths, or internal state?

### A06: Vulnerable and Outdated Components
- [ ] Check `requirements.txt` for known CVEs in dependencies.
- [ ] Check `auralis-web/frontend/package.json` for known CVEs.
- [ ] FFmpeg version — are there known vulnerabilities in the expected version?
- [ ] Rust crate dependencies in `vendor/auralis-dsp/Cargo.toml`.
- [ ] Electron — `desktop/electron-version.test.js` fails when `desktop/pnpm-lock.yaml` resolves an Electron below the advisory floor (#6152, #6519), and Dependabot proposes the next patch and minor bumps for `/desktop` as one group (`.github/dependabot.yml`). The floor (`MIN_ELECTRON`) is the release taken, 45.4.1 since 96445f9d9, and the test also fails when the lock's major differs from the floor's, so a major bump must move the floor with it. The floor encodes only what was taken, not what is safe: a newly published advisory against 45.x is not caught by the test, so check Electron's advisories directly.
- [ ] Are dependency versions pinned or floating?

### A07: Identification and Authentication Failures
- [ ] Is there any authentication at all on the backend API? (By design there is none — Auralis is a desktop app bound to `127.0.0.1:8765`. Treat "no auth" as the documented baseline; report only where that baseline is *violated*, e.g. a surface reachable beyond localhost.)
- [ ] WebSocket auth — the Origin check runs at handshake only (`websocket/connection_manager.py`); `rate_limiter.py` (`WebSocketRateLimiter`) and `message_validation.py` (`validate_and_parse_message`) run per message from `routers/system.py`. Is anything trusted after the handshake that should be re-checked per message?
- [ ] Can any *local* process connect to port 8765 and control playback? Is the bind address actually `127.0.0.1` and never `0.0.0.0`? The port is `BACKEND_PORT` from `config/origins.py`, which reads `AURALIS_PORT` (f637c53e, #5796), so the bind port and the allowed origins are one value; the dev WebSocket fallback follows it too and every backend-port default is pinned to the backend's (#6645, 5b07499e5). Flag any second port literal. `docs/security/SECURITY_MODEL.md` is the documented baseline: a shared multi-user host, where another OS account can reach the loopback port, is out of scope (#6520, #6532), so report a surface that breaks the single-user model, not the model itself.
- [ ] Desktop app — does it restrict connections to localhost only? Launchers check the launch ID on the readiness response and terminate only processes they started (the desktop app never kills a port listener it did not spawn, #6518, 89f168d16). The packaged backend binary sits outside `app.asar`, so `verifyBackendBinary()` (`desktop/backend-integrity.js`) checks its SHA-256 against the build-time *backend-digest.json* before the spawn and refuses a missing record as firmly as a mismatch, with no `python3` fallback; macOS skips it because codesign rewrites the binary after the digest is recorded (#6527, 00e60a3ba). Electron spawns it with a stdin pipe and `AURALIS_STDIN_LIFELINE=1`, and `config/parent_lifeline.py` turns end-of-file on stdin (the parent died by any means) into a graceful uvicorn shutdown with a hard exit after `HARD_EXIT_AFTER_S` (#6720, bcce85036; `tests/backend/test_parent_lifeline_6720.py`): can a backend started without the variable (terminal, `dev.js`, tests) ever treat its stdin as a lifeline? The Flatpak production spawn sets `TMPDIR` to `XDG_CACHE_HOME` in `buildBackendEnv` so the PyInstaller extraction avoids a `noexec` mount (6f58e22f5). `desktop/url-safety.js` (`isSafeExternalUrl`, `isAllowedAppNavigation`, `isTrustedIpcSender`) gates what the shell opens, where the window may navigate and which frame may call the ipcMain handlers (top-level document on the app origin only, fails closed, #6174, 4cef926e0). `APP_PORT` there is the one packaged-port constant: `buildBackendEnv` pins `AURALIS_PORT` to it so an ambient value cannot move the backend off the origin Electron trusts (#6170, f1d9a8fa5). `desktop/package.json` `electronFuses` turn off `runAsNode`, the `NODE_OPTIONS` variable and `--inspect`, require the asar and turn on embedded-asar integrity validation (#6174, #6527; Windows and macOS only), and the default session denies every web-permission request. Main-process security events go to electron-log with control characters escaped (#6187 part, 55a4e0dce; #6187 is still open).
- [ ] Rate limiting — `RateLimitMiddleware` in `auralis-web/backend/config/middleware/rate_limit.py`: which routes does it cover (longest matching prefix wins, the bucket key is client + method + prefix; `/api/library/scan/status` keeps its own prefix budget (#5911); the mastering-recommendation GET and its #5956 budget were removed with the subsystem (#6741, 76cfa61d5), and `POST /api/library/reset` allows one call per window, `RATE_LIMIT_RESET_MAX`, #5069, 06309c57b), what are the limits in `auralis-web/backend/config/limits.py`, and can the window be reset or evaded? The WebSocket side has two budgets: `_rate_limiter` for commands and `_ping_limiter` (`WS_MAX_PINGS_PER_SECOND`, #5079) for `ping`, over which a ping is dropped silently; invalid and binary frames are charged to the main limiter and the transport caps inbound frames at `WS_MAX_MESSAGE_SIZE` through `ws_max_size` in `main.py` (#5915).

### A08: Software and Data Integrity Failures
- [ ] Database migrations (`migration_manager.py`) — are they validated before applying? A file with tables but no recorded schema version, or a failed version read, is refused with `MigrationError` instead of being stamped as current (#5851, #5597).
- [ ] Audio file integrity — are checksums validated after loading?
- [ ] Fingerprint data — can it be tampered with to cause incorrect similarity results? A `.25d` sidecar sits beside the audio, so its author is whoever supplied the music folder. `SidecarManager.write` signs it with an HMAC-SHA256 under a per-installation `sidecar.key` (`auralis/library/sidecar_signature.py`, owner-only, in the default data dir) and `sidecar_matches_audio` refuses an unsigned or badly signed one, so the extractor re-analyses (#6522, 8fac5f831; `tests/auralis/library/test_sidecar_signature_6522.py`); `fingerprint_block_is_valid` also requires band shares that sum to 1 and an `lufs` the analyser can produce, never the `-100.0` claim marker, and `FingerprintStorage.load` runs the same validator (#6524, bd7b6f4e6; `test_sidecar_measurable_values_6522_6524.py`). The central store is not signed: it lives beside the key. Does a new fingerprint ingress skip the validator or trust a sidecar without the signature?
- [ ] Frontend build — is there subresource integrity on loaded scripts?

### A09: Security Logging and Monitoring Failures
- [ ] Are failed operations logged with sufficient detail?
- [ ] File access attempts — are unauthorized accesses logged?
- [ ] WebSocket connections — are connect/disconnect events logged?
- [ ] Sensitive data in logs — are file paths, user data, or system info logged unsafely? `install_log_sanitizer()` in `auralis-web/backend/config/bootstrap.py` re-wraps the root handlers with the sanitizing formatter (#5393). Does a handler or logger created after it bypass that formatter? `main.py` passes `log_config=None` to uvicorn so its own loggers propagate to the sanitized root handler (#6184) and `access_log=False`, and a filter on `uvicorn.error` (`config/uvicorn_log_filter.py`) drops the per-connection INFO lines, so a hostile page looping sockets cannot roll the 1 MiB persisted log (#6487, db8bf4a69; `tests/backend/test_uvicorn_connection_logs_quiet_6487.py`). `route_uncaught_to_logging()` (`auralis/utils/log_formatter.py`, installed by `install_log_sanitizer()`) sends uncaught exceptions in any thread and `warnings` through logging, and the formatter renders exception groups and cached tracebacks sanitized (#6540, #6534); the Electron pipes persist each line escaped at its own Python level through `backendLogLines()` (`desktop/url-safety.js`). `sanitize_log_value` and `escapeControlChars` escape the same set, including U+2028/U+2029 and the bidi controls (#6535), redact the home directory under both spellings of a symlinked `HOME`, and `PathValidationError.log_text()` (`security/path_errors.py`) reduces every absolute path in a rejection to its file name (#6537, 76b3a8a11). All three SQLAlchemy engines are built with `hide_parameters=True`, so a logged DB error carries no filepath, title or scan folder (#6538, 8ded830f0). Is there a logging path the formatter or the record factory does not see, or an engine built without `hide_parameters`? Allowlist widening and narrowing (`register_allowed_directory` and its siblings) logs the folder name only (#6185); rejections log too, and a missing-file rejection logs the file name, not the absolute path (#6189, a62dde9e3). Rejections a remote page can trigger (origin check, WebSocket validation) log once per reason per window through `warn_throttled()` in `auralis-web/backend/config/log_throttle.py`, so a flood cannot evict earlier security entries from the rotating log (#6188, fdef5d97d; `tests/backend/test_rejection_logs_throttled_6188.py`). It arms one timer that writes the suppressed count when the window ends and names each new detail (origin, host or client) up to `MAX_DETAILS_PER_WINDOW` (#6541, 97065f2aa), and the WebSocket handshake rejections in `ConnectionManager` use it too (#6486, 7300eef00; `RateLimitMiddleware` no longer keeps its own copy). Does a new page-triggerable rejection log per request?

### A10: Server-Side Request Forgery (SSRF)
- [ ] Artwork fetching — can user-supplied URLs cause the backend to make arbitrary requests? Provider responses are read through `read_bounded` / the JSON helper in `auralis-web/backend/services/artwork_providers/bounded_read.py`, which cap the body and return `None` over the limit (#6190, #6191; `tests/backend/test_artwork_bounded_read_6190.py`): does any provider call the response object's own read or json methods directly?
- [ ] Outbound artwork requests are spaced per host by `auralis/utils/host_throttle.py` (#5069, ad232b194), since the per-album route cannot be rate-limited by path prefix; the `fetch_artwork` CLI's provider calls go through it too, via `artwork_sources/_common.fetch_metadata_json`, which also refuses redirects (#6546, #6548); the in-app downloaders share one artwork dimension cap and one redirect cap (#6644, 1125d5510). Does a new provider bypass any of them?
- [ ] Any endpoints that accept URLs and fetch them server-side?
- [ ] Metadata lookup services — do they accept user-controlled URLs?

## Key Security Files

| File | Purpose |
|------|---------|
| `auralis-web/backend/config/middleware/` | CORS, rate limiting, security headers, no-cache, origin check — one module each (moved out of `main.py`) |
| `auralis-web/backend/config/routes.py` | Router registration — the authoritative list of exposed surfaces |
| `auralis-web/backend/config/limits.py` | Rate-limit / request-size budgets |
| `auralis-web/backend/config/origins.py` | Loopback origin policy — how the allowed-origin set is built |
| `auralis-web/backend/core/stream_track_resolution.py` | Track lookup + path validation for every WebSocket stream path |
| `auralis-web/backend/main.py` | Composition only: wires the `config/` modules in order and binds uvicorn to `127.0.0.1` |
| `auralis-web/backend/config/app.py` | `create_app()`, exception handlers, `is_dev_mode()` |
| `auralis-web/backend/config/fallback_routes.py` | Catch-all `/api` and WebSocket routes, StaticFiles mount (skipped in dev) |
| `auralis-web/backend/config/bootstrap.py` | Logging bootstrap and log sanitizer, `sys.path` setup |
| `auralis-web/backend/security/path_security.py` | Filesystem path containment (validators); allowlist registry in `path_allowlist.py`, error types in `path_errors.py` |
| `auralis-web/backend/websocket/connection_manager.py` | `ConnectionManager.connect()`: the WebSocket Origin allowlist and loopback rule |
| `auralis-web/backend/websocket/rate_limiter.py` | Per-message WebSocket rate limiter (per connection and per client IP) |
| `auralis-web/backend/websocket/message_validation.py` | WebSocket frame size/JSON-depth/schema validation and `send_error_response` |
| `auralis-web/backend/ws_handlers/` | WebSocket message handling (connection, messages, playback commands) |
| `auralis-web/backend/routers/` | All 20 registered route handlers + `errors.py` (error-shape leakage) |
| `auralis-web/backend/core/audio_stream_controller.py` | WebSocket streaming |
| `auralis-web/backend/core/chunked_processor.py` | Audio chunk processing |
| `auralis/io/unified_loader.py` | File loading (FFmpeg, SoundFile) |
| `auralis/io/sndfile_guard.py` | Container allowlist in front of the bundled libsndfile |
| `desktop/url-safety.js`, `desktop/backend-integrity.js`, `desktop/backend-env.js` | Shell URL/IPC/navigation gates, packaged-backend digest check, backend spawn environment |
| `docs/security/SECURITY_MODEL.md` | The documented threat model and its out-of-scope list — the baseline findings are measured against |
| `auralis/library/scanner/` | Filesystem scanning |
| `auralis/library/database.py` | Database access orchestration (`LibraryDatabase`) |
| `auralis-web/backend/core/thumbnail_cache.py` | On-disk cache keyed on a hash of the source path — verify the key cannot be attacker-influenced into a path escape |
| `auralis/library/migration_manager.py` | Schema migrations |
| `auralis-web/frontend/src/services/` | API clients |
| `auralis-web/frontend/src/hooks/` | WebSocket and API hooks |

## Data Flow Security Trace

Trace how user-controlled data flows through the system:

1. **File paths**: Frontend search → Backend router → `security/path_security.py` → `LibraryDatabase` / repositories → unified_loader → FFmpeg — is the path validated at each boundary, and does every route actually go through `path_security`? Include the cache paths: a chunk or thumbnail cache key derived from a user-influenced path must not be able to write outside its cache directory.
2. **Audio metadata**: File on disk → unified_loader → ID3/metadata parser → database → API response → Frontend render — is metadata sanitized?
3. **WebSocket messages**: Frontend → `websocket/connection_manager.py` (`ConnectionManager.connect`, Origin) → `routers/system.py` (`websocket/rate_limiter.py` rate limit, `websocket/message_validation.py` message validation) → `ws_handlers/connection.py` → `ws_handlers/messages.py` → `core/audio_stream_controller.py` → processing_engine → chunked_processor → audio engine — are messages validated at the handler boundary, or trusted after handshake?
4. **Library scan paths**: User adds folder → `routers/library_scan.py` → `scanner/` → filesystem walk → database insert — can symlinks or special paths escape?

## Phase 1: Setup

1. Parse `$ARGUMENTS` for `--focus`, `--depth`, `--limit`
2. `mkdir -p /tmp/audit/auralis/security`
3. Fetch dedup baseline: the canonical dump from `_audit-common.md` Deduplication step 1 (`--limit 100000` + truncation assertion), redirected to `/tmp/audit/auralis/security/issues.json`
4. Scan `docs/audits/` for prior security audit reports

## Phase 2: Launch Category Agents

Launch one Agent-tool subagent per OWASP category (max 3 concurrent). Each agent writes its output to `/tmp/audit/auralis/security/a<NN>.md`.

Every agent prompt MUST include:
- The project root is `/mnt/data/src/matchering`
- The depth parameter value
- The limit parameter value (if set)
- Reference to dedup file: `/tmp/audit/auralis/security/issues.json`
- The key security files table and data flow security traces from this file
- The context management rules from `_audit-common.md`
- The per-finding format below

### Per-Finding Format

```
### <ID>: <Short Title>
- **Severity**: CRITICAL | HIGH | MEDIUM | LOW
- **OWASP Category**: A01–A10
- **Location**: `<file-path>:<line-range>`
- **Status**: NEW | Existing: #NNN | Regression of #NNN
- **Description**: What is wrong and why
- **Evidence**: Code snippet or exact call path
- **Exploit Scenario**: Step-by-step how an attacker could exploit this
- **Impact**: What is compromised (data, access, availability)
- **Suggested Fix**: Brief direction (1-3 sentences)
```

Category → Output mapping:
- A01 (Broken Access Control) → `/tmp/audit/auralis/security/a01.md`
- A02 (Cryptographic Failures) → `/tmp/audit/auralis/security/a02.md`
- A03 (Injection) → `/tmp/audit/auralis/security/a03.md`
- A04 (Insecure Design) → `/tmp/audit/auralis/security/a04.md`
- A05 (Security Misconfiguration) → `/tmp/audit/auralis/security/a05.md`
- A06 (Vulnerable Components) → `/tmp/audit/auralis/security/a06.md`
- A07 (Auth Failures) → `/tmp/audit/auralis/security/a07.md`
- A08 (Data Integrity Failures) → `/tmp/audit/auralis/security/a08.md`
- A09 (Logging Failures) → `/tmp/audit/auralis/security/a09.md`
- A10 (SSRF) → `/tmp/audit/auralis/security/a10.md`

## Phase 3: Merge

1. Read all `/tmp/audit/auralis/security/a*.md` files
2. Combine into `docs/audits/AUDIT_SECURITY_<TODAY>.md` with structure:
   - **Executive Summary** — Total findings by severity, key themes, most exploitable issues
   - **Data Flow Security Matrix** — Which flows are safe, which have gaps
   - **Findings** — Grouped by severity (CRITICAL first), deduplicated across categories
   - **Relationships** — How findings interact (e.g., A01 + A05 chaining)
   - **Prioritized Fix Order** — What to fix first and why
3. Remove cross-category duplicates (same file:line found by multiple categories)

## Phase 4: Cleanup

1. `rm -rf /tmp/audit/auralis/security`
2. Inform user the report is ready
3. Suggest: `/audit-publish docs/audits/AUDIT_SECURITY_<TODAY>.md`

## Labels

Use labels when publishing: severity label + `security` + `bug`
