# Auralis audio engine audit · 30 December 2026

## Executive summary

**Four new findings** at commit `c3bc74239`. Two are high severity and two are medium severity. No critical or low severity findings were confirmed.

The decoder can select a different audio stream than the probe. The fingerprint engine can count the same energy twice and reject its own cache entries. Both defects were reproduced with generated test signals. The other two findings involve configuration reuse and playback at the end of the queue.

## Findings

## High severity

### ENG-4-01 — The decoder can select another audio track than the one probed

- **Severity** HIGH
- **Dimension** Audio I/O
- **Status** NEW
- **Location** `auralis/io/loaders/ffprobe_output.py:65-86,95-103`, `auralis/io/loaders/ffmpeg_loader.py:140-149`, `auralis/io/loaders/ffmpeg_command.py:45-52`
- **Description** The probe enumerates all streams and returns the selected stream’s position in the full container. FFmpeg interprets `-map 0:a:N` as an audio-only ordinal. These differ whenever another stream type precedes the selected audio.
- **Evidence** Generated a one-second M4A with a timed-text stream at index 0, default mono AAC at 44,100 Hz at index 1 and stereo AAC at 48,000 Hz at index 2. The probe returned mono, 44,100 Hz, index 1. Calling `load_audio` produced **44,217 stereo frames** at 44,100 Hz because the decoder selected the second audio track and resampled it. Remuxing only the two audio streams produced 45,056 mono frames from the default track. Keeping timed text and only the default audio stream instead raised a conversion error. All probes used generated silence.
- **Impact** Users can master a different language or commentary track without warning. Single-audio files with an earlier text stream can fail to load altogether.
- **Siblings** `auralis/io/loaders/ffmpeg_stream_decode.py:32-35` uses the same decode routine for disk output. The information-only path shares the parser. No separate mapper in the engine was found.
- **Related** #6888 implemented disposition selection. The parser still chooses the default track correctly. This defect concerns the conversion of that selection to a decoder argument.
- **Suggested fix** Return the selected audio-only ordinal for the current map syntax, or pass the stream’s explicit absolute index with `-map 0:N`. Cover both M4A layouts in an end-to-end test and compare decoded channel count and source identity with the probe.

### ENG-6-01 — Air-band measurement assigns midrange energy to the wrong frequency bins

- **Severity** HIGH
- **Dimension** Analysis
- **Status** NEW
- **Location** `auralis/analysis/fingerprint/audio_fingerprint_analyzer.py:126-140`, `auralis/analysis/fingerprint/windows.py:21`, `vendor/auralis-dsp/src/fingerprint_compute.rs:148-160,213-221`, `vendor/auralis-dsp/src/frequency_analysis.rs:61-87`
- **Description** Python resamples the source to 22,050 Hz. Rust runs the FFT twice on that same buffer, then computes the air-band bin numbers for the second spectrum as though it were sampled at 48,000 Hz. The resulting band covers approximately 3,675–9,188 Hz of real input. Six shares use the original frequency scale and the seventh uses the new one, so they can double-count energy.
- **Evidence** Ran `AudioFingerprintAnalyzer.analyze` on two seconds of mono float32 at 48 kHz with equal-amplitude 500 Hz and 6 kHz sine waves (0.1 each). Presence and air each measured 0.50000006. The seven shares summed to **1.50000004** and `fingerprint_block_is_valid` returned false. Swapping 6 kHz for 15 kHz produced air below 0.000001. The 500 Hz control passed validation.
- **Impact** Valid audio produces fingerprints the program itself rejects. Both database reads and file-cache reads can miss repeatedly, and live analysis reports incorrect spectral balance. This does not imply that every track fails validation.
- **Siblings** `auralis/analysis/fingerprint/fingerprint_service.py:228-239` discards invalid DB shares. `auralis/analysis/fingerprint/fingerprint_storage.py:201-205` rejects file entries via `auralis/library/sidecar_fingerprint_check.py:39-41`. Whole-file and preloaded analysis both call the same analyzer.
- **Related** #6721 addressed missing high frequencies. The new double-counting and cache rejection stem from combining incompatible bin scales. There is no evidence that the full frequency range worked in an intervening version.
- **Suggested fix** Compute all seven shares from one correctly sampled spectrum and denominator. Retain a native-rate analysis path for the high frequencies before downsampling. Version the corrected fingerprints and add tests for 6 kHz, 15 kHz, unit band sums and cache round trips.

## Medium severity

### ENG-2-01 — Cached mastering silently reuses the previous guard setting

- **Severity** MEDIUM
- **Dimension** DSP pipeline
- **Status** NEW
- **Location** `auralis/core/config/unified_config.py:82-93,153-162`, `auralis/core/config/config_hash.py:30-34`, `auralis/core/hybrid_processor_singleton.py:55-71,120-134`
- **Description** The processor cache derives its key from six serialized fields. It omits `enable_cross_dimensional_guard`, `quality_gate_enabled` and `quality_gate_interval`. A hit reuses the first configuration even after a caller changes these settings.
- **Evidence** With two default configurations, disable only the guard on the second. Feed both to `process_adaptive` in order, using identical stereo float32 channels of a 3,500 Hz sine at amplitude 0.3 for two seconds at 44,100 Hz. The cached outputs were identical. The second output differed from a fresh processor with the requested configuration by **0.10146** in maximum absolute sample value. Reversing call order in a fresh process confirmed the first setting wins. The guard changes EQ, tilt and phase compensation at `auralis/core/processing/continuous_stages.py:144-155,169-188,201-224`.
- **Impact** A caller can obtain different audio for the same request depending on prior use. The diagnostic quality gate can also remain enabled or disabled unexpectedly. Direct construction avoids reuse. No change of these flags through the UI was established.
- **Siblings** The same shared key feeds `auralis-web/backend/core/processor_pool.py:49-61`, `auralis-web/backend/core/processor_lease.py:88` and `auralis-web/backend/core/processor_factory.py:113-114`. The reproduction exercised the engine helper.
- **Related** #6087 and #6193 corrected the choice of cache key. Both fixes remain present. The omitted fields are a separate issue.
- **Suggested fix** Include these settings in the canonical configuration representation and restore them on deserialization. Check that each flag change separates cache entries while equivalent configurations still share one.

### ENG-3-01 — Finishing a track can undo a newer pause or seek

- **Severity** MEDIUM
- **Dimension** Player state
- **Status** NEW
- **Location** `auralis/player/player_streaming_mixin.py:104-133,147-169`, `auralis/player/playback_controller.py:120-138`, `auralis/player/enhanced_audio_player.py:158-168,180-212`
- **Description** The final buffer read detects end of queue under the audio lock, then drops it before stopping. The stop tests whether playback is playing or paused. It does not test whether the earlier end decision still applies.
- **Evidence** Using the player fixture from `tests/auralis/player/test_end_of_queue_stops_playback_5584.py`, set 44,100 frames at 44,100 Hz, no successor, seek to 0.99 seconds and read 1,024 frames. Insert one real player command immediately on entry to the original `_finish_playback`. A successful seek to 0.5 seconds left position 22,050 and state PLAYING. Finish then reset it to zero, set STOPPED and emitted `playback_finished`. Pausing at that boundary also ended in STOPPED with the event. An explicit stop produced no duplicate event.
- **Impact** A successful seek or pause on the last buffer can be lost. The user has to start playback again and restore the requested position. This reproduces in the native engine callback path.
- **Siblings** Failed auto-advance calls the same helper at lines 187–195. The reproduction covers only end of queue.
- **Related** #6131 guards an already stopped player. That control passed. #6109 covers the separate tail padding issue.
- **Suggested fix** Commit the terminal transition with the same audio and playback lock ordering as the final read, checking that playback is still active and the track and position still match. Defer callback dispatch until after unlocking. Test pause and seek at this boundary.

## Relationships

ENG-4-01 affects which audio enters the pipeline. ENG-6-01 also occurs on samples passed directly to the analyzer, independently of decoding. Both can make derived metadata disagree with the source. ENG-2-01 concerns reuse of processing settings after analysis. ENG-3-01 concerns the ordering of playback commands.

## Prioritized fix order

1. Correct stream mapping first to ensure the chosen source reaches every consumer.
2. Correct the air-band measurement before rebuilding or recalibrating stored fingerprints.
3. Include guard settings in processor identity to make renders independent of call order.
4. Preserve intervening commands at the end of playback.

## Verification and coverage

Reviewed seven dimensions inline using current source, call paths and focused probes. **107 tests passed** across eleven suites covering chunk counts, crossfades, stage reporting, peak control, short tails, input contracts, working copies, loudness reuse, end-of-queue behavior and EQ filter placement. The new reproductions were separate from these tests. This was a targeted review, without a full codec matrix, real-device listening, long-duration stress testing or exhaustive traversal of every module.

1. **Sample integrity** — Followed validation, DC blocking, stage buffer reuse, finite checks, final limiting, and PCM clipping. A seeded probe on the public adaptive processor checked 24 combinations of 0, 158, 1,024 and 45,000 frames, one to three columns, and float32/64. All retained input bytes by value, frame counts, channel counts and dtypes, with finite output. This did not exercise every individual plugin.
2. **DSP pipeline** — Traced adaptive dispatch, fixed and generated targets, stage order, guard snapshots, WOLA reconstruction, processor reuse, the profiling wrapper and PyO3 detachment.
3. **Player** — Reviewed atomic position updates, deferred callbacks, gapless swaps, auto-advance and completion. Tail padding is already tracked in #6109.
4. **Audio I/O** — Traced native and FFmpeg routing, downmix decisions, probing and actual decoding. Compared a default AAC stream with and without an earlier timed-text stream.
5. **Chunked mastering** — Followed the offline CLI’s two passes, look-ahead overlap, short final chunk folding, shape guard, raised-cosine assembly, frame verification and staged publication. Per-region true-peak padding remains tracked by #6385 and is excluded from the count.
6. **Analysis** — Followed whole-file and preloaded inputs, analysis admission, resampling, Rust spectral aggregation and fingerprint validation.
7. **Library and database** — Reviewed SQLite pooling, migration locking and restore handling, scan reservation and release, playlist ordering and stale-order checks, repository session cleanup, fingerprint claims, missing-file pagination and engine teardown. This was a static review. No migration or live database mutation was performed.

Deduplication used 6,642 GitHub issues across both states, with the maximum issue number matching the independent latest issue check (#6922), plus relevant local issue snapshots. No earlier audit reports were consulted. Existing issues #6109 and #6385 are excluded from the totals.

## Triage ledger (added 2026-12-30)

| Finding | Severity | Validation | Deduplication | GitHub issue |
|---|---|---|---|---|
| ENG-4-01 | HIGH | Confirmed | New | [#6927](https://github.com/matiaszanolli/Auralis/issues/6927) |
| ENG-6-01 | HIGH | Confirmed | New | [#6928](https://github.com/matiaszanolli/Auralis/issues/6928) |
| ENG-2-01 | MEDIUM | Confirmed | New | [#6935](https://github.com/matiaszanolli/Auralis/issues/6935) |
| ENG-3-01 | MEDIUM | Confirmed | New | [#6936](https://github.com/matiaszanolli/Auralis/issues/6936) |
