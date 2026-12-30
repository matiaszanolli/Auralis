# Backend audit · 30 December 2026

## Executive summary

At commit `c3bc74239`, the review found **three new findings**. Two are medium severity and one is low. There are no confirmed high or critical findings in the reviewed paths. A seek can revert mastering intensity, a playlist can outgrow its reorder API, and a second socket can interrupt prefetch.

The review covered all eleven dimensions inline through route introspection, targeted source traces and local probes. It excluded vulnerability discovery, frontend execution, full-library scale tests and hardware playback. Findings were checked against 6,642 GitHub issue titles through #6922 and relevant local issue snapshots. No prior audit reports were consulted.

## Route coverage matrix

The local FastAPI app registered 92 HTTP operations across the router families below, plus the system WebSocket. All 92 handlers are coroutine functions. I excluded the fallback mount and catch-all routes. A same-method path comparison using representative numeric parameters found no shadowing. Body counts include file inputs. Model counts refer to FastAPI response models. Registration confirms declared contracts only.

| Router | HTTP | Bodies | Models | Validation reviewed |
|---|---:|---:|---:|---|
| albums | 5 | 0 | 5 | Route registration and response declarations |
| artists | 3 | 0 | 3 | Route registration and response declarations |
| artwork | 4 | 0 | 3 | Binary content on image GET |
| cache_streamlined | 5 | 0 | 5 | Schema inventory and worker snapshot probe |
| enhancement | 4 | 3 | 4 | Preset and intensity resolution |
| files | 1 | 1 | 1 | Multipart body declaration |
| fingerprint_queue | 3 | 0 | 3 | Enqueue path and query declarations |
| fingerprint_status | 2 | 0 | 2 | Status and fingerprint declarations |
| health | 3 | 0 | 3 | Readiness, version and health declarations |
| library | 2 | 0 | 2 | Stats and reset declarations |
| library_scan | 2 | 1 | 2 | Scan request and status declarations |
| metadata | 4 | 2 | 4 | Track and batch body declarations |
| player | 16 | 10 | 16 | Playback and queue models |
| playlists | 10 | 5 | 10 | Handler seam tests and list bounds probe, BE-01 |
| processing_api | 10 | 2 | 9 | Job request and binary download |
| settings | 5 | 3 | 5 | Partial update, reset and propagation |
| similarity | 4 | 0 | 4 | Compare, explain, fit and search declarations |
| similarity_graph | 3 | 0 | 3 | Build, stats and clear declarations |
| system | WS | — | — | Dispatch, replacement and teardown, BE-02 and BE-03 |
| tracks | 6 | 0 | 6 | Pagination and asynchronous repository calls |

## Findings

**Medium**

### BE-02 — A second seek loses the intensity accepted on the first

- **Severity** MEDIUM
- **Dimension** WebSocket streaming and seek
- **Status** NEW
- **Location** `auralis-web/backend/ws_handlers/playback_commands.py:140-149`, `auralis-web/backend/ws_handlers/seek_command.py:63-73` and `auralis-web/backend/ws_handlers/seek_command.py:96-127`
- **Description** Enhanced play records its resolved intensity in the connection snapshot. Seek uses an explicit override when provided, but leaves the snapshot at its original value.
- **Evidence** An asyncio probe used the real handlers and StreamState with recording stream callbacks. Enhanced play at 0.4, seek to 15 s at 0.8, then seek to 18 s with intensity omitted dispatched intensities **0.4 → 0.8 → 0.4**. Settings remained enabled and unchanged throughout. The snapshot contract is documented at `auralis-web/backend/ws_handlers/context.py:43-49`.
- **Impact** A client sending sparse seek commands can hear a change in processing strength while scrubbing. Clients that always repeat the intensity avoid this.
- **Siblings** Enhanced play writes the snapshot. Normal play takes no intensity. The issue arises on consecutive enhanced seeks.
- **Related** #4677 handles explicit client overrides, #4742 isolates clients and #6568 prioritizes later Settings changes. None updates the connection after a seek override.
- **Suggested fix** Store accepted enhanced seek parameters and their Settings revision with the replacement stream. Verify that an omitted next intensity inherits the override and a newer Settings change still wins.

### BE-01 — Large playlists can grow beyond the reorder contract

- **Severity** MEDIUM
- **Dimension** Route handlers and schemas
- **Status** NEW
- **Location** `auralis-web/backend/routers/playlists_models.py:49-53`, `auralis-web/backend/schemas/request_bounds.py:33-53`, `auralis-web/backend/routers/playlists_tracks.py:98-101` and `auralis-web/backend/routers/playlists_tracks.py:142-147`
- **Description** Create and batch add cap each input list at 50,000 tracks. Subsequent additions can grow the playlist further. A reorder must now include its entire previous order using that same bounded list.
- **Evidence** The local ReorderTrackRequest probe accepted 50,000 distinct IDs and raised Pydantic `too_long` at 50,001. A shorter list cannot represent that order. For a real move, the repository compares the full ordered ID list at `auralis/library/repositories/playlist_ordering_mixin.py:156-164` and the route translates a mismatch to 409.
- **Impact** After adding track 50,001, a legitimate drag receives 422 with a complete snapshot or 409 with a truncated one. The user cannot reorder until they remove tracks.
- **Siblings** Both single and batch adds permit growth. Queue move has a separate contract.
- **Related** #6562 covers transaction ordering. A request-size mismatch remains independent of isolation.
- **Suggested fix** Include an opaque playlist revision in detail responses and compare it inside the reorder transaction. Keep the per-request batch bound. Exercise a move after crossing the limit.

**Low**

### BE-03 — A failed second stream can clear the first stream’s prefetch target

- **Severity** LOW
- **Dimension** Caching, invalidation and lifecycle
- **Status** NEW
- **Location** `auralis-web/backend/core/stream_normal.py:86-93` and `auralis-web/backend/core/stream_normal.py:244-247`, `auralis-web/backend/core/stream_enhanced_lifecycle.py:159-164`, `auralis-web/backend/cache/playback_mixin.py:155-170`
- **Description** Cleanup checks only the track ID before clearing a process-wide playback snapshot. Two sockets can stream the same track. Even a stream that never published a position can remove another stream’s snapshot.
- **Evidence** In an isolated Python process, the real manager held track 42 at 16 s, chunk 1, adaptive intensity 0.5. I ran the normal stream entry point with a real semaphore and a stub track resolver returning no track. It returned before publishing its own position. The snapshot after its finally block was None. The worker exits on that value at `auralis-web/backend/core/streamlined_tiers.py:46-48`. The enhanced delivery callback can only advance an existing target, so subsequent deliveries cannot restore it.
- **Impact** The live stream loses background prefetch until a later playback update. The probe demonstrated loss of worker state, not an audible dropout.
- **Siblings** Enhanced play and seek share the same cleanup guard. Progress updates also identify a stream only by track.
- **Related** #5959 initialized playback status for the worker. The independent cancellation registry already checks ownership by identity.
- **Suggested fix** Return an ownership token when publishing position. Compare it under the manager lock on progress and teardown. Skip cleanup for streams that never acquired ownership. Test two sockets on one track and an early startup failure.

## Relationships and fix order

1. Fix BE-02 first. It affects processing parameters during an ordinary seek sequence with optional fields.
2. Fix BE-01 before rolling out strict reorder checks to very large playlists. It requires a coordinated order token across client and server.
3. Fix BE-03 separately. Both BE-02 and BE-03 concern stream state, but the former is local to a socket and the latter is a process-wide worker target.

## Verification record

| Dimension | Area | Evidence |
|---|---|---|
| 1 | Routes | See the live route matrix and BE-01. |
| 2 | WebSocket | Traced dispatch, active task replacement, flow control and cleanup. Used the real command handlers in the BE-02 probe. |
| 3 | Chunk processing | Compared actual trim and segment output to monotonically indexed source frames for 15, 25 and 35 seconds, each at the boundary and ±1 frame, across 44.1, 48 and 96 kHz. All 27 mono probes preserved exact order and count. This isolates geometry from DSP and codec behavior. |
| 4 | Processing | Traced reference and adaptive work through job execution and its executor budget. The job timeout starts on execution. Missing references raise an error before processing. Stream initialization and chunk work use separate pools. |
| 5 | Schemas | Generated OpenAPI and checked settings, output format and bit depth, playlist snapshots and queue request types. See BE-01. |
| 6 | Middleware and configuration | Inspected the assembled middleware order, route registration, fallback mount and shutdown budget. CORS wraps the stack and the exception wrapper is innermost. The shutdown cancellation tests passed. |
| 7 | Errors | Examined typed HTTP translation, job error mapping, read timeouts and enhanced timeout aborts. Focused tests covered both normal and seek-related error paths. |
| 8 | Performance | Checked track query offloading, normal stream header and incremental reads, lookahead task draining, stream initialization, job executor separation and cache worker state. No load or memory benchmark was run. |
| 9 | Test coverage | Ran 148 tests across 12 files. New regression cases to add are listed in BE-01 through BE-03. Happy and error paths were not exercised for every route. |
| 10 | Caching | Examined file signature and intensity keys, playback snapshots, worker eligibility and same-track teardown. See BE-03. |
| 11 | Seek and buffering | Followed position mapping through the normal and enhanced plans, per-socket command cancellation, conversion hold release and lookahead draining. The numerical seek tests passed. BE-02 concerns persistence across commands. |

### Scoped test run

Python 3.14.0 and pytest 9.2.0 completed **148 passed in 4.48 s** with a 20-second timeout per test.

- `tests/backend/test_enhanced_seek_accuracy.py`
- `tests/backend/test_normal_seek_accuracy.py`
- `tests/backend/test_job_budget_starts_at_run_5978.py`
- `tests/backend/test_cache_playback_snapshot.py`
- `tests/backend/test_playlists_router_handler_seam_4670.py`
- `tests/backend/test_job_error_mapping.py`
- `tests/backend/test_lifespan_shutdown_on_cancellation_4801.py`
- `tests/backend/test_chunk_timeout_seek_stream_abort_5074.py`
- `tests/backend/test_chunk_timeout_stream_abort_4999.py`
- `tests/backend/test_chunk_cache_intensity_precision_5474.py`
- `tests/backend/test_job_worker_backpressure_5949_5950.py`
- `tests/backend/test_ws_type_registry_drift_4680.py`

## Triage ledger (added 2026-12-30)

| Finding | Severity | Validation | Deduplication | GitHub issue |
|---|---|---|---|---|
| BE-02 | MEDIUM | Confirmed | New | [#6937](https://github.com/matiaszanolli/Auralis/issues/6937) |
| BE-01 | MEDIUM | Confirmed | New | [#6938](https://github.com/matiaszanolli/Auralis/issues/6938) |
| BE-03 | LOW | Confirmed | New | [#6946](https://github.com/matiaszanolli/Auralis/issues/6946) |
