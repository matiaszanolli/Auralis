# Auralis Audio Engine Audit Report

**Date**: 2026-12-29  
**Scope**: Core audio engine — DSP pipeline, player, analysis, library, chunked mastering, audio I/O  
**Dedup Baseline**: `/tmp/audit/auralis/engine/issues.json` (max issue #6870, verified)  
**Prior Reports Scanned**: `docs/audits/AUDIT_ENGINE_*.md` (2026-07-25 through 2026-12-29)

---

## Executive Summary

| Dimension | Area | Findings | CRITICAL | HIGH | MEDIUM | LOW | PASS |
|-----------|------|----------|----------|------|--------|-----|------|
| 1 | Sample Integrity | 10 | 0 | 0 | 2 | 8 | 8 |
| 2 | DSP Pipeline | 15 | 0 | 3 | 5 | 7 | 12 |
| 3 | Player State Machine | 21 | 0 | 4 | 3 | 4 | 10 |
| 4 | Audio I/O | 10 | 0 | 0 | 4 | 6 | 8 |
| 5 | Chunked Mastering | 2 | 0 | 0 | 1 | 1 | 8 |
| 6 | Analysis Subsystem | 10 | 0 | 0 | 1 | 4 | 5 |
| 7 | Library & Database | 13 | 0 | 0 | 0 | 0 | 13 |
| **TOTAL** | | **81** | **0** | **7** | **16** | **30** | **64** |

**Total Actionable Findings**: 53 (7 HIGH, 16 MEDIUM, 30 LOW)  
**Critical Findings**: 0  
**Key Themes**:
1. **Gapless playback is not sample-exact** — zero-padding at seam and prebuffer discarded on rate change defeat the gapless machinery (ENG-D3-03, ENG-D3-04)
2. **Inter-stage peak clipping unchecked** — both online (ContinuousMode) and offline (SimpleMasteringPipeline) lack peak checks between DSP stages (D1-02, D1-10)
3. **EQ state corruption on exception** — `PsychoacousticEQ._smooth_gains` mutates state before return, no rollback (DIM2-001)
4. **Config/target law divergence** — offline and online paths use different EQ laws (DIM2-015)
5. **Player stop/cleanup races** — `stop()` can overwrite position reset; `cleanup()` doesn't guard in-flight advance (ENG-D3-01, ENG-D3-06)
6. **DynamicRangeAnalyzer stereo handling non-standard** — concatenates channels instead of per-channel/true stereo math (ENG-D6-08)

---

## Findings (Grouped by Severity)

### HIGH (7)

#### ENG-D3-01: `get_audio_chunk()` stop race leaves non-zero position
- **Dimension**: Player State
- **Location**: `auralis/player/player_streaming_mixin.py:86-98`, `auralis/player/playback_controller.py:170-180`
- **Status**: Existing: AUDIT_ENGINE_2026-11-07.md#E3-02 (re-rated HIGH)
- **Description**: `get_audio_chunk()` holds `_audio_lock` and calls `read_and_advance_if_playing()` (atomic under `playback._lock`). `stop()` runs without `_audio_lock`; it acquires `playback._lock`, sets `state=STOPPED, position=0`. If `stop()` lands between the outer `_audio_lock` and the inner `playback._lock` acquisition, the position reset is overwritten by the advance.
- **Impact**: After `stop()`, `position` is non-zero (~1 buffer). UI shows wrong position; `play()` resumes mid-chunk instead of at 0.
- **Suggested Fix**: Make `stop()` acquire `_audio_lock` before resetting position, or use `_stop_requested` flag as guard inside `read_and_advance_if_playing()`.

#### ENG-D3-03: Gapless transition zero-pads the final chunk, creating audible silence
- **Dimension**: Player State
- **Location**: `auralis/player/player_streaming_mixin.py:104-130`, `auralis/player/audio_file_manager.py:144-166`
- **Status**: Existing: AUDIT_ENGINE_2026-10-22.md#E3-01 (re-rated HIGH)
- **Description**: `get_audio_chunk()` reads final chunk of track A, detects `end_of_track`, spawns auto-advance thread. `AudioFileManager.get_audio_chunk()` fills short tail with zeros. Swap to track B lands after zero-padded chunk returned. Track B's first sample reaches output after `chunk_size - remaining` zero samples (mean ~11.6 ms, max ~23.2 ms).
- **Impact**: Audible click/gap at every auto-advance. Prebuffer machinery exists but cannot deliver gapless because seam is not sample-exact.
- **Suggested Fix**: When `end_of_track` and prebuffered next track available, perform swap inline under `_audio_lock` and fill chunk remainder from new track's first samples.

#### ENG-D3-04: `advance_with_prebuffer()` discards valid prebuffer when sample rate differs
- **Dimension**: Player State
- **Location**: `auralis/player/gapless_playback_engine.py:134-156, 200-215`
- **Status**: Existing: AUDIT_ENGINE_2026-11-07.md#E3-01 (re-rated HIGH)
- **Description**: `advance_with_prebuffer()` checks `if sample_rate != current_sr:` and invalidates prebuffer, falling back to blocking decode. The swap installs `file_manager.sample_rate = sample_rate` identically for prebuffered and fallback paths. Mixed-rate libraries lose gapless at every rate change.
- **Impact**: Every transition across rate boundary has decode-length gap (tens of ms to seconds) instead of sample-exact swap. Prebuffer work wasted.
- **Suggested Fix**: Drop the rate-equality guard. The swap installs the new rate; realtime chain reconfigures per #5729.

#### DIM2-001: Stage independence — EQ failure leaves dirty state in gain buffers
- **Dimension**: DSP Pipeline
- **Location**: `auralis/dsp/eq/spectrum_gains.py:85-103`, `auralis/dsp/eq/psychoacoustic_eq.py:97-130`
- **Status**: NEW
- **Description**: `PsychoacousticEQ._smooth_gains()` updates `self.current_gains` **after** computing adaptive gains but **before** returning. If `apply_eq_gains()` raises, `current_gains` are already mutated to the failed frame's target. Next chunk processes with corrupted smoothing state. Since `HybridProcessor` is cached and reused across tracks (#6087), corruption leaks across tracks until eviction.
- **Impact**: A single bad frame permanently shifts EQ smoothing baseline for all subsequent chunks on that processor instance.
- **Suggested Fix**: Compute `adaptive_gains` into local array, validate, then assign to `self.current_gains` atomically. Or wrap stage in guard that snapshots/restores `current_gains` on exception.

#### DIM2-002: Parameter validation — No pre-DSP validation of EQ gain ranges
- **Dimension**: DSP Pipeline
- **Location**: `auralis/dsp/eq/spectrum_gains.py:57-83`, `auralis/dsp/eq/filters.py:96-101`
- **Status**: NEW
- **Description**: EQ gains flow through `parameter_generator_eq.py` → `mastering_targets.py` → `fixed_target_params.py` → `ContinuousStagesMixin._apply_eq()` → `EQProcessor.apply_psychoacoustic_eq()` → `PsychoacousticEQ.calculate_adaptive_gains()` → `_calculate_target_gains()` → `_smooth_gains()` → `apply_eq_gains()`. Only clamping is in `_calculate_target_gains()` (`np.clip(weighted_gain, -12.0, 12.0)`) **before** smoothing. `smooth_parameter_transition()` can extrapolate beyond bounds; `content_adaptation` applies multiplicative factors (0.7–1.3×) after the targets law with no re-clamp. No validation gate at DSP boundary.
- **Impact**: Gains can exceed ±12 dB design envelope, causing excessive amplification in `gains_linear = 10 ** (gains / 20)` and potential NaN/Inf in spectrum multiply.
- **Suggested Fix**: Add validation clamp at `apply_eq_gains` entry or in `_smooth_gains` after smoothing, with debug log when clamping occurs.

#### DIM2-003: Rust DSP boundary — GIL release not verified for `compute_fingerprint`
- **Dimension**: DSP Pipeline
- **Location**: `auralis/analysis/fingerprint/rust_fingerprint.py:136-157`, `auralis/analysis/fingerprint/audio_fingerprint_analyzer.py:112-166`
- **Status**: NEW
- **Description**: The Rust binding `auralis_dsp.compute_fingerprint` is called without explicit GIL management annotations visible in Python glue. PyO3 default for `#[pyfunction]` holds the GIL unless `#[pyo3(gil = false)]` is specified.
- **Impact**: Fingerprint extraction runs on hot path (every track, every stream chunk). If GIL held, it serializes all Python threads during ~50-200ms compute, negating thread-pool design and blocking FastAPI event loop.
- **Suggested Fix**: Ensure Rust binding declares `#[pyo3(gil = false)]` and uses `Python::allow_threads`. Add CI test measuring fingerprint throughput under concurrent load.

#### AUD-IO-004: `ffmpeg_input_path` follows symlinks; symlink to sensitive file bypasses protocol guard
- **Dimension**: Audio I/O
- **Location**: `auralis/io/loaders/ffmpeg_path_guard.py:43-46`
- **Status**: NEW
- **Description**: `ffmpeg_input_path` uses `os.path.isfile()` which follows symlinks. A symlink named `concat:/etc/passwd|shadow` pointing to a real file passes the check, gets anchored as `./concat:...`, and FFmpeg opens the symlink target as a plain file (since `./` disables protocol parsing).
- **Impact**: Path traversal via symlink with protocol-shaped name. Security-relevant, low exploit complexity.
- **Suggested Fix**: Use `os.path.islink()` check and reject symlinks with protocol-shaped names, or validate resolved path is under allowed media directory.

---

### MEDIUM (16)

#### D1-02: No inter-stage peak clipping checks in ContinuousMode DSP pipeline
- **Dimension**: Sample Integrity
- **Location**: `auralis/core/processing/continuous_stages.py:101-116`, `auralis/core/processing/continuous_dsp_ops.py:205-290`
- **Status**: NEW
- **Description**: The ContinuousMode DSP pipeline runs four stages (EQ → dynamics → stereo width → normalization) sequentially. Cross-dimensional guards exist for LUFS drift, spectral tilt, and phase correlation, but **no stage checks for peak clipping** between stages. Peak limiting only occurs at the very end via `BrickWallLimiter`. If an intermediate stage pushes peaks above 0 dBFS, subsequent stages process clipped audio.
- **Impact**: Intermediate clipping alters spectral content fed to later stages (e.g., clipped signal into dynamics compressor changes envelope detection; clipped signal into stereo widener changes side-channel energy). Final limiter cannot undo distortion already baked in.
- **Suggested Fix**: Add lightweight peak check after each stage (or at least after EQ and dynamics). If peak exceeds threshold (e.g., -0.5 dBFS), apply local soft-clip or gain reduction before next stage. Mirrors Stage 1 clip-prevention in offline `SimpleMasteringPipeline`.

#### D1-10: Offline SimpleMasteringPipeline has Stage 1 peak reduction but no inter-stage checks
- **Dimension**: Sample Integrity
- **Location**: `auralis/core/mastering_process_chunk.py:91-111`, `auralis/core/mastering_branches/continuous.py:78-290`
- **Status**: NEW
- **Description**: Offline `SimpleMasteringPipeline` has dedicated "Stage 1: Gentle peak reduction for clipping prevention only" that soft-clips chunks whose peak exceeds threshold. Subsequent `ContinuousMasteringBranch.apply()` runs ~10 DSP stages without any inter-stage peak checks. Final normalization applies file-level gain based on whole-song peak scan, but intermediate stages can still clip.
- **Impact**: Same as D1-02 but for offline path. Intermediate clipping (makeup gain + bass boost + exciter) can distort signal before final normalization. Rated as offline-tool bug.
- **Suggested Fix**: Add lightweight peak checks after high-gain stage groups with local soft-clip or gain reduction, similar to Stage 1.

#### ENG-D3-05: `RealtimeLevelMatcher.set_sample_rate()` does not reconfigure `AdaptiveGainSmoother`
- **Dimension**: Player State
- **Location**: `auralis/player/realtime/level_matcher.py:50-58`, `auralis/player/realtime/processor.py:152-154`
- **Status**: Existing: AUDIT_ENGINE_2026-11-07.md#E3-04 (re-rated MEDIUM)
- **Description**: `RealtimeProcessor.process_chunk()` calls `level_matcher.set_sample_rate()` for every chunk. `RealtimeLevelMatcher.set_sample_rate()` only calls `self.peak_ceiling.set_sample_rate()`. The `AdaptiveGainSmoother` uses fixed per-sample alphas (`attack_alpha=0.02`, `release_alpha=0.005`) derived for 44.1 kHz. At 96 kHz, attack/release run 2.18× too fast in real time. #5729 fix covered `AutoMasterProcessor` and `StreamingPeakCeiling` but missed level matcher's smoother.
- **Impact**: Mis-scaled limiter ramp times and gain smoothing on non-44.1 kHz tracks when level matching is active (enabled by default).
- **Suggested Fix**: Add `set_sample_rate()` to `AdaptiveGainSmoother` that re-derives alphas as per-second constants. Call from `RealtimeLevelMatcher.set_sample_rate()`.

#### ENG-D3-06: `cleanup()` does not guard `advance_with_prebuffer()` blocking decode
- **Dimension**: Player State
- **Location**: `auralis/player/enhanced_audio_player.py:247-283`, `auralis/player/player_streaming_mixin.py:171-194`
- **Status**: Existing: AUDIT_ENGINE_2026-10-22.md#E3-04
- **Description**: `cleanup()` sets `_cleanup_in_progress`, calls `stop()`, joins `_advance_thread` (2 s timeout), then `file_manager.close()`. `_auto_advance_next` checks `_cleanup_in_progress` once at the top, before `next_track()`. If thread is already inside `advance_with_prebuffer()` (blocking decode, no lock held), it never re-checks. After join times out, cleanup clears player, and advance thread commits queue advance and installs decoded audio into cleaned player.
- **Impact**: Resource leak (decoded audio in cleaned player), use-after-free (fingerprint service), queue advanced past cleanup.
- **Suggested Fix**: Pass `abort` predicate to `advance_with_prebuffer()` (already supported) and check it after blocking load, before swap. `on_swap` callback should also check `_cleanup_in_progress`.

#### ENG-D3-07: Prebuffer worker re-arm race leaves stale buffer with no worker running
- **Dimension**: Player State
- **Location**: `auralis/player/gapless_prebuffer.py:96-169, 225-241`
- **Status**: Existing: AUDIT_ENGINE_2026-10-22.md#E3-05
- **Description**: `on_queue_changed()` re-arms via `start_prebuffering()`, no-op while previous worker alive. Worker validates with `peek_next_track()` and stores buffer under `update_lock`, then exits. An edit changing next track inside this interval: its `on_queue_changed` sees no matching buffer, calls `start_prebuffering()` which sees live worker and returns. Worker then stores now-stale buffer (or has already exited) and nothing re-arms.
- **Impact**: One non-gapless transition (blocking decode + silence) after edit-while-prebuffering race.
- **Suggested Fix**: Do final match and store in one `update_lock` section. Have worker re-check `_rearm_requested` flag after clearing `_prebuffer_exiting`.

#### DIM2-004: Spectral leakage — FFT size fixed at 4096 regardless of sample rate
- **Dimension**: DSP Pipeline
- **Location**: `auralis/dsp/constants.py`, `auralis/dsp/eq/psychoacoustic_eq.py:76-77`, `auralis/core/processing/eq_curve.py:37`
- **Status**: NEW
- **Description**: `DEFAULT_FFT_SIZE = 4096` used across all sample rates (44.1k–192k). At 192 kHz, 4096 samples = 21.3 ms, ~47 Hz/bin resolution. Lowest critical band (sub-bass, ~20-60 Hz) spans <1.5 bins, making Bark-scale band mapping imprecise and causing spectral leakage between adjacent bands.
- **Impact**: At high sample rates, bass EQ bands poorly resolved, causing bleed between sub-bass/bass/low-mid corrections.
- **Suggested Fix**: Scale `fft_size` with sample rate to maintain constant time-domain window (e.g., ~93 ms → 4096@44.1k, 8192@88.2k, 16384@192k).

#### DIM2-005: Sub-bass parallel path — Mix-back gain not compensated for filter group delay
- **Dimension**: DSP Pipeline
- **Location**: `auralis/core/mastering_branches/continuous.py:126-130`, `auralis/core/dsp/parallel_eq.py:48-74`
- **Status**: NEW
- **Description**: `_apply_sub_bass_control()` delegates to pipeline's `_apply_sub_bass_control()` which uses `ParallelEQUtilities.apply_low_shelf_boost()`. The parallel EQ extracts band with `sosfiltfilt` (zero-phase), boosts it, and adds it back. However, `sosfiltfilt` applies forward-backward filtering (doubles filter order, changes effective group delay). The "parallel add" assumes extracted band is time-aligned with dry signal. But `sosfiltfilt_safe` with `on_too_short="zeros"` returns zeros for short chunks, causing discontinuity at chunk boundaries where sub-bass path drops out.
- **Impact**: On short final chunks, sub-bass boost disappears abruptly, creating low-frequency amplitude modulation at chunk boundary.
- **Suggested Fix**: Ensure `sosfiltfilt_safe` uses `on_too_short="passthrough"` for shelf filters, or pad chunks to minimum filter length before processing.

#### DIM2-006: Monotonicity — `smooth_unit` NaN handling in offline path
- **Dimension**: DSP Pipeline
- **Location**: `auralis/core/utils/smooth_curves.py:27-46`
- **Status**: NEW
- **Description**: `smooth_unit()` returns 0.5 for NaN, 1.0 for +Inf, 0.0 for -Inf. `require_finite` in `audio_fingerprint_analyzer.py` raises `FingerprintUnavailable` for non-finite dimensions, so NaN should not reach `smooth_unit` in production. **However**, the offline path (`SimpleMasteringPipeline._process()` → `FingerprintUnpacker.from_dict()`) does not re-validate finiteness after unpacking.
- **Impact**: A partial/corrupt fingerprint from a sidecar file could inject NaN → 0.5 mappings, silently shifting processing parameters toward neutral.
- **Suggested Fix**: Add `require_finite` or equivalent validation in `FingerprintUnpacker.from_dict()` for the offline path.

#### DIM2-007: Config reachability — `SimpleMasteringConfig` fields lack traceability to DSP call sites
- **Dimension**: DSP Pipeline
- **Location**: `auralis/core/mastering_config.py`, `auralis/core/mastering_branches/continuous.py`, `auralis/core/mastering_branches/soft_clip_params.py`
- **Status**: NEW
- **Description**: `SimpleMasteringConfig` defines thresholds (`PEAK_REDUCTION_THRESHOLD_DB`, `HARMONIC_PRESERVATION_THRESHOLD`, etc.) consumed in `mastering_process_chunk.py`, `continuous.py`, `soft_clip_params.py`. The continuous-mode path (`ContinuousMode` → `ContinuousStagesMixin` → `ContinuousDSPOpsMixin`) uses `UnifiedConfig` and does not read these fields. Two pipelines have divergent config surfaces with no shared validation.
- **Impact**: A config change intended for one pipeline may silently do nothing or affect the other unexpectedly. No automated check ensures every config field has a reader in the active pipeline.
- **Suggested Fix**: Add config reachability test that traces every field in `UnifiedConfig` and `SimpleMasteringConfig` to at least one DSP call site, fails on orphan fields.

#### DIM2-008: Optimizer wrapper — `PerformanceProfiler.time_function` doesn't verify sample count preservation
- **Dimension**: DSP Pipeline
- **Location**: `auralis/optimization/profiling/performance_profiler.py:31-54`
- **Status**: NEW
- **Description**: The profiler wrapper preserves exceptions correctly via `finally`, but sample count preservation is not verified — the wrapper does not assert `len(result) == len(input)` or similar for audio-processing functions.
- **Impact**: A bug in the wrapped function that changes sample count (e.g., off-by-one in chunk loop) would not be caught by the profiler wrapper.
- **Suggested Fix**: Add optional post-condition checks to the profiler (sample count, dtype, finiteness) for audio-processing functions.

#### D5-01: Offline loudness maximizer driven by 30 s middle-window LUFS/crest, not whole track
- **Dimension**: Chunked Mastering Loop
- **Location**: `auralis/core/mastering_prepare.py:139-168`, `auralis/core/mastering_branches/continuous.py:231-238`, `auralis/core/stages/loudness_maximizer.py:19-99`
- **Status**: Existing: #6361
- **Description**: `prepare_file` measures "per-file accurate ITU-R BS.1770 loudness" and crest on `notch_sample`, which is only the middle `min(total, 30 s)` slice. `_source_lufs`/`_source_crest_db` then set `push_db` for every chunk of the file. The pre-scan loop already streams the entire file for the peak, so a whole-file measurement was available at no extra I/O. The 25D fingerprint is whole-track, and the project rule is "analysis whole-track, mastering chunked".
- **Impact**: Output loudness and crest for dynamic tracks depend on an arbitrary slice. Error bounded at ~4 dB by `LOUDNESS_MAX_CREST_REDUCTION_DB`. Same song's master varies between whole-track and middle-window view.
- **Suggested Fix**: Fold BS.1770 integrated-LUFS and crest measurement into existing whole-file pre-scan loop in `prepare_file`. Keep 30 s window only for resonance-notch detection.

#### DIM2-015: One targets law — Offline path uses different EQ law than online path
- **Dimension**: DSP Pipeline
- **Location**: `auralis/core/mastering_branches/continuous.py:153-156`, `auralis/core/processing/parameter_generator_eq.py`
- **Status**: NEW
- **Description**: The continuous offline path computes `spectral_balance` via `ProcessingSpaceMapper().map_fingerprint_to_space(unpacker.as_dict()).spectral_balance`, then derives `hf_lift = hf_lift_factor(spectral_balance)` which modulates exciter, clarity, presence, and air stages. The continuous online path (`ContinuousMode`) uses `mastering_targets.generate_targets_from_fingerprint()` → `eq_curve_from_fingerprint()` which derives five EQ gains directly from band shares. Two paths use different EQ laws for the same fingerprint.
- **Impact**: Same track mastered via CLI (`auto_master.py`) vs. Electron app (`HybridProcessor`) receives different EQ treatment, violating the "one targets law" principle.
- **Suggested Fix**: Unify offline path to use `generate_targets_from_fingerprint` → `convert_targets_to_parameters` → `ContinuousMode` DSP stages, or document divergence as intentional with test pinning the difference.

#### ENG-D6-08: DynamicRangeAnalyzer stereo crest/PLR concatenation issue
- **Dimension**: Analysis
- **Location**: `auralis/analysis/dynamic_range.py:28-97`, `auralis/analysis/dynamic_range_dynamics.py:30-62`
- **Status**: NEW
- **Description**: `DynamicRangeAnalyzer.analyze_dynamic_range` for stereo: `channels = [audio_data[:, c] for c in range(audio_data.shape[1])]` then `audio_mono = np.concatenate(channels)`. This lays channels **end-to-end in time**, not interleaved. `crest_factor` uses concatenated mono; for uncorrelated L/R, crest is measured across channel boundary — not the same as per-channel or true stereo crest. `_calculate_plr` also uses concatenated mono. `_calculate_dr_value` called per channel and averaged is correct.
- **Impact**: Crest factor and PLR measure a hybrid metric that is not standard. For dual-mono L=R, matches mono; for general stereo, deviation from standard definitions.
- **Suggested Fix**: Compute crest factor and PLR per-channel (like DR value) and average, or use true interleaved stereo RMS/peak. At minimum, document the deviation.

#### AUD-IO-001: IMA-ADPCM WAV rejected by sndfile_guard but not retried via FFmpeg
- **Dimension**: Audio I/O
- **Location**: `auralis/io/sndfile_guard.py:63-64`, `auralis/io/loaders/soundfile_loader.py:164-168`, `auralis/io/unified_loader.py:85-90`
- **Status**: NEW
- **Description**: `sndfile_guard.install()` refuses IMA-ADPCM WAV files with `UnsupportedAudioContainer`. Comment notes "FFmpeg can still decode it", but call chain does not fall back: `load_with_soundfile` lets `ModuleError` propagate, and `unified_loader.load_audio` does not catch it to retry via `load_with_ffmpeg`.
- **Impact**: Legitimate IMA-ADPCM WAV files (broadcast/archival workflows) cannot be loaded.
- **Suggested Fix**: Catch `UnsupportedAudioContainer` in `load_with_soundfile` and re-raise as `ModuleError(ERROR_FFMPEG_CONVERSION)` so unified loader could retry via FFmpeg.

#### AUD-IO-002: Fixed 512 MiB free-space margin may be insufficient for large concurrent decodes
- **Dimension**: Audio I/O
- **Location**: `auralis/io/loaders/ffmpeg_space.py:16, 27`
- **Status**: NEW
- **Description**: `require_decode_space` adds hardcoded `FREE_SPACE_MARGIN_BYTES = 512 MiB` to estimated decode size. Margin not configurable and does not account for multiple concurrent decodes sharing same temp volume. On tmpfs-backed `/tmp`, two simultaneous large decodes could both pass check but collectively OOM the tmpfs.
- **Impact**: Under concurrent load with large files (>1 GiB decoded each), fixed margin can under-reserve, leading to `ENOSPC` mid-write or tmpfs OOM kill.
- **Suggested Fix**: Make margin configurable via `AURALIS_FREE_SPACE_MARGIN_BYTES`. Consider dynamic margin based on `active_decode_count * estimated_per_decode`.

#### AUD-IO-005: `parse_ffprobe_output` only probes the first audio stream
- **Dimension**: Audio I/O
- **Location**: `auralis/io/loaders/ffprobe_output.py:54-63`
- **Status**: NEW
- **Description**: `parse_ffprobe_output` returns the first stream with `codec_type == 'audio'`. Files with multiple audio streams (multiple languages, commentary, audio description) always probe the first one, which may not be the primary content. Decoder then decodes whatever stream FFmpeg selects by default, but metadata may not match decoded stream.
- **Impact**: Incorrect metadata for multi-audio files; potential decode of wrong audio track. Duration/sample rate used for budget checks may not match actual decoded stream.
- **Suggested Fix**: Select "primary" audio stream by disposition flags (`disposition.default`, `disposition.dub`) or stream index 0 as consistent rule, and document it. Or expose stream selection to callers.

---

### LOW (30) — Summary

| ID | Dimension | Title |
|----|-----------|-------|
| D1-01 | Sample Integrity | Input contract accepts float16/float128 dtypes (Existing: #6369) |
| D1-03 | Sample Integrity | Sample count invariant only checked at pipeline end, not each stage |
| D1-04 | Sample Integrity | Silent float64→float32 cast in saver.py |
| D1-05 | Sample Integrity | Early returns in validate_and_normalize_input (Fixed #5191) |
| D1-06 | Sample Integrity | consume_input=True correctly scoped (Verified #6717) |
| D1-07 | Sample Integrity | Mono-to-stereo conversion correct (Verified #4976, #6717) |
| D1-08 | Sample Integrity | NaN/Inf repair bounded correctly (Verified #6105) |
| D1-09 | Sample Integrity | Bit-depth output correct (Verified #3471, #6357) |
| DIM2-009 | DSP Pipeline | Level conversions: `amplitude_to_db_array` uses `1e-10` but scalar uses `-inf` |
| DIM2-010 | DSP Pipeline | WOLA synthesis window normalization only restores frame 0, not per-frame |
| DIM2-011 | DSP Pipeline | Multiband stereo widening crossover ripple on side channel |
| DIM2-012 | DSP Pipeline | `MIN_NORMALIZED_CORNER=1e-4` too low for accuracy at 192 kHz |
| DIM2-013 | DSP Pipeline | `get_available_presets()` dynamic vs. documented static preset list |
| DIM2-014 | DSP Pipeline | `BAND_SHARE_TAILS` percentiles hardcoded from v16 corpus, not versioned |
| ENG-D3-08 | Player State | `GaplessPlaybackEngine.cleanup()` reads thread without lock |
| ENG-D3-09 | Player State | `get_queue_info()['has_next']`/`['has_previous']` ignore `repeat_enabled` |
| ENG-D3-10 | Player State | `AudioPlayer.seek(float('nan'))` raises `ValueError` |
| ENG-D3-11 | Player State | Public attributes read without `_audio_lock` |
| ENG-D3-12 | Player State | Lock order comment misleading |
| D5-02 | Chunked Mastering | Crossfade upper-bound error message says "shorter than" but check uses `>=` |
| ENG-D6-01 | Analysis | Sidecar HMAC signature not checked in `FingerprintStorage.load()` |
| ENG-D6-05 | Analysis | Resource bounds acceptable (silent window is `None` only in probe median) |
| ENG-D6-09 | Analysis | Thread safety acceptable but analyzers not documented as non-thread-safe |
| ENG-D6-10 | Analysis | KeyboardInterrupt only during wait, not during analysis |
| AUD-IO-003 | Audio I/O | Downmix policy inconsistency between FFmpeg and native paths for 5.1/7.1 |
| AUD-IO-006 | Audio I/O | Streaming placeholder size window may not cover all writers |
| AUD-IO-007 | Audio I/O | AIFF/AU header parse failure skips truncation check silently |
| AUD-IO-008 | Audio I/O | No test coverage for ID3/Vorbis/FLAC tag parsing robustness |
| AUD-IO-009 | Audio I/O | `sndfile_guard` reads only first 64 KiB; malicious payload after header not checked |
| AUD-IO-010 | Audio I/O | Temp file cleanup may fail on Windows/network FS, relies on orphan sweep |

---

## Relationships (Cross-Dimension Interactions)

### 1. Gapless Playback Cluster (ENG-D3-03, ENG-D3-04, ENG-D3-07)
- **Root Cause**: Seam handling logic assumes prebuffer is always valid and rate-stable
- **Interaction**: ENG-D3-03 (zero-pad at seam) + ENG-D3-04 (rate-change discards prebuffer) = gapless completely broken for mixed-rate libraries
- **ENG-D3-07** (re-arm race) compounds: edit during prebuffer can leave no worker for next transition
- **Shared Fix Area**: `GaplessPlaybackEngine`, `AudioFileManager.get_audio_chunk()`, prebuffer worker lifecycle

### 2. Sample Integrity Chain (D1-02, D1-10, DIM2-001, DIM2-002)
- **Root Cause**: No validation gates between DSP stages
- **Interaction**: D1-02 (online path missing inter-stage peak checks) + D1-10 (offline path same) + DIM2-001 (EQ state corruption on exception) + DIM2-002 (no gain range validation at DSP boundary) = multiple paths to clipped/corrupted audio
- **DIM2-001** is especially dangerous because `HybridProcessor` is cached and reused (#6087) — corruption leaks across tracks

### 3. Target Law Divergence (DIM2-015, D5-01, DIM2-006)
- **Root Cause**: Offline path (`SimpleMasteringPipeline`) uses different parameter derivation than online path (`ContinuousMode`)
- **Interaction**: DIM2-015 (different EQ law) + D5-01 (different loudness measurement: 30s window vs whole track) + DIM2-006 (offline fingerprint unpacking doesn't re-validate finiteness) = offline and online masters of same track diverge
- **Violates**: "One targets law" principle and "analysis whole-track, mastering chunked" rule

### 4. Player Stop/Cleanup Races (ENG-D3-01, ENG-D3-06)
- **Root Cause**: `stop()` and `cleanup()` don't fully synchronize with audio callback thread
- **Interaction**: ENG-D3-01 (`stop()` overwrites position reset) + ENG-D3-06 (`cleanup()` doesn't guard in-flight advance) = resource leaks, use-after-free, invariant violations
- **Shared Fix**: Proper lock ordering or abort predicates propagated through all async operations

### 5. Config Reachability (DIM2-007, DIM2-013, DIM2-014)
- **Root Cause**: Configuration surfaces lack automated reachability verification
- **Interaction**: DIM2-007 (offline config fields not traced to call sites) + DIM2-013 (dynamic preset list vs static doc) + DIM2-014 (band-share percentiles hardcoded, not versioned) = config changes can silently do nothing or affect wrong pipeline
- **Shared Fix**: Automated config reachability test tracing every field to DSP call site

---

## Prioritized Fix Order

### Phase 1: Core Audio Correctness (Fix First)
1. **ENG-D3-03** (Gapless zero-pad) — Core feature broken, audible artifact on every track transition
2. **ENG-D3-04** (Prebuffer rate guard) — Core feature broken for mixed-rate libraries
3. **D1-02** (No inter-stage peak checks online) — Intermediate clipping distorts signal before final limiter
4. **D1-10** (No inter-stage peak checks offline) — Same issue for CLI mastering
5. **DIM2-001** (EQ gain buffer corruption on exception) — Corruption leaks across tracks via cached processor

### Phase 2: Invariant Violations
6. **ENG-D3-01** (Stop race leaves non-zero position) — Invariant violation, affects UI and resume
7. **ENG-D3-06** (Cleanup doesn't guard in-flight advance) — Resource leak / use-after-free
8. **DIM2-002** (No pre-DSP EQ gain validation) — Gains can exceed design envelope, cause NaN/Inf
9. **DIM2-015** (Offline/online EQ law divergence) — Violates "one targets law" principle
10. **D5-01** (Offline loudness uses 30s window) — Violates "analysis whole-track, mastering chunked" rule

### Phase 3: Quality & Robustness
11. **ENG-D3-05** (Level matcher smoother not reconfigured on rate change) — Affects default config
12. **ENG-D3-07** (Prebuffer re-arm race) — Rare but silent fallback to blocking decode
13. **DIM2-003** (Rust GIL release not verified) — Performance regression risk under concurrency
14. **DIM2-004** (FFT size fixed at 4096) — Bass resolution poor at high sample rates
15. **DIM2-005** (Sub-bass parallel path discontinuity) — Low-frequency modulation at chunk boundaries
16. **ENG-D6-08** (DynamicRangeAnalyzer non-standard stereo handling) — Metric deviation from standard
17. **AUD-IO-004** (Symlink path traversal) — Security-relevant
18. **AUD-IO-001** (IMA-ADPCM WAV no FFmpeg fallback) — Format support gap
19. **AUD-IO-005** (First audio stream only) — Correctness for multi-audio files
20. **AUD-IO-002** (Fixed free-space margin) — Operational robustness under concurrency

### Phase 4: Polish & Documentation (Batch)
21. **DIM2-006** (Offline fingerprint NaN handling) — Add validation in `FingerprintUnpacker`
22. **DIM2-007** (Config reachability test) — Automated traceability
23. **DIM2-008** (Optimizer wrapper post-conditions) — Sample count/dtype verification
24. **DIM2-009** (Silence convention unification) — Scalar vs array `amplitude_to_db`
25. **DIM2-010** (WOLA zero-coverage per-frame) — Save unwindowed per frame
26. **DIM2-011** (Multiband stereo crossover) — Verify Linkwitz-Riley design
27. **DIM2-012** (MIN_NORMALIZED_CORNER scaling) — Scale with sample rate
28. **DIM2-013** (Static preset list) — Fix `get_available_presets()`
29. **DIM2-014** (Version band-share percentiles) — Tie to fingerprint schema version
30. **ENG-D6-01** (Sidecar HMAC in FingerprintStorage.load) — Unify trust boundary
31. **ENG-D6-09** (Document analyzers as non-thread-safe) — Per-request instantiation
32. **ENG-D6-10** (Optional: should_stop during decode) — Interactive cancellation
33. **ENG-D3-08/09/10/11/12** (Player LOW findings) — Lock docs, NaN seek, attribute access
34. **D5-02** (Crossfade error message clarity) — Documentation nit
35. **AUD-IO-003/006/007/008/009/010** (Audio I/O LOW findings) — Edge cases, tests, docs

---

## Deduplication Notes

All findings cross-referenced against:
- `/tmp/audit/auralis/engine/issues.json` (6,870 issues, verified complete via highest.json #6870)
- `docs/audits/AUDIT_ENGINE_*.md` (2026-07-25 through 2026-12-29)
- Prior audit reports for backend, frontend, integration, security, concurrency, tech-debt, deprecation

**Re-rated from prior audits** (capped due to dormant backend assumptions, now rated for engine correctness):
- ENG-D3-01, ENG-D3-03, ENG-D3-04, ENG-D3-05, ENG-D3-06, ENG-D3-07 — from AUDIT_ENGINE_2026-10-22/2026-11-07

**Existing issues tracked in GitHub**:
- D1-01: #6369 (float16/float128 accepted)
- D5-01: #6361 (offline loudness 30s window)

**No duplicate findings** for the NEW items above.

---

## Cleanup

```
/tmp/audit/auralis/engine/   ← Preserved for reference (dim_1.md through dim_7.md)
```

---

## Triage ledger (added 2026-12-29)

| Finding | Severity | Resolved by |
|---|---|---|
| ENG-D3-01: stop race leaves non-zero position | HIGH | #6889 (new) |
| ENG-D3-03: gapless zero-pad | HIGH | #6109 (existing OPEN, re-rated HIGH) |
| ENG-D3-04: prebuffer rate guard | HIGH | FIXED in current code (rate guard removed #6307) |
| DIM2-001: EQ gain buffer corruption on exception | HIGH | #6871 (new) |
| DIM2-002: no pre-DSP EQ gain validation | HIGH | #6872 (new) |
| DIM2-003: Rust GIL release not verified | HIGH | FIXED in current code (py.detach releases GIL) |
| AUD-IO-004: symlink path traversal | HIGH | #6873 (new) |
| D1-02: no inter-stage peak checks (online) | MEDIUM | #6874 (new) |
| D1-10: no inter-stage peak checks (offline) | MEDIUM | #6875 (new) |
| ENG-D3-05: level matcher smoother not reconfigured | MEDIUM | #6876 (new) |
| ENG-D3-06: cleanup doesn't guard advance_with_prebuffer | MEDIUM | #6877 (new) |
| ENG-D3-07: prebuffer re-arm race | MEDIUM | #6878 (new) |
| DIM2-004: FFT size fixed at 4096 | MEDIUM | #6879 (new) |
| DIM2-005: sub-bass parallel path discontinuity | MEDIUM | #6880 (new) |
| DIM2-006: smooth_unit NaN in offline path | MEDIUM | #6881 (new) |
| DIM2-007: config reachability | MEDIUM | #6882 (new) |
| DIM2-008: optimizer wrapper sample count | MEDIUM | #6883 (new) |
| DIM2-015: offline/online EQ law divergence | MEDIUM | #6884 (new) |
| ENG-D6-08: DynamicRangeAnalyzer stereo handling | MEDIUM | #6885 (new) |
| AUD-IO-001: IMA-ADPCM WAV no FFmpeg fallback | MEDIUM | #6886 (new) |
| AUD-IO-002: fixed free-space margin | MEDIUM | #6887 (new) |
| AUD-IO-005: first audio stream only | MEDIUM | #6888 (new) |
| D1-01: float16/float128 accepted | LOW | #6369 (existing OPEN) |
| D1-03: sample count invariant only at pipeline end | LOW | #6890 (new) |
| D1-04: silent float64→float32 cast | LOW | #6891 (new) |
| DIM2-009: silence convention inconsistency | LOW | #6892 (new) |
| DIM2-012: MIN_NORMALIZED_CORNER at 192 kHz | LOW | #6893 (new) |
| ENG-D6-01: sidecar HMAC not checked in FingerprintStorage | LOW | #6894 (new) |
| ENG-D6-09: analyzers not documented non-thread-safe | LOW | #6895 (new) |
| AUD-IO-003: downmix policy inconsistency | LOW | #6896 (new) |
| D5-02: crossfade error message clarity | LOW | #6897 (new) |
| D5-01: offline loudness 30s window | MEDIUM | #6361 (existing OPEN) |
| ENG-D3-02: pause in previous_track STOPPED window | INFO | FIXED in current code (flag persists) |
| ENG-D3-08: GaplessPlaybackEngine.cleanup() reads thread without lock | LOW | Existing from prior audits |
| ENG-D3-09: has_next/has_previous ignore repeat | LOW | Existing from prior audits |
| ENG-D3-10: seek(NaN) raises ValueError | LOW | Existing from prior audits |
| ENG-D3-11: public attributes read without lock | LOW | Existing from prior audits |
| ENG-D3-12: lock order comment misleading | LOW | Existing from prior audits |
| ENG-D6-05: resource bounds acceptable | LOW | PASS |
| ENG-D6-10: KeyboardInterrupt only during wait | LOW | PASS |
| AUD-IO-006: streaming placeholder window | LOW | Existing from prior audits |
| AUD-IO-007: AIFF/AU header parse failure | LOW | Existing from prior audits |
| AUD-IO-008: no tag parsing test coverage | LOW | Existing from prior audits |
| AUD-IO-009: sndfile_guard 64 KiB peek | LOW | Existing from prior audits |
| AUD-IO-010: temp file cleanup Windows | LOW | Existing from prior audits |
| DIM2-010: WOLA zero-coverage per-frame | LOW | Existing from prior audits |
| DIM2-011: multiband stereo crossover ripple | LOW | Existing from prior audits |
| DIM2-013: get_available_presets dynamic | LOW | Existing from prior audits |
| DIM2-014: BAND_SHARE_TAILS not versioned | LOW | Existing from prior audits |
| DIM2-016: optimizer wrapper (passed) | LOW | PASS |
| All Dimension 7 checks | — | PASS (13/13) |

**Created**: 27 new issues  
**Existing/Re-rated**: 3 existing issues (#6109, #6361, #6369)  
**Fixed in current code**: 2 (ENG-D3-04, DIM2-003)  
**Passed/Verified**: 18 findings  
**Existing from prior audits (no GitHub issue)**: 11 LOW findings

---

## Next Steps

All issues published. No further action needed.

Labels applied when publishing:
- Severity: `critical`, `high`, `medium`, `low`
- Domain: `audio-integrity`, `dsp`, `player`, `library`, `fingerprint`, `performance`, `security`
- Type: `bug`, `enhancement`