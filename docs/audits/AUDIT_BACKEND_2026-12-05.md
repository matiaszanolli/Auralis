# Backend Audit Report - 2026-12-05

**Scope**: `auralis-web/backend/` (routes, WebSocket, chunked processing, processing engine, schemas, middleware/config, error handling, performance, tests, caching, seek/buffering). Eleven dimensions, deep.
**Audited commit**: `c21f66111`. Other sessions committed during the audit (HEAD reached `63e7f4eb7`); findings are against `c21f66111`.
**Dedup baseline**: all 6544 GitHub issues (highest #6809), plus earlier reports.

## Executive Summary

| Severity | NEW | Regression | Total |
|---|---|---|---|
| CRITICAL | 0 | 0 | 0 |
| HIGH | 2 | 1 | 3 |
| MEDIUM | 6 | 0 | 6 |
| LOW | 30 | 1 | 31 |
| **Total** | **38** | **2** | **40** |

43 raw findings; 3 cross-dimension duplicates merged. Findings already tracked by open issues are listed at the end and are not counted.

**Most important**

- **BE-D2-02**: backend CI has been red on `origin/master` since `c21f66111` (9 new failures), which hides any further regression.
- **BE-D6-01** (HIGH): the packaged app ships without Pillow, so thumbnails fail and the artwork decompression-bomb guard is off.
- **BE-D3-02** (HIGH, regression of #5558): returning from a quiet passage to a loud one can burst to a peak of 4.56 for up to 50 ms.
- **BE-D3-01** (HIGH): raw `.aac` files are cut short or followed by minutes of silence.
- **BE-D7-01**: truncated MP3/M4A files get silent chunks that are cached as real renders and reported as completed.
- **BE-D11-01**: auto-resume after a chunk failure can jump playback forward past audio that had already arrived.
- **BE-D5-01**: clearing a tag in the metadata editor does nothing, and Save reports success.

**Confidence**: each finding says what was reproduced and what was inferred from reading. The merge step re-checked BE-D2-02, BE-D3-02, BE-D5-01, BE-D6-01 and BE-D11-01 (see their audit notes). The others rest on the dimension audit alone. Reproduction scripts named in findings were temporary and were not kept.

## Route Coverage Matrix

Registered in `auralis-web/backend/config/routes.py`. Counts come from each factory's OpenAPI schema: 95 HTTP routes plus 1 WebSocket. Path ids are generally `ge=1` only; `OverflowError` maps to 404.

| Router | Routes | Validation status / gaps |
|---|---|---|
| processing_api | 10 | Pydantic/Literal; `job_id` plain str; `ProcessingSettings.sample_rate` unbounded, eq/dynamics are free dicts. No shipped client (#6742) |
| health | 3 | No input |
| system | 0 HTTP + 1 WS | WebSocket: see BE-D2-04, BE-D2-03 |
| settings | 5 | `extra=forbid`, explicit null rejected; BE-D1-02, BE-D1-04; `scan_folders`, `file_types` and several strings unbounded |
| files | 2 | Count, size and magic bytes bounded. No shipped client (#6742) |
| enhancement | 5 | Bounded; recommendation route client-less (#6741) |
| artwork | 4 | Sound |
| playlists | 10 | Bounded models; BE-D1-03, BE-D1-06 |
| library | 3 | Reset needs confirmation header; sound |
| tracks | 6 | Bounded paging, Literal `order_by`; `search` has no length limit |
| library_scan | 2 | BE-D1-02; `directories` has no length limit |
| fingerprint_status | 2 | Sound |
| metadata | 4 | Bounded, `extra=forbid`, batch at most 1000; sound |
| albums | 5 | Fingerprint `ids` capped at 200 chars; sound |
| artists | 3 | Sound |
| player | 16 | Bounded bodies; BE-D1-01, BE-D8-02 |
| cache_streamlined | 5 | Sound |
| similarity | 4 | Sound |
| similarity_graph | 3 | `k` bounded 1..50; sound |
| fingerprint_queue | 3 | `limit` bounded 1..10000; sound |

## Findings

## HIGH

### BE-D3-02: The level-smoothing ramp applies the previous chunk's boost to the next loud chunk with no peak check
- **Severity**: HIGH
- **Dimension**: Chunked Processing
- **Location**: `auralis-web/backend/core/level_transition.py:148-161` and `:196-205`
- **Status**: Regression of #5558 (incomplete fix: this path was never covered, although the issue's completeness checklist named the ramp-back branch)
- **Description**: `peak_safe_gain_db` caps only the *new* gain against the *current* chunk. Both branches then ramp from `prev_gain`, the boost sized to the previous (quiet) chunk's headroom, over the first 50 ms of the current chunk. When a boosted quiet passage is followed by a loud one, the loud onset gets the full quiet-passage boost.
- **Evidence**:
```python
prev_gain = db_to_amplitude(prev_gain_db)          # e.g. +13.5 dB, safe only for the previous chunk
env = self._gain_envelope(n_samples=len(chunk), prev_gain=prev_gain, new_gain=new_gain, ...)
chunk_adjusted = chunk * (env[:, None] if chunk.ndim == 2 else env)
```
  Run of the real `LevelManager` (loud -10 dB RMS peaking 0.966, quiet -25 dB, then loud again with an onset at 0.966): the quiet chunk gets +13.48 dB; the next chunk's first 50 ms peaks at **4.561** (+13 dBFS), 1338 samples above 1.0. `tests/backend/test_level_boost_respects_peak_5558.py` never feeds a third, loud chunk.
- **Impact**: An audible burst or hard clip at the start of the 10 s segment where a quiet bridge returns to the chorus. float32 is streamed unclamped, on both fresh renders and cache hits. Needs a quiet chunk with headroom followed by a transient inside the first 50 ms.
- **Suggested Fix**: Build the envelope, then limit it by the current chunk's headroom (cap `prev_gain` with `peak_safe_gain_db` over the ramp window), in both branches. Add a loud-quiet-loud test.
- **Audit note**: Re-checked at merge by reading `level_transition.py`: both branches ramp from `prev_gain`, which is never checked against the current chunk, and no later stage in the backend or the audio worklet clamps.

### BE-D6-01: The PyInstaller spec excludes Pillow, so the packaged backend has no `PIL`; thumbnails fail on every request and the artwork pixel-budget guard fails open
- **Severity**: HIGH (raised from MEDIUM at merge: every release build, and the decompression-bomb guard is off)
- **Dimension**: Middleware & Config
- **Location**: `auralis-web/backend/auralis-backend.spec:152-154`; `auralis/utils/artwork_security.py:114,135,200`; `auralis-web/backend/routers/artwork_thumbnails.py:219-223`
- **Status**: NEW
- **Description**: The spec's `excludes` list still names `'PIL'` / `'Pillow'` under "Image processing" (added 2025-12-26 in 844d3cdab as a size optimisation). Pillow has since become a hard runtime dependency (`requirements.txt`, `pillow==13.0.0`) for thumbnails (#4447) and the artwork decompression-bomb guard (#6153). The release workflow installs it and PyInstaller then drops it.
- **Evidence**:
```python
excludes = [ ...
    # Image processing
    'PIL',
    'Pillow',
```
The locally built binary `auralis-web/backend/dist/auralis-backend` (2026-08-09, when `requirements.txt` already pinned `pillow==12.3.0`) was parsed: 3242 PYZ modules and 1969 archive entries, with **0** `PIL` modules and 0 `PIL/` files (numpy, mutagen, routers are present). The exclude lines are unchanged today. The binary was not executed; the runtime behaviour below follows from the code.
- **Impact**: In the packaged app, every `GET /api/albums/{id}/artwork?size=N` raises `ImportError`, logs a full ERROR traceback (`logger.exception`, unthrottled, once per grid tile, into electron-log's 1 MiB file) and serves the full-size original. `bound_artwork_dimensions` catches the `ImportError` in `except Exception` and returns the original bytes, so oversized or decompression-bomb covers are stored and served: #4447 and #6153 are both inert in the shipped product. Tests cannot see it because they run from the venv.
- **Suggested Fix**: Remove `'PIL'`/`'Pillow'` from `excludes`; add a test that no `requirements.txt` import name appears in the spec's excludes (or a post-build smoke import in `build-release.yml`).
- **Audit note**: Re-checked at merge: the spec excludes `PIL`/`Pillow`, `requirements.txt` pins `pillow==13.0.0`, `auralis/utils/artwork_security.py` imports it, and all three release jobs build with this spec. The packaged binary was not run.

### BE-D3-01: Raw ADTS `.aac` chunk geometry comes from ffprobe's bitrate guess, so tracks are cut short or followed by minutes of silence
- **Severity**: HIGH
- **Dimension**: Chunked Processing
- **Location**: `auralis-web/backend/core/chunk_metadata.py:73-87` (`_container_duration_is_unreliable`), `:138-143`
- **Status**: NEW (gap left by the #6448 fix, e9539aec0, which assumed the opposite for `.aac`)
- **Description**: A raw ADTS stream has no duration header. ffprobe estimates it from the bitrate of the first packets. #6448 measures the converted WAV only when libsndfile *opens* the file and `can_seek_natively` rejects it. libsndfile cannot open AAC at all, so the function returns False and `total_duration` / `total_chunks` / `audio_stream_start` / the seek clamp all keep the estimate. `.aac` is a scanned format (`auralis/io/formats.py`).
- **Evidence**: The docstring says: "A file libsndfile cannot open at all (m4a, aac, wma) is not flagged: nothing contradicts ffprobe, and its estimate is sound." Reproduced with ffmpeg-generated ADTS files run through `ChunkedAudioProcessor(preset=None)`, every chunk concatenated:

  | file content | decoded | probed | emitted |
  |---|---|---|---|
  | VBR, 20 s tone then pink noise | 200.04 s | 289.60 s | 275.00 s (7 all-silent chunks) |
  | 192k, 1 s silent lead-in then noise | 181.05 s | 993.94 s | 975.00 s (79 all-silent chunks) |
  | 192k, 150 s noise then 30 s silence | 180.02 s | 151.62 s | 151.62 s (last 28.4 s never sent) |
  | 192k steady tone (control) | 120.02 s | 120.40 s | 120.02 s |

  Larger errors make the file unplayable: a 2394 s estimate for 120 s fails the "severely truncated" check; a 61.7 s estimate for 120 s fails `check_decode_bounds` ("runs past 107s", the #6511 bound); a 7601 s estimate for 182 s fails the 7200 s cap.
  Chunks wholly past EOF take a costly path: `f.seek()` raises `LibsndfileError` (confirmed), `load_chunk_from_file` falls back to `load_audio()` of the whole converted WAV for each such chunk, returns one zero sample, `extract_chunk_segment` pads it to 10 s, and the silence is written to the chunk cache as a real render (`_dsp_fallback` is not set).
- **Impact**: Enhanced and seek streams drop the tail or play long silence and still report `completed`; progress bar and seek range are wrong. Normal mode sizes itself from the converted WAV, so A/B modes disagree. Silent chunks also consume the 512 MB chunk cache. The test material exaggerates bitrate contrast; how far typical music files drift was not measured.
- **Suggested Fix**: Treat ADTS (any source whose ffprobe duration is bitrate-estimated) as unreliable and size it from the converted WAV with `_decoded_duration`. The extreme cases also need the engine-side probe/decode guards (`ffmpeg_decode_bounds.py`, `check_truncation_frames`, the oversize probe) not to trust that estimate.


## MEDIUM

### BE-D2-02: c21f66111 left Backend Tests red on master (9 new failures against an empty baseline)
- **Severity**: MEDIUM
- **Dimension**: WebSocket Streaming
- **Location**: `auralis-web/backend/ws_handlers/playback_control.py:34-56`; `auralis-web/backend/services/playback_service.py:92-96`; tests listed below
- **Status**: NEW
- **Description**: The pause/resume handler signature changed from `(websocket, StreamState)` to `(websocket, WSDeps)` and their gating behaviour was removed, but the tests that call them were not updated. `pytest` job of run 47543955315: "11628 collected, 9 failing (baseline allows 0)".
- **Evidence**:
  - 5 tests in `tests/integration/test_phase4_player_workflow.py` (its harness calls `handle_pause(websocket, stream_state)`), `tests/backend/test_playback_event_ordering_5294.py` and `tests/backend/test_handle_stop_lock_scope_5319.py`: `AttributeError: 'StreamState' object has no attribute 'get_playback_service'`. The last two also assert `pause_event.is_set() is False`, so a signature fix alone will not make them pass.
  - `tests/backend/test_broadcast_timeout_4581.py::...::test_all_three_broadcasting_methods_release_the_lock_first`: "broadcast indent 16 > lock indent 12". This is a false positive of a source-indentation check: the new `if resumed:` nests the call, which is still outside the lock.
  - The ninth is BE-D2-01's contract test.
  - Production passes `WSDeps`, so the AttributeError does not occur in the app.
  - A grep of `tests/` finds no test that gives the handlers a `get_playback_service`, so the new service-backed path appears to have no direct coverage (inferred from the grep).
- **Impact**: The ratchet gate fails on every push touching the backend, so further regressions are hidden among these nine.
- **Suggested Fix**: Update the tests to pass `WSDeps` (with and without a service) and assert the report semantics; make the 4581 check structural (AST: broadcast not inside the `async with`) or route both event names through one method-level helper.
- **Audit note**: Re-checked at merge against the CI log: "9 NEW test failure(s) not in the baseline", 11628 collected. `origin/master` was still at c21f66111 with that run when the report was written.

### BE-D7-01: Chunks a truncated file cannot supply are replaced with silence, cached as real renders, and nothing is reported as failed
- **Severity**: MEDIUM
- **Dimension**: Error Handling & Resilience
- **Location**: `auralis-web/backend/core/chunk_file_loading.py:143-160`, `auralis-web/backend/core/chunk_segment_extraction.py:128-145`, `auralis-web/backend/core/chunk_render.py:140-175`, `auralis-web/backend/core/chunk_render_miss.py:103-116`
- **Status**: NEW (not a regression: the #6444 fix covers only the DSP-pipeline fallback and "empty after context trimming"; #6345/#6427 cover only the last two chunks). Same silence-substitution paths as BE-D3-01, reached by a different trigger (truncated file, not an ADTS bitrate estimate); merge if filing together.
- **Description**: When a file's header declares more audio than it holds (a truncated MP3 or M4A), chunk geometry comes from the declared duration. For a chunk past the real end, the loader returns zeros (one zero frame, or 0.1 s of silence) and `extract_chunk_segment` pads the segment to full length. Neither tells the caller it substituted anything, so `_dsp_fallback` stays `None` and the silent segment is persisted as a mastered chunk. No exception is raised. The comment in `chunk_boundaries.py:56-58` says "the render path marks such a chunk as a fallback so it is not cached as a real render (#6444)", which is not true for these load paths.
- **Evidence**:
  ```python
  # chunk_file_loading.py
  if start_sample >= len(full_audio):
      logger.error(...)
      audio = np.zeros((1, num_ch), dtype=np.float32)      # no marker
  ...
  if len(audio) == 0:
      audio = silence_fallback(sample_rate, num_channels)  # no marker
  # chunk_segment_extraction.py (any chunk but the last two)
  extracted = np.vstack([extracted, padding])              # warning log only
  # chunk_render_miss.py
  chunk_path = "" if fallback is not None else _persist_segment(...)
  ```
  Reproduced (`d7_trunc2.py mp3|m4a`): 60 s file encoded at 192k, first 40% of bytes kept, then `ChunkedAudioProcessor(preset='adaptive').process_chunk(i)` for every chunk. Probed duration 60.0 s, 6 chunks. MP3 decodes 23.98 s (the loader itself logs "File appears truncated (40.0% complete)"); M4A with faststart decodes 23.71 s. Both formats behave alike:

  | chunk | emitted | content | cached |
  |---|---|---|---|
  | 0 | 15 s | audio | yes |
  | 1 | 10 s | audio, then about 1 s of padding | yes |
  | 2 | 10 s | all zeros | yes |
  | 3 | 10 s | all zeros | yes |
  | 4, 5 | 0 samples | none | no |

  For comparison, a truncated FLAC raises "flac decoder lost sync" and the affected chunks fail normally.
- **Impact**: Enhanced playback of such a file plays about 21 s of digital silence after the music stops, and replays serve the same silence from the cache. Inferred from the code, not run over the WebSocket: because no chunk raises, no `audio_stream_error` is sent and the stream ends `reason="completed"`, so the user gets no hint that the file is damaged. The missing audio is lost in the file itself, and the cache key includes the file signature, so replacing the file recovers; hence MEDIUM and not the HIGH given to audible gaps in healthy files.
- **Suggested Fix**: Have the load and extraction steps report that silence was substituted (set `_dsp_fallback`, so the segment is not persisted), and treat a mid-track chunk with no decodable source as end of source or as a chunk failure the client is told about.

### BE-D11-01: Auto-resume after a stream abort discards buffered unplayed audio and jumps playback forward
- **Severity**: MEDIUM
- **Dimension**: Seek & Buffering
- **Location**: `auralis-web/frontend/src/hooks/enhancement/useStreamMessageHandlers.ts:165-186`, `auralis-web/backend/core/stream_enhanced_chunks.py:78-90,201-207`, `auralis-web/backend/core/stream_normal_chunks.py:139-146`
- **Status**: NEW (not reproduced; inferred from reading both sides)
- **Description**: A terminal chunk error (enhanced DSP timeout, normal-path second read timeout) carries `recovery_position` = the start of the failed chunk, which is where *delivery* stopped, not where the listener is. The client treats it as a resume point for playback: it disposes the PCM buffer and engine, then re-issues the play command with `start_position = recovery_position`. Delivery runs ahead of the playhead, so everything delivered but not yet heard is dropped.
- **Evidence**:
```ts
cleanupStreaming();   // disposes pcmBufferRef and playbackEngineRef (streamingCoreLifecycle.ts:69-75)
...
const reissued = reissueActiveStreamAs(reissueType, {}, recoveryPosition);
```
```python
recovery_position=self.recovery_position(chunk_idx),   # emitted start of the FAILED chunk
```
- **Impact**: Flow control pauses delivery only above 75% of a ring buffer of up to 100 MB (`audioChunkIngest.ts:30`, `pcmRingOps.ts:12,25-36`), so the lead can be a few minutes at 44.1 kHz stereo. Example: chunk 20 times out (emitted start 205 s) while the playhead is near 60 s, and playback jumps to 205 s, silently skipping about 145 s that had already arrived intact. No loss when the failure is close to the playhead (early chunk, or right after a seek). Related but not covering this: #4655 (added auto-resume), #5867 (`continues` flag), #5862 (replay of buffered audio on re-issue), all closed; BE-D3-03 is about which chunk the normal abort names.
- **Suggested Fix**: On an error with `recovery_position`, keep the engine and buffer playing and append the resumed stream after the buffered audio (it starts exactly where the buffer ends); tear down only when nothing is buffered.
- **Audit note**: Re-checked at merge: `handleStreamError` calls `cleanupStreaming()` before re-issuing from `recovery_position`. The size of the jump was not measured in a running app.

### BE-D5-01: A field emptied in the metadata editor is never cleared, and Save still reports success
- **Severity**: MEDIUM
- **Dimension**: Schema Consistency
- **Location**: `auralis-web/backend/routers/metadata_tracks.py:156-160`; `auralis-web/backend/routers/metadata_batch.py:71-74`; `auralis-web/backend/routers/metadata_models.py:20-40`; `auralis-web/frontend/src/components/library/EditMetadataDialog/useMetadataForm.ts:140-173`
- **Status**: NEW (checked issues.json and prior audit reports; #5506, #5953, #6110 and #6333 are different defects)
- **Description**: The two sides disagree on how to say "remove this tag". The writers treat `None` or `''` as removal (`auralis/library/metadata_editor/writers.py:117,172,199,260,282`). The dialog drops every `''` value before the PUT, and the router drops every `None`. So no clear request from the app ever reaches a writer. For the integer fields (`year`, `track`, `disc`, `bpm`) there is no spelling at all: `''` is a 422 and `null` is filtered out. The repository also skips `None` (`track_repository_mutation.py:32`).
- **Evidence**:
```ts
// useMetadataForm.ts:142
if (value !== undefined && value !== '') {
```
```python
# metadata_tracks.py:157
metadata_updates = {k: v for k, v in request.model_dump().items() if v is not None}
```
Model behaviour reproduced ((temporary script)): `year=""` raises ValidationError; `{"title":"T","year":null,"comment":null}` reduces to `{"title":"T"}`; `comment=""` is accepted. The dialog side is from reading the code, not driven in a browser.
- **Impact**: A user deletes a wrong comment, genre, composer or year and presses Save. The other fields are re-sent, so the request succeeds and the dialog shows success, but the old value stays in the file and the library. If the emptied field was the only one, the dialog says "No changes to save".
- **Suggested Fix**: Send `null` for a field that loaded non-empty and is now empty, use `exclude_unset` instead of dropping `None` in both routes, and let the repository write the cleared nullable columns (reject clearing `title`, which is NOT NULL).
- **Audit note**: Re-checked at merge: the dialog skips empty strings and the router drops `None`.

### BE-D8-01: Abandoned stream inits keep whole-track analyses on the 8-worker default executor, so every other to_thread call can queue behind them
- **Severity**: MEDIUM
- **Dimension**: Performance and Resource Management
- **Location**: `auralis-web/backend/core/stream_enhanced_lifecycle.py:100-111` (also `:134-142`), `auralis-web/backend/core/chunk_processor_init.py:149-165`, `auralis/analysis/fingerprint/windowed_compute.py:124-126`, `auralis-web/backend/core/executors.py:101-107`
- **Status**: NEW
- **Description**: The enhanced stream builds `ChunkedAudioProcessor` with `asyncio.to_thread`, which runs on the loop's default executor (the 8-worker, DB-sized IO pool). For a track with no stored fingerprint the constructor runs Tier-3: a whole-track decode and analysis. When the user skips, the coroutine is cancelled and the stream permit is released, but the thread keeps going. The cancel event is only consulted while waiting for the analysis gate (`should_stop`); once admitted, `load_track_audio` and `analyzer.analyze` run to completion. The gate admits 40 minutes of audio, about ten 4-minute tracks, which is more than the pool has workers. Nothing else bounds the number of abandoned inits (the stream semaphore is already released). The "per-stream setup belongs on the DB-sized pool" rationale in `executors.py` lists lookups, path checks, conversion and existence checks, not a whole-track analysis.
- **Evidence**:
  ```python
  # stream_enhanced_lifecycle.py
  stream.processor = await asyncio.wait_for(
      asyncio.to_thread(init_handoff.build, controller.chunked_processor_class, ...),
      timeout=_asc.PROCESSOR_INIT_TIMEOUT,
  )
  # windowed_compute.py (c21f66111)
  with analysis_budget.reserve(span_s / 60.0, interactive=interactive, should_stop=should_stop):
      audio, sr, probe_audios = load_track_audio(audio_path, audio, sr, total_s=total_s)
      fingerprint = analyzer.analyze(audio, sr)
  ```
  Reproduced with (temporary script) (real `run_enhanced_stream`, `AudioStreamController` and executors; the processor and track lookup are stubs, and the stub blocks to stand for an admitted analysis):
  ```
  streams cancelled: 8 init threads still running: 8
  free stream permits: 10
  unrelated to_thread call: still queued after 2.0 s
  ```
- **Impact**: Skipping quickly through 8 different unfingerprinted tracks (freshly scanned library, before the background queue reaches them) fills the pool. Repository-backed REST requests, the next stream's track lookup, queue edits and other `to_thread` work then wait until an analysis finishes, and the 90 s init timeout also counts that queueing. Inferred, not reproduced: if a replaced stream was already streaming, its `finally` awaits `to_thread(stream.processor.close)`, which queues on the same pool; `_cancel_prior_task` awaits it inside the sequential `/ws` receive loop, so pause/stop/pong on that socket stall too. The window is short on a fast machine (a synthetic 4-minute stereo track analysed in about 2 s on a 32-core box) and wider on 2-4 cores, long tracks or slow storage. Very long tracks fill less of the pool, because the gate admits fewer of them and gate waiters do honour the cancel.
- **Related**: #6336 (closed) covers the gate wait only; #6504 (closed; and 1cb5718b5 after the audit HEAD) shares analysis of the same file, not of different files; #6430 (closed) returns the lease but does not free the thread earlier.
- **Suggested Fix**: Run processor construction (or at least its Tier-3 step) on a small dedicated executor, as was done for the job DSP calls, so abandoned analyses cannot occupy the DB-sized pool. Also re-check the cancel event after admission, before decoding.

### BE-D8-02: Bulk queue add looks tracks up one at a time although get_by_ids exists
- **Severity**: MEDIUM (also found as LOW by Route Handlers)
- **Dimension**: Performance and Resource Management
- **Location**: `auralis-web/backend/services/queue_edit_mixin.py:130-140`
- **Status**: NEW
- **Description**: `add_tracks_to_queue` (`POST /api/player/queue/add-tracks`, added for #5651) calls `get_by_id` once per requested ID, each opening its own session and eager-loading relationships. The sibling set-queue path in `queue_set_mixin.py:104-110` uses the batched `get_by_ids`. The request accepts up to 50,000 IDs (`MAX_TRACK_ID_LIST`). Same pattern as the metadata-batch N+1 fixed in #3857.
- **Evidence**:
  ```python
  def resolve() -> list[dict[str, Any]]:
      found = []
      for track_id in track_ids:
          track = tracks_db.get_by_id(track_id)
          if track:
              found.append({'id': track.id, 'filepath': track.filepath})
      return found

  track_infos = await asyncio.to_thread(resolve)
  ```
  Measured with (temporary script) on a temporary 2,000-track library:
  ```
  get_by_id x2000 (add_tracks_to_queue): 6000 statements, 1.38s
  get_by_ids(2000)       (set_queue): 12 statements, 0.05s
  ```
- **Impact**: "Add artist to queue" and bulk-select "Add to queue" take time linear in the selection (about 28 times slower than the batched read) and hold one of the 8 default-executor workers and a DB connection session by session for that time. Extrapolated, not measured: near the 50,000 cap it would take roughly 35 s, past the frontend's 30 s request timeout, while the server still appends the tracks afterwards.
- **Suggested Fix**: Resolve with `get_by_ids(track_ids)` and rebuild the list in request order (keeping duplicates), skipping missing IDs, as `queue_set_mixin.py` does.
- **Audit note**: Same defect as BE-D1-05 (merged).


## LOW

### BE-D1-01: POST /api/player/load decodes twice, counts two plays and appends to the queue
- **Severity**: LOW
- **Dimension**: Route Handler Correctness
- **Location**: `auralis-web/backend/routers/player_playback.py:106-129`; `auralis/player/player_queue_navigation_mixin.py:223-253`; `auralis/player/integration_library.py:68`
- **Status**: NEW
- **Description**: The handler calls `add_to_queue(track_info)` and then `load_track_from_library(track_id)`. When the player has nothing loaded, `add_to_queue` already calls `load_track_from_library`, so the track is decoded twice and `record_play` runs twice. Every call also appends a queue entry, even if the load then returns 400. That edit is not mirrored into PlayerStateManager and sends no `queue_changed` (only `track_loaded`), unlike the queue routes (#5460).
- **Evidence**:
  ```python
  await asyncio.to_thread(audio_player.add_to_queue, track_info)
  success = await asyncio.to_thread(
      audio_player.load_track_from_library, request.track_id
  )
  ```
  Reproduced by calling the handler with a real AudioPlayer: after load #1, decodes=2, play_count=2, queue_len=1. After load #2 of the same track, decodes=3, play_count=3, queue_len=2, current_index=0.
- **Impact**: Inflated play counts, a wasted full decode, and an engine queue that grows with duplicates. No shipped client calls the route (`ENDPOINTS.PLAYER_LOAD`, `auralis-web/frontend/src/config/api.ts:127`, has no reference), so only direct API callers are affected. The queue pointer not following the load is related to open #5937.
- **Suggested Fix**: Load once, and do not append as a side effect (or select/append through the queue service so the state mirror and broadcast happen). Alternatively delete the route as part of #6742.

### BE-D1-02: Scan-folder validation and allowlist updates still run on the event loop
- **Severity**: LOW
- **Dimension**: Route Handler Correctness
- **Location**: `auralis-web/backend/routers/settings.py:70,115,139,166,174`; `auralis-web/backend/schemas/library.py:20-34`
- **Status**: NEW (sibling of closed #5972 / #6494, whose fixes are present)
- **Description**: `PUT /api/settings`, `POST /api/settings/scan-folders` and the delete/revoke path call `validate_directory_list`, `validate_user_chosen_directory`, `register_allowed_directory` and `unregister_allowed_directory` directly in coroutines. These do `Path.resolve(strict=True)` plus directory checks. `LibraryScanRequest` validates in a `field_validator`, which FastAPI also runs on the loop. `directories` has no `max_length`. The structural guard `tests/backend/test_route_path_validation_off_loop_5972.py` flags only direct `Path`/`os`/`shutil` calls (and `validate_file_path` in routers), so these wrappers pass it.
- **Evidence**:
  ```python
  payload['scan_folders'] = validate_directory_list(payload['scan_folders'])   # settings.py:115
  validated = validate_user_chosen_directory(body.folder.strip())              # settings.py:166
  ```
  Reproduced for the model validator: spying on `validate_directory_list` during a request showed a running event loop in the calling thread. The settings handlers were confirmed by reading.
- **Impact**: On a spun-down disk or a slow or stale network mount, adding, saving or scanning a folder stalls every request and the audio WebSocket until the filesystem answers (stall inferred, not timed). Only user-initiated actions trigger it.
- **Suggested Fix**: Wrap these calls in `asyncio.to_thread`, move the directory validation out of the Pydantic validator into the handler, bound `directories`, and add the wrapper names to the structural test.

### BE-D1-03: Single add and reorder playlist routes answer 400 (or 200) for a missing playlist
- **Severity**: LOW
- **Dimension**: Route Handler Correctness
- **Location**: `auralis-web/backend/routers/playlists_tracks.py:95-102,141-145`; `auralis/library/repositories/playlist_ordering_mixin.py:140-141`
- **Status**: NEW
- **Description**: The sibling playlist routes answer 404 for a missing playlist. `POST /{id}/tracks/add` maps every False to 400, although `add_track` returns False only on a lookup miss (missing playlist or track). `PUT /{id}/tracks/reorder` maps a missing playlist to "index out of range", and when `from_index == to_index` the repository returns True before touching the database, so a missing playlist gets 200. The add docstring says "400 ... (e.g. duplicate)", but a duplicate returns 200.
- **Evidence** (reproduced):
  ```
  add missing playlist      -> 400 "Track was not added to playlist"
  add missing track         -> 400 "Track was not added to playlist"
  batch add missing playlist-> 404 "Playlist not found"
  reorder missing playlist  -> 400 "... index out of range for this playlist"
  reorder (3,3) missing     -> 200 "Playlist reordered"
  add duplicate             -> 200
  ```
- **Impact**: Drag-and-drop (`auralis-web/frontend/src/hooks/app/useAppDragDrop.ts:121,148`) shows a misleading error when the playlist or track was removed meanwhile; the status contract is inconsistent.
- **Suggested Fix**: Check existence and raise `NotFoundError` for the missing playlist or track, keep 400 for bad indices, and correct the docstring.

### BE-D1-04: PUT /api/settings with a sample_rate or cache_size above int64 returns 404 "Resource not found"
- **Severity**: LOW
- **Dimension**: Route Handler Correctness
- **Location**: `auralis-web/backend/routers/settings_models.py:63,79`; `auralis-web/backend/routers/errors.py:141-145`
- **Status**: NEW (sibling of closed #6162)
- **Description**: `sample_rate` has only `gt=0` and `cache_size` only `ge=0`. A value of 2**63 reaches SQLite, raises `OverflowError`, and the shared handler, written for out-of-range ids, turns it into 404. A value of 2**63-1 is accepted and stored.
- **Evidence** (reproduced):
  ```
  PUT {"sample_rate": 9223372036854775808} -> 404 {"detail":"Resource not found"}
  PUT {"cache_size": 9223372036854775808}  -> 404 {"detail":"Resource not found"}
  PUT {"sample_rate": 9223372036854775807} -> 200
  ```
- **Impact**: Wrong status for invalid input and nonsensical values persisted. The UI offers fixed choices for sample rate, so this needs a direct API call.
- **Suggested Fix**: Add realistic upper bounds (`le=`) to both fields so they 422.
- **Audit note**: Same defect as BE-D5-05 (merged).

### BE-D1-06: A repeated DELETE /api/playlists/{id} still returns 404 although the code says it does not
- **Severity**: LOW
- **Dimension**: Route Handler Correctness
- **Location**: `auralis-web/backend/routers/playlists_crud.py:202-211`; `tests/backend/test_main_api.py:1437-1451`
- **Status**: Regression of #4734 (more precisely, that acceptance criterion was never met)
- **Description**: #4734 required a second DELETE of an already-deleted playlist to return 2xx. The handler looks the row up first and raises 404 when it is gone, which is exactly the sequential repeat. The test covers only a concurrent race, by mocking `get_by_id` as `[Mock(), None]`. The issue's other criterion (never-existed ids still 404) cannot be met together with this one without tombstones.
- **Evidence** (reproduced): `delete #1 -> 200`, `delete #2 -> 404 "Playlist not found"`.
  ```python
  # successful delete should NOT 404 (#4734, ...
  playlist = await asyncio.to_thread(repos.playlists.get_by_id, playlist_id)
  if playlist is None:
      raise NotFoundError("Playlist")
  ```
- **Impact**: Little user effect; a retried delete reports an error, and the comment and test claim a guarantee that does not exist.
- **Suggested Fix**: Decide the contract: either keep 404 and correct the comment and test name, or return 200 for any absent playlist.

### BE-D2-01: `playback_resumed` is broadcast but is not part of the typed broadcast contract
- **Severity**: LOW (lowered from MEDIUM at merge: no runtime effect; its failing guard test is counted under BE-D2-02)
- **Dimension**: WebSocket Streaming
- **Location**: `auralis-web/backend/services/playback_service.py:92-96`; `auralis-web/backend/websocket/outbound_messages.py:56-82`; `auralis-web/backend/websocket/outbound/player.py:54-66`
- **Status**: NEW (introduced by c21f66111)
- **Description**: `play(resumed=True)` calls `broadcast_typed(..., "playback_resumed", payload)`. `BroadcastMessageType` has no such literal, there is no overload for it and no `PlaybackResumedPayload`. The same function's other branch fails to type-check too, because `payload` is inferred as `dict[str, object]` once it is built outside the call.
- **Evidence**: `mypy auralis-web/backend/services/playback_service.py --ignore-missing-imports` reports two errors:
  ```
  playback_service.py:94: error: No overload variant of "broadcast_typed" matches argument types "BroadcastManager", "str", "dict[str, object]"  [call-overload]
  playback_service.py:96: error: No overload variant of "broadcast_typed" matches ... [call-overload]
  ```
  CI: `test_ws_typed_broadcast_contract_5293::test_production_emitters_use_literal_discriminators` fails on `playback_service.py:94` (also reproduced locally with d2_ast_check.py).
- **Impact**: At runtime the frame is sent correctly (the Literal is not enforced). The compile-time wire contract from #5293 is broken, its guard test fails, and the backend type check is no longer clean for this strict-mode (`services.*`) module.
- **Suggested Fix**: Add `PlaybackResumedPayload`, the `"playback_resumed"` literal and its overload, and pass an inline dict literal (or annotate each payload) at both call sites. Keep the discriminator a string constant, which the 5293 test requires.
- **Audit note**: Same defect as BE-D5-02 (merged). That report adds that CI runs no mypy and that the `WEBSOCKET_API.md` table rows are stale.

### BE-D2-03: The pause gate is now dead code and WEBSOCKET_API.md still says `pause` holds chunk delivery
- **Severity**: LOW
- **Dimension**: WebSocket Streaming
- **Location**: `auralis-web/backend/core/stream_gates.py:67-98`; `auralis-web/backend/ws_handlers/stream_cancel.py:30-45,67`; `auralis-web/backend/ws_handlers/context.py:41`; `auralis-web/backend/WEBSOCKET_API.md:165-177,206-207`
- **Status**: NEW (introduced by c21f66111)
- **Description**: Nothing clears a pause event any more. `stream_pause_events` / `StreamState.pause_events` are created set, never cleared and popped, so `await pause_evt.wait()` in `wait_for_stream_gates` can never block. The docstrings still describe a live user-initiated pause gate resumed by `handle_resume`. The wire contract document says `pause` "holds chunk delivery", `resume` "releases it", both reply to the sender only "(not broadcast)", and no registered route calls `PlaybackService.pause()`; all of that is now false.
- **Evidence**: `grep -rn "pause_evt\|pause_event" auralis-web/backend` finds only `.set()`, registration, pop and the one `.wait()`. WEBSOCKET_API.md:171 `| pause | holds chunk delivery | playback_paused |`.
- **Impact**: A client written to the document that sends `pause` keeps receiving audio until its own buffer handling sends `buffer_full`. Maintainers are misled about a gate that cannot close.
- **Suggested Fix**: Delete the pause-event registry and gate (leaving the flow gate), and rewrite the `pause` / `resume` section and the server-message row to describe reports that are broadcast to all clients.

### BE-D2-04: A frame with a very long integer escapes validation and drops the whole connection
- **Severity**: LOW
- **Dimension**: WebSocket Streaming
- **Location**: `auralis-web/backend/websocket/message_validation.py:90-96`; `auralis-web/backend/routers/system.py:123`
- **Status**: NEW (sibling of #6505, whose fix is present but only covers integers that parse)
- **Description**: `json.loads` raises a plain `ValueError` (not `JSONDecodeError`) for an integer over 4300 digits. Only `(JSONDecodeError, RecursionError)` is caught, and `validate_and_parse_message` is called outside the per-message `try`, so the exception reaches the endpoint's outer `except Exception` and tears the connection down.
- **Evidence**: Reproduced with d2_bigint.py, a 5 KB frame (well under the 64 KB cap): `ESCAPED: ValueError Exceeds the limit (4300 digits) for integer string conversion`. The teardown that follows is read from the code, not reproduced over a socket.
- **Impact**: The sender gets no typed error, its active stream is cancelled and the socket closes. Only a malformed or hostile local client produces this; it affects only its own connection.
- **Suggested Fix**: Catch `ValueError` (it covers `JSONDecodeError`) around `json.loads` and answer `invalid_json`.

### BE-D3-03: After a normal-stream read-timeout abort, auto-resume skips the first failed chunk
- **Severity**: LOW
- **Dimension**: Chunked Processing
- **Location**: `auralis-web/backend/core/stream_normal_chunks.py:137-146`
- **Status**: NEW
- **Description**: The abort needs two consecutive read timeouts. The first is sent with `continues`, so the client ignores its `recovery_position`. The second ends the stream with `recovery_position = chunk_idx * chunk_duration`, which is the second failed chunk. The client auto-resumes from there, and the first failed chunk is never delivered. Confirmed by reading backend and `useStreamMessageHandlers.ts`; not reproduced.
- **Evidence**:
```python
recovery_position=chunk_idx * self.chunk_duration,
stream_continues=not aborting,
```
- **Impact**: 15 s of the track silently missing after a storage stall that recovers.
- **Suggested Fix**: Remember the first chunk of the timeout run and report its position (via `self.recovery_position`, which also keeps the seek target for the start chunk).

### BE-D3-04: A skipped failed chunk shortens the PCM timeline, so the client position lags for the rest of the track
- **Severity**: LOW
- **Dimension**: Chunked Processing
- **Location**: `auralis-web/backend/core/stream_enhanced_chunks.py:170-184`, `auralis-web/backend/core/stream_normal_chunks.py:137-149`
- **Status**: NEW (side effect of the deliberate #3190 / #5867 skip-and-continue)
- **Description**: Nothing is sent in place of a failed chunk and the client is told only `continues`. `PlaybackPositionTracker` computes position as `seekOffset + samplesPlayed / sampleRate`, so each skipped chunk leaves the displayed position, seek base and reconnect-resume point 10 to 15 s behind the audio. Inferred from both code paths; not reproduced in a browser.
- **Evidence**: `result.failed_chunks.append(chunk_idx); return True` with no samples sent.
- **Impact**: Wrong progress bar, and a pause/reconnect resumes earlier than where playback was. Only after a chunk failure.
- **Suggested Fix**: Send silence of the chunk's emitted length (`emitted_chunk_length`), or tell the client the skipped duration so it can advance its offset.

### BE-D4-01: `/api/processing/parameters` still returns placeholders during normal fingerprinted playback
- **Severity**: LOW (the route has no client in the shipped app, see #6742)
- **Dimension**: Processing Engine
- **Location**: `auralis-web/backend/routers/processing_parameters.py:146-155`, `auralis/core/processing/continuous_mode.py:135-140`, `auralis/core/processing/mode_dispatch.py:61-65`
- **Status**: NEW (the fix for CLOSED #6468 is incomplete)
- **Description**: A stream whose track has a fingerprint installs fixed mastering targets on its HybridProcessor. `ContinuousMode` then takes the fixed-params path, which sets only `last_parameters`; `last_coordinates` stays `None` (the comment says it "remains from the first extraction", but a leased processor never ran one, and `reset_for_new_input()` clears it on warm re-lease). The route returns the defaults whenever `coords is None`, discarding the real `parameters` it was given. Real values appear only when whole-track analysis failed and each chunk is analysed on its own.
- **Evidence**:
```python
# continuous_mode.py
if fixed_params is not None:
    params = convert_targets_to_parameters(fixed_params)
    self.last_parameters = params          # coordinates never set
    return params
# processing_parameters.py
if coords is None or params is None:
    return dict(_DEFAULT_PARAMETERS)       # is_default: True
```
Reproduced ((temporary script)): factory lease with targets, `process()`, `store_processor_profile()`, then the handler. Stored profile `{'fingerprint': None, 'coordinates': None, 'parameters': ProcessingParameters}`; response `{'is_default': True, 'target_lufs': -14.0, ...}`.
- **Impact**: The endpoint reports "no data yet" for essentially every normally mastered track. `tests/backend/test_last_content_profile_lock.py::TestEndToEndWriteSite` passes because it asserts only that a profile was stored, not what the route returns for it.
- **Suggested Fix**: Return the measured `parameters` when coordinates are absent (derive coordinates from the processor's targets/fingerprint, or make them optional), and assert `is_default is False` end to end. Or fold into the keep-or-delete decision of #6742.

### BE-D4-02: A proactive buffer cancelled during processor construction never closes the processor
- **Severity**: LOW (small per occurrence; at most one retained HybridProcessor per track id)
- **Dimension**: Processing Engine
- **Location**: `auralis-web/backend/core/proactive_buffer.py:80-122`
- **Status**: NEW (sibling site missed by CLOSED #6430)
- **Description**: `_buffer_one_preset` awaits `asyncio.to_thread(ChunkedAudioProcessor, ...)` directly. The stream's teardown cancels this task. If that lands during construction, the thread finishes and takes a HybridProcessor lease, but `processor` is still `None` in the `finally`, so nothing calls `close()`. This is the case `ProcessorInitHandoff` handles for the stream paths. The `cancel_event` does not help: the constructor does not close itself when it is set.
- **Evidence**:
```python
processor = None
try:
    processor = await asyncio.to_thread(ChunkedAudioProcessor, ..., cancel_event=cancel_event, ...)
    ...
finally:
    if processor is not None and hasattr(processor, "close"):   # None after a cancel mid-construction
```
Reproduced ((temporary script)): 6 buffer tasks cancelled 5 ms after start; the PROACTIVE_BUFFER factory still held an un-returned lease for track 1 in `_active_processors` (the other cancels landed after construction). About 170 KB of traced allocations per retained processor.
- **Impact**: Skipping or stopping within the construction window pins that HybridProcessor in `_active_processors` until a later lease for the same track overwrites it or the caches are cleared. Inferred, not reproduced: for a header-less VBR / joined MP3 the constructor also takes a converted-WAV hold, which is then never released, so a full-track float32 WAV stays in the temp root (often tmpfs) for the life of the process. `core/streamlined_processor_cache.py::get_or_build_processor` has the same shape, but that worker is inert today (#5959).
- **Suggested Fix**: Build through `ProcessorInitHandoff` and call `abandon()` when the await is cancelled or fails.

### BE-D4-03: A failed `ChunkedAudioProcessor.__init__` keeps its converted-WAV hold forever
- **Severity**: LOW (needs two uncommon conditions together)
- **Dimension**: Processing Engine
- **Location**: `auralis-web/backend/core/chunked_processor.py:98-141`, `auralis-web/backend/core/chunk_metadata.py:139-140`
- **Status**: NEW
- **Description**: For a file whose container duration is untrustworthy, `_load_metadata()` calls `source.resolve()`, which converts the track and takes a refcounted hold in `converted_wavs`. If a later step of `__init__` raises (for example `FingerprintUnavailable`, which #6492 lets propagate, or HybridProcessor construction), nothing calls `self._source.close()`. The caller never receives the object, and `ProcessorInitHandoff` has nothing to close because `_built` is still unset.
- **Evidence**: no `try` around lines 105-141. Reproduced with the probes patched to stand in for such an MP3 and init forced to raise ((temporary script)): after the failure and `release_idle()`, the registry still reports `refs=1` and the WAV exists.
- **Impact**: A full-track temp WAV that no eviction can reclaim until the process exits (the startup sweep removes it later).
- **Suggested Fix**: Wrap the rest of `__init__` after `SeekableSource` creation in `try/except BaseException: self.close(); raise` (guarding attributes not yet set).

### BE-D5-03: Similar-track results carry only the first artist
- **Severity**: LOW
- **Dimension**: Schema Consistency
- **Location**: `auralis-web/backend/routers/similarity_query.py:116`; `auralis-web/backend/routers/similarity_models.py:32-42`
- **Status**: NEW (missed sibling of closed #6508; #6722 does not list it)
- **Description**: #6508 made the queue, player, WebSocket and fingerprint payloads send `artists: list[str]`, with `artist` holding all names joined by ", ". `SimilarTrack` still has only `artist` and fills it with the first one.
- **Evidence**:
```python
r.artist = t.artists[0].name if t.artists else None
```
- **Impact**: A multi-artist track shows one artist in the similar-tracks list and all of them elsewhere. Which artist is "first" is also arbitrary order (see #6714). Inferred from code.
- **Suggested Fix**: Add `artists: list[str]` to `SimilarTrack` and build `artist` the same way as the other payloads.

### BE-D5-04: Schema docstrings and comments name contracts that no longer exist
- **Severity**: LOW
- **Dimension**: Schema Consistency
- **Location**: `auralis-web/backend/schemas/mastering.py:24-31`; `auralis-web/backend/services/queue_enrichment.py:144-156`; `auralis-web/backend/cache/status_mixin.py:78-79`
- **Status**: NEW (same class as closed #6484, different sites)
- **Description**: (a) `MasteringRecommendationResponse` says it mirrors the frontend type of the same name in `api.ts` and matches the WS broadcast; the type is not in the frontend and the broadcast was removed (#6579). (b) `resolve_repeat_mode` says `QueueInfoResponse` sets `extra='allow'`; `routers/player_models.py:178` sets `extra='ignore'`. (c) The `tracks_cached` comment says `standardizedAPIClient.ts` and `types/api.ts` read it; neither does.
- **Evidence**: grep of `auralis-web/frontend/src` for `MasteringRecommendationResponse` and `standardizedAPIClient` returns nothing.
- **Impact**: Maintainers are misled about which consumers constrain these shapes and whether stray keys are filtered.
- **Suggested Fix**: Correct or delete the three passages.

### BE-D6-02: A second backend overwrites the live owner's chunk-cache marker, so the next start wipes the running instance's cache
- **Severity**: LOW
- **Dimension**: Middleware & Config
- **Location**: `auralis-web/backend/config/startup/tempfiles.py:143-178`
- **Status**: NEW (incomplete fix of #4713)
- **Description**: `claim_chunk_cache` correctly skips the wipe when the marker names a live foreign PID, but then writes its own PID over it anyway ("Always (re)claims the marker"). The original owner's claim is lost. Once the second instance exits, the third start sees a dead PID and wipes `auralis_chunks` although the first instance is still running.
- **Evidence**: reproduced with a scratch TMPDIR:
```
A pid 2969968 alive
B may_wipe, pid: False 2969969 | marker now 2969969
A still alive: True | C may_wipe: True
```
```python
        if other_pid != os.getpid() and pid_is_alive(other_pid):
            may_wipe = False
    try:
        ...
        write_owned_marker(owner_marker, str(os.getpid()))   # also when may_wipe is False
```
- **Impact**: The exact #4713 scenario with one restart added: packaged app open, developer starts `main.py --dev` on another port, restarts it, and the live app's cached chunks are removed mid-playback. A failed second launch (BE-D6-07) leaves the same stale marker.
- **Suggested Fix**: Do not write the marker when a live foreign owner was found (or keep a list of owner PIDs and wipe only when all are dead).

### BE-D6-03: Shutdown budgets add up to more than Electron's kill grace, so SIGKILL can land before the reserved WAL checkpoint
- **Severity**: LOW
- **Dimension**: Middleware & Config (startup/shutdown)
- **Location**: `auralis-web/backend/main.py:126`; `auralis-web/backend/config/limits.py:282-300`; `desktop/main.js:15`; `auralis-web/backend/config/background_workers.py:45`; `auralis-web/backend/CONFIG.md` ("Shutdown budget")
- **Status**: NEW (gap left by #5992 / #6233)
- **Description**: On quit, uvicorn first drains for up to `timeout_graceful_shutdown` = 10 s, then the lifespan stop steps get `SHUTDOWN_TOTAL_TIMEOUT_S` = 30 s, and only then does the database checkpoint run. That is already 40 s before the checkpoint starts, equal to `BACKEND_KILL_GRACE_MS` = 40000. `parent_lifeline.HARD_EXIT_AFTER_S` correctly computes 50 s; `limits.py` and CONFIG.md still say the worst case is 35 s (omitting both the drain and the total deadline). Separately, `fingerprint_queue.stop(timeout=30.0)` equals the whole 30 s total, so one long in-flight analysis (workers join without checking `should_stop` mid-track, `fingerprint_track_runner.py`) uses up the deadline and every later stop step (processing engine, caches, converted-WAV cleanup) is abandoned.
- **Evidence**: `timeout_graceful_shutdown=int(SHUTDOWN_STEP_TIMEOUT_S)`; `const BACKEND_KILL_GRACE_MS = 40000;`; CONFIG.md "Worst-case teardown is ... (35 s at the defaults)". Derived from the code, not reproduced.
- **Impact**: Quitting while a request is still running (e.g. a manual library scan) and fingerprinting is busy can SIGKILL the backend before `LibraryDatabase.shutdown()`. SQLite WAL recovers, so no data loss is expected; temp WAVs are left behind and the documented guarantee does not hold. Related, desktop side: on Windows `terminateBackend` uses `taskkill /F`, so the lifespan shutdown never runs on a normal quit.
- **Suggested Fix**: Raise the Electron grace above drain + total + checkpoint (or lower the backend budgets), give the fingerprint stop a share smaller than the total, correct the comments, and pin the inequality in a test.

### BE-D6-04: The `/api/processing` rate limit covers job-status polling and download, so a client that polls progress is locked out after 10 requests
- **Severity**: LOW
- **Dimension**: Middleware & Config (rate limiting)
- **Location**: `auralis-web/backend/config/middleware/rate_limit.py:59`; `auralis-web/backend/config/limits.py:206-207`
- **Status**: NEW (same class as #5911, which split only scan/status)
- **Description**: The `"/api/processing": (10, 60)` rule was meant for expensive submissions but matches every method under the prefix. All GETs share one bucket per client: `job/{id}` (the only progress channel since #5774/#5525), `job/{id}/download`, `jobs`, `queue/status`, `presets`, `parameters`. POST `cancel` also shares the bucket with `process`.
- **Evidence**: reproduced with the middleware on a stub app: `poll codes: [200 x10, 429, 429, 429, 429]`, then `download after polling: 429`.
- **Impact**: An API client polling every 2 s is blocked after 20 s for the rest of the minute and cannot download a finished result; after 10 submissions it also cannot cancel. No in-repo frontend consumer exists (see #6742).
- **Suggested Fix**: Limit only the two submit routes (`/api/processing/process`, `/api/processing/upload-and-process`), or give status/download their own longer-prefix or method-specific budget.

### BE-D6-05: The startup-failure traceback is escaped onto one line and cut at 500 characters
- **Severity**: LOW
- **Dimension**: Middleware & Config (logging)
- **Location**: `auralis-web/backend/config/startup/__init__.py:121-124`; `auralis/utils/logging.py` (`_sanitizing_log_record_factory`)
- **Status**: NEW (same symptom as #6161, at a site that bypasses the formatter)
- **Description**: The handler for a failed Auralis init interpolates `traceback.format_exc()` into the message. The sanitizing record factory treats the whole message as untrusted: newlines become `\x0a` and anything past 500 characters is dropped. `exc_info=True` would go through `SanitizingFormatter` and survive.
- **Evidence**: `logger.error(f"Traceback:\n{traceback.format_exc()}")`. Reproduced by opening a corrupt scratch `library.db`: a 654-character, 10-line traceback was written as one line ending `... database.py", line 84, in __init__\x0a    r…`.
- **Impact**: This is the one diagnostic for the "The backend could not initialize" dialog; the innermost frames and chained causes (the part that identifies the fault) are lost from electron-log. Real tracebacks (SQLAlchemy, migrations) are far longer than 654 characters.
- **Suggested Fix**: `logger.error("Failed to initialize Auralis components", exc_info=True)` and drop the manual formatting.

### BE-D6-06: Eight PyInstaller `hiddenimports` still name modules that moved into packages
- **Severity**: LOW
- **Dimension**: Middleware & Config (packaging config)
- **Location**: `auralis-web/backend/auralis-backend.spec:52-62`
- **Status**: NEW (residue of #5816, which removed only the five deleted modules)
- **Description**: `audio_stream_controller`, `chunked_processor`, `processing_engine`, `processing_api`, `fingerprint_generator`, `proactive_buffer`, `streamlined_worker`, `state_manager` have no top-level module under `auralis-web/backend/` any more (they live in `core/`, `routers/`, `analysis/`).
- **Evidence**: an existence check of each name as `<name>.py` or `<name>/` in the backend directory returns missing for all eight listed above.
- **Impact**: No runtime failure (the real modules are found by static analysis), only "Hidden import not found" noise that hides real packaging warnings such as BE-D6-01.
- **Suggested Fix**: Delete the entries and add a test that every first-party hidden import resolves.

### BE-D6-07: A backend that cannot bind its port runs the full startup against the shared library before it finds out
- **Severity**: LOW
- **Dimension**: Middleware & Config (startup)
- **Location**: `auralis-web/backend/config/startup/__init__.py:159-183`; `auralis-web/backend/config/startup/components.py:36-38`
- **Status**: NEW
- **Description**: uvicorn runs the lifespan startup first and binds the socket afterwards. A second backend on an occupied port therefore migrates/opens the library, releases every fingerprint claim (`cleanup_incomplete_fingerprints`, the #6099 hazard), starts fingerprint workers and the auto-scanner, rewrites queued/running job records to INTERRUPTED (`JobStore.restore`), takes the chunk-cache marker, and only then exits on the bind error.
- **Evidence**: `uvicorn/server.py::Server.startup` calls `await self.lifespan.startup()` before `loop.create_server(...)`; on `OSError` it runs lifespan shutdown and exits. Inferred from code, not reproduced. The launcher pre-checks the port and Electron holds a single-instance lock, so the path needs e.g. the packaged app started while a browser-mode dev backend holds 8765, or a direct `python main.py`.
- **Impact**: The first, healthy instance has its fingerprint claims and persisted job states altered by a process that never served a request.
- **Suggested Fix**: Bind (or probe-bind) the port in `main.py` before `uvicorn.run`, and exit early if it is taken.

### BE-D6-08: The startup upload-temp sweep follows a symlinked `auralis_uploads` root and deletes the target's old contents
- **Severity**: LOW
- **Dimension**: Middleware & Config (startup temp sweeps)
- **Location**: `auralis-web/backend/config/startup/workers.py:132-134`; `auralis-web/backend/config/startup/tempfiles.py::reclaim_stale_temp_entries`
- **Status**: NEW
- **Description**: Uploads create this directory through `create_secure_temp_dir`, which refuses a symlink (#4855), but the startup sweep takes `upload_temp_dir()` unvalidated: `dir_path.exists()` and `iterdir()` follow a symlinked root, and `reap_older_than(..., remove_dirs=True)` then rmtrees everything older than 1 h in the target. `dir_sweep` protects entries, not the root here (`prune_directory_lru` does check the root).
- **Evidence**: reproduced in a scratch TMPDIR with `auralis_uploads -> victim/`: `before: ['keep_me', 'old.txt']`, `reclaimed: 2`, `after: []`.
- **Impact**: Data loss only in narrow conditions: on Linux with `fs.protected_symlinks=1` (the default, and set on this machine) another account's link in a sticky `/tmp` is not followed, so it takes a non-hardened host or the user's own symlink (e.g. redirecting uploads to a bigger disk). Defence-in-depth gap with a destructive worst case.
- **Suggested Fix**: In `reclaim_stale_temp_entries`, return early unless the root `lstat`s as a real directory owned by this user.

### BE-D9-01: The enhanced-seek first-chunk trim has no behavioural test
- **Severity**: LOW
- **Dimension**: Test Coverage
- **Location**: `auralis-web/backend/core/stream_enhanced_chunks.py:131-139`
- **Status**: NEW (guards the fix of closed #2754; the fix is present)
- **Description**: A seek in enhanced mode reaches the requested position only because `_EnhancedFlavour.produce()`
  drops `round(seek_offset * sample_rate)` frames from the first chunk. No test looks at the PCM this produces.
  The normal path has sample-exact tests (`test_normal_seek_accuracy.py`); the enhanced path has only
  chunk-index arithmetic, metadata checks and source-text assertions.
- **Evidence**:
  ```python
  if chunk_idx == self.start_chunk_idx and self.seek_offset > 0:
      trim_samples = round(self.seek_offset * self.processor.sample_rate)
      pcm_samples = pcm_samples[trim_samples:]
  ```
  I checked every test that calls `stream_enhanced_audio_from_position`. Most pass `start_position=0.0` (no trim).
  The two that seek (`test_audio_stream_lifecycle.py:658-676`, position 20.0; `test_proactive_buffer_wiring_3884.py:167`,
  position 30.0) assert only on the start message (`"seek_offset" in d`) and on buffering not firing.
  `test_enhanced_seek_accuracy.py` tests `chunk_for_position()` and reads module source.
- **Impact**: Deleting or mis-scaling the trim would restart audio up to a chunk early after every enhanced seek,
  with the UI showing the requested time, and no test would fail (inferred from reading; not mutation-tested).
- **Suggested Fix**: Mirror `test_normal_seek_accuracy.py`: stream a ramp WAV through
  `stream_enhanced_audio_from_position` with an identity DSP stub, and assert the first delivered frame and the
  total frame count.

### BE-D9-02: The "enhancement disabled mid-stream" stop gate and its force bypass are untested
- **Severity**: LOW
- **Dimension**: Test Coverage
- **Location**: `auralis-web/backend/core/stream_enhanced_chunks.py:122-128`; `auralis-web/backend/core/stream_pump.py:101-104`;
  `auralis-web/backend/routers/system_streams.py:56-66,198-202`
- **Status**: NEW
- **Description**: Turning enhancement off while a stream runs ends it (#2866), and a stream started with `force`
  is exempt (#3773). Neither behaviour has a test: no test supplies `get_enhancement_enabled` to
  `AudioStreamController`, and nothing drives the `should_stop()` branch of `run_chunk_pump`.
- **Evidence**: `grep -rn "get_enhancement_enabled\|2866" tests` returns nothing. The only `should_stop` hits in tests
  belong to the fingerprint extraction callback.
  ```python
  get_enhancement_enabled=(
      (lambda: get_enhancement_settings().get("enabled", True))
      if (get_enhancement_settings is not None and not force)
      else None
  ),
  ```
- **Impact**: Dropping the `not force` condition would stop every forced stream on its first chunk when the stored
  setting is off; dropping the gate would keep sending enhanced audio after the toggle. Both would pass CI.
- **Suggested Fix**: Add a pump test that flips the flag after chunk 0 (assert one chunk delivered and an end reason
  of `stopped`), and a `system_streams` test that `force=True` passes no gate.

### BE-D9-03: No test checks that a WebSocket pause/resume reaches PlayerState
- **Severity**: LOW
- **Dimension**: Test Coverage
- **Location**: `auralis-web/backend/routers/system.py:96`; `auralis-web/backend/routers/system_deps.py:35-43`;
  `auralis-web/backend/ws_handlers/playback_control.py:34-47`
- **Status**: NEW (the change is c21f66111, for open #6725; dimension 2 mentions the gap in passing inside BE-D2-02,
  so merge if preferred)
- **Description**: The point of c21f66111 is that pause/resume reports update `PlayerStateManager`. The tests that
  send them over the real endpoint assert only the reply type and its `state` string
  (`test_system_api.py:642-649,983-988`). The fallback branch (no PlaybackService) produces the same frame type and
  string, so these tests cannot tell the two apart.
- **Evidence**: `grep -rn "get_playback_service\|resumed=" tests` returns nothing. Handler-level tests call
  `handle_pause(websocket, state)` with no deps, so they take the fallback (or now fail, per dimension 2).
- **Impact**: Removing `get_playback_service=deps.playback_service` at `system.py:96`, or the `get_audio_player`
  wiring, would silently restore #6725 with the suite unchanged.
- **Suggested Fix**: Over `/ws`, send `pause` and `resume` and assert `GET /api/player/status` (or the following
  `player_state` frame) changes accordingly.

### BE-D9-04: Five "workflow" tests assert nothing against the empty test library
- **Severity**: LOW
- **Dimension**: Test Coverage
- **Location**: `tests/backend/test_player_api_comprehensive.py:534-542,587-604`;
  `tests/backend/test_similarity_api.py:444-500`
- **Status**: NEW (siblings missed by closed #5999, whose acceptance criteria included removing such guards from
  `test_similarity_api.py`)
- **Description**: Every assertion in these tests sits inside `if <first response>.status_code == 200:`. The `client`
  fixture gives each test a fresh, empty library, so the first call cannot succeed: load of track 1 is a 404, set-queue
  `[1,2,3]` is rejected with "No valid tracks found", enqueue/compare of tracks 1 and 2 find no track, and graph build
  has no fitted builder.
- **Evidence**: `test_workflow_load_then_status`, `test_workflow_reorder_queue`,
  `test_workflow_fingerprint_then_similar`, `test_workflow_build_graph_then_query`,
  `test_workflow_compare_explain_workflow`.
  ```python
  load_response = client.post("/api/player/load", json={"track_id": 1})
  if load_response.status_code == 200:
      status_response = client.get("/api/player/status")
      assert status_response.status_code == 200
  ```
  `test_workflow_reorder_queue` also sends `{"from_index", "to_index"}` to `/queue/reorder`, which takes `new_order`
  (stated at `test_player_api_comprehensive.py:645`), so it would be wrong even if the guard were entered.
- **Impact**: These tests pass whatever the load-to-status, set-to-reorder and fingerprint-to-similar flows do. The
  zero-assertion gate does not see them because the `assert` statements exist.
- **Siblings**: `tests/integration/test_api_integration.py:243-256` calls `GET /api/library/search`, a route that does
  not exist, accepting `[200, 404]`; `:307-316` accepts 404 for the registered enhancement status route.
- **Suggested Fix**: Seed rows with the existing `library_track` fixture and assert the first status, or delete the
  tests; delete the search test and require 200 for enhancement status.

### BE-D9-05: Upload tests write permanent files into the developer's real `~/.auralis/uploads`
- **Severity**: LOW
- **Dimension**: Test Coverage
- **Location**: `tests/backend/test_main_api.py:298-470`; `tests/backend/test_files_router_handler_seam_4670.py:45-78`;
  `tests/app_isolation.py` (no upload-dir fixture); `auralis-web/backend/routers/files_upload.py:72`
- **Status**: NEW (same class as closed #6441 / #6654, which isolated the DB and fingerprint store only)
- **Description**: `uploads_dir()` is per installation and ignores the isolated database path; only `AURALIS_DATA_DIR`
  or a patched home moves it. Neither `tests/conftest.py` nor `tests/backend/conftest.py` sets either. Successful
  uploads in these tests are therefore moved into the real profile and never removed. The `test_main_api` upload tests
  also patch `globals_dict['library_database']`, which the route does not use (it uses the repository factory), so the
  mock is inert and a real track row is added to the temporary DB.
- **Evidence**: Read-only listing on this machine: `~/.auralis/uploads` holds 863 files, all under 2 KiB, dated
  February to November 2026 (140 since 2026-11-17). Sizes match the test payloads: 104 bytes (109 files,
  `test_upload_single_wav_file`), 204 bytes (306) and 212 bytes (102) in the exact 3:1 ratio of
  `test_upload_all_supported_formats`, and 244 bytes (208). Attribution is by size and count; I did not run a test.
  ```python
  upload_dir = uploads_dir()  # follows AURALIS_DATA_DIR, and is on the path allowlist (#6513)
  ```
- **Impact**: Each local run leaves junk in the user's data directory. The upload quota is computed over that real
  folder, so test outcomes also depend on its contents. CI runners are ephemeral and unaffected.
- **Suggested Fix**: Add an autouse fixture beside `_isolated_fingerprint_store` that sets `AURALIS_DATA_DIR` to a tmp
  directory, and drop the inert `library_database` patches. The existing files can be removed by hand.

### BE-D10-01: Thumbnail cache key has no renderer revision, so renderer fixes never reach thumbnails already on disk
- **Severity**: LOW
- **Dimension**: Caching & Invalidation
- **Location**: `auralis-web/backend/routers/artwork_thumbnails.py:196-217`
- **Status**: NEW
- **Description**: The key is `{path_hash}_{bucket}_{mtime_ns}_{size}{ext}`. All of it describes the source image
  and the requested size; nothing describes the code that rendered it. The thumbnail directory is under the
  persistent data dir, and startup only reaps temp files and applies the 128 MiB cap
  (`config/startup/thumbnail_store.py`). The renderer has changed its output twice since the cache was added:
  EXIF orientation and ICC profile (#5927, da8da6763) and palette-mode filtering (#6587, 3544f9e40). The chunk
  tier handles the same problem with `WAVEncoder.CACHE_VERSION`.
- **Evidence**:
  ```python
  key = f"{path_hash}_{bucket}_{stat.st_mtime_ns:x}_{stat.st_size:x}{ext}"
  dst = thumb_dir / key
  if not dst.exists():
      ...render...
  ```
- **Impact**: A thumbnail rendered before either fix (sideways camera-JPEG cover, aliased indexed PNG/GIF) is
  still served after the upgrade, until the source file changes, the cap evicts it, or the user runs Clear Cache.
  The ETag comes from the thumbnail file's stat, so the browser keeps getting 304 as well. Inferred from the
  code; no pre-fix thumbnail was produced.
- **Suggested Fix**: Add a renderer version component to the key (after `path_hash`, so `purge_thumbnails`'
  prefix glob still matches) and bump it when render output changes.

### BE-D10-02: A zero-length or truncated thumbnail is a permanent cache hit
- **Severity**: LOW
- **Dimension**: Caching & Invalidation
- **Location**: `auralis-web/backend/routers/artwork_thumbnails.py:88-125,205-217`
- **Status**: NEW
- **Description**: `_render_thumbnail` writes a temp file and `replace()`s it onto the final name without an
  fsync, and the hit gate is `dst.exists()` alone. The chunk tier does both (fsync in
  `core/encoding/atomic_io.py::_stage_and_replace`, `is_wav_complete` on read, #4576). The thumbnail tier has
  neither, so a power loss or hard reset shortly after a render can leave an empty file at the key, which is
  then trusted forever.
- **Evidence**: (temporary script) placed a 0-byte file at the computed key, ran the
  startup sweep, then called `_get_or_create_thumbnail`. Output:
  `served: e191c5c9d24f_128_18ee7ddfe318123d_1905.jpg bytes: 0`. The serving behaviour is reproduced; that a
  crash produces the empty file is inferred (filesystem-dependent) and was not reproduced.
- **Impact**: A broken cover in the grids for that album and size until Clear Cache or a source change. No
  fallback to the original, because the helper reports success.
- **Suggested Fix**: fsync the temp file before `replace()`, and treat a zero-byte `dst` as a miss.

### BE-D10-03: The converted-WAV cache returns its recorded path without checking the file still exists
- **Severity**: LOW
- **Dimension**: Caching & Invalidation
- **Location**: `auralis-web/backend/core/converted_wav_registry.py:139-171,194`
- **Status**: NEW
- **Description**: `ConvertedWavRegistry.acquire()` re-converts only when `conversion.wav_path is None`. If the
  temp WAV was removed from outside the process, every later acquire of that file returns the dead path. The
  chunk and streamlined tiers both verify on a hit (#4576, #5493). Cache clears do not recover it either:
  `release_idle()` has no caller in `core/`, `config/` or `routers/`, and `clear_all_caches` /
  `clear_track_caches` do not touch the registry. One realistic remover is in the codebase: a second backend's
  startup sweep rmtrees any `auralis_seekable_*` directory older than `STALE_TEMP_MAX_AGE_HOURS` (1.0), because
  those directories carry no PID tag (`config/startup/tempfiles.py:99-118`). OS temp cleaners are the other.
- **Evidence**:
  ```python
  with conversion.build_lock:
      if conversion.wav_path is None:
          ...convert...
      else:
          logger.debug("Reusing the converted temp WAV for %s", Path(filepath).name)
      return key, conversion.wav_path
  ```
- **Impact**: An m4a/aac/wma (or header-less MP3) track fails on every play and seek: `sf.SoundFile` fails and
  the `load_audio` fallback in `chunk_file_loading.py` opens the same missing path. It lasts until a different
  converted file evicts the idle entry, or the app restarts. Inferred from reading the code; not reproduced.
- **Suggested Fix**: In `acquire`, treat a recorded `wav_path` that no longer exists as `None` and convert again
  (under `build_lock`).

### BE-D11-02: A failed one-shot conversion is retried on every chunk of the enhanced stream
- **Severity**: LOW
- **Dimension**: Seek & Buffering
- **Location**: `auralis-web/backend/core/seekable_source.py:55-77`, `auralis-web/backend/core/converted_wav_registry.py:158-192`, `auralis-web/backend/core/chunk_render.py:60`, `auralis-web/backend/core/stream_enhanced_chunks.py:165-184`
- **Status**: NEW (reproduced at the processor level; the WebSocket frames are inferred from `on_chunk_error`)
- **Description**: Only a successful conversion is remembered. When `convert_to_temp_wav` raises, the registry deletes the entry and `SeekableSource` stores nothing, so the next chunk's `resolve()` decodes the whole file again. The enhanced loop skips the failed chunk and continues, so this repeats for every remaining chunk, including after each seek.
- **Evidence**:
```python
if conversion.wav_path is None:
    # Its conversion failed; nothing on disk to keep.
    del self._conversions[key]
```
`d11_failconv.py` (200 s faststart AAC `.m4a` cut to 6% of its bytes): probed as 200.0 s / 20 chunks, 0 chunks rendered, 20 full FFmpeg decodes (1.33 s in total), 20 times `ModuleError: ... File is severely truncated (5.0% complete, expected 200.00s, got 9.94s)` (raised by `check_truncation_frames`, `auralis/io/loaders/ffmpeg_command.py:73`).
- **Impact**: For a file that needs conversion and cannot be converted, the per-chunk whole-file decode of #4737 comes back: one decode and one "Failed to process audio chunk N" frame per chunk, no audio, and the stream permit stays held until the loop finishes. Inferred, not reproduced: a failure that only appears after a long decode (decode bounds, #6511) would pay that cost on every chunk. The normal path converts once and fails once.
- **Suggested Fix**: Remember the failure in `SeekableSource` (or per `ConversionKey` while the stream lives) and re-raise it without decoding again, or end the stream on a conversion error instead of skipping chunk by chunk.

## Relationships

- **Fallout of `c21f66111`**: BE-D2-02, BE-D2-01, BE-D2-03 and BE-D9-03 all come from the pause/resume rewrite for open #6725. Fix them together; #6725 itself is only partly addressed.
- **Silence and timeline**: BE-D3-01 (wrong geometry) and BE-D7-01 (real end before declared end) reach the same unflagged silence-substitution paths, so a fix that marks substituted silence as a fallback covers the caching half of both. BE-D3-04 is the opposite error (a skipped chunk shortens the timeline), and BE-D11-02 is the conversion failure that produces many of them.
- **Recovery position**: BE-D11-01 (client jumps to it) and BE-D3-03 (normal path names the wrong chunk) concern the same field.
- **Thumbnails**: BE-D6-01 currently stops the packaged app from rendering any thumbnail. Fixing it exposes packaged users to BE-D10-01 and BE-D10-02, so consider the three together.
- **Abandoned work**: BE-D8-01, BE-D4-02 and BE-D4-03 are all work or holds that outlive a cancelled or failed processor construction.
- **Second instance**: BE-D6-07 (startup runs before the port bind) feeds BE-D6-02 (cache marker overwritten) and can trigger BE-D10-03 (converted WAV removed under a live process).
- **Client-less routes**: BE-D1-01, BE-D4-01 and BE-D6-04 affect routes no shipped client calls; decide them with #6742, since deleting a route resolves its finding.

## Prioritized Fix Order

1. BE-D2-02 with BE-D2-01: get CI green, so later fixes can be verified.
2. BE-D6-01: two lines in the spec, plus a guard test.
3. BE-D3-02: limit the ramp by the current chunk's headroom.
4. BE-D3-01 and BE-D7-01: size ADTS from the decoded WAV; never cache substituted silence.
5. BE-D11-01, then BE-D3-03 and BE-D3-04.
6. BE-D5-01.
7. BE-D8-01 and BE-D8-02.
8. LOW findings, grouped by the relationships above. BE-D9-05 is cheap and stops test runs writing into the real `~/.auralis/uploads`.

## Existing open issues touching the audited code (not re-filed)

#5076, #5098, #5484, #5708, #5878, #5922, #5937, #5959, #5960, #6169, #6171, #6364, #6382, #6421, #6722, #6725, #6730, #6741, #6742, #6755, #6762, #6763, #6764, #6781, #6782, #6792, #6793.

## Noticed outside the audit scope

- `c21f66111` also grew `.codebase-memory/graph.db.zst` from 1,396 bytes to 24,776,230 bytes in git.


## Triage ledger (added 2026-12-06)

All 40 findings re-validated against current code (CONFIRMED); none were duplicates of an open issue or stale.

| Finding | Severity | Resolved by |
|---|---|---|
| BE-D3-02 | HIGH | #6817 (new, regression of #5558) |
| BE-D6-01 | HIGH | #6818 (new) |
| BE-D3-01 | HIGH | #6819 (new) |
| BE-D2-02 | MEDIUM | #6820 (new) |
| BE-D7-01 | MEDIUM | #6821 (new) |
| BE-D11-01 | MEDIUM | #6822 (new) |
| BE-D5-01 | MEDIUM | #6823 (new) |
| BE-D8-01 | MEDIUM | #6824 (new) |
| BE-D8-02 | MEDIUM | #6825 (new) |
| BE-D1-01 | LOW | #6826 (new) |
| BE-D1-02 | LOW | #6827 (new) |
| BE-D1-03 | LOW | #6828 (new) |
| BE-D1-04 | LOW | #6829 (new) |
| BE-D1-06 | LOW | #6830 (new, regression of #4734) |
| BE-D2-01 | LOW | #6831 (new) |
| BE-D2-03 | LOW | #6832 (new) |
| BE-D2-04 | LOW | #6833 (new) |
| BE-D3-03 | LOW | #6834 (new) |
| BE-D3-04 | LOW | #6835 (new) |
| BE-D4-01 | LOW | #6836 (new) |
| BE-D4-02 | LOW | #6837 (new) |
| BE-D4-03 | LOW | #6838 (new) |
| BE-D5-03 | LOW | #6839 (new) |
| BE-D5-04 | LOW | #6840 (new) |
| BE-D6-02 | LOW | #6841 (new) |
| BE-D6-03 | LOW | #6842 (new) |
| BE-D6-04 | LOW | #6843 (new) |
| BE-D6-05 | LOW | #6844 (new) |
| BE-D6-06 | LOW | #6845 (new) |
| BE-D6-07 | LOW | #6846 (new) |
| BE-D6-08 | LOW | #6847 (new) |
| BE-D9-01 | LOW | #6848 (new) |
| BE-D9-02 | LOW | #6849 (new) |
| BE-D9-03 | LOW | #6850 (new) |
| BE-D9-04 | LOW | #6851 (new) |
| BE-D9-05 | LOW | #6852 (new) |
| BE-D10-01 | LOW | #6853 (new) |
| BE-D10-02 | LOW | #6854 (new) |
| BE-D10-03 | LOW | #6855 (new) |
| BE-D11-02 | LOW | #6856 (new) |
