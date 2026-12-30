---
description: "Verify the 6 audio processing invariants across the DSP pipeline (read-only, no fixes)"
argument-hint: "[<file-path> | <glob> | <git-range>]"
---

# DSP Invariant Verification

Verify all 6 audio processing invariants across the DSP pipeline. This is a **read-only** audit — it reports violations but does NOT fix them.

**Input**: `$ARGUMENTS` = optional file path, glob pattern, or git range (default: all DSP files)

## Scope

Determine scope from arguments:

- **No arguments**: Scan ALL DSP files (full verification)
- **File path** (e.g. `auralis/core/simple_mastering.py`): Scan only that file
- **Glob pattern** (e.g. `auralis/dsp/*.py`): Scan matching files
- **Git range** (e.g. `HEAD~5..HEAD`): Scan only files changed in that range via `git diff <range> --name-only`

### Default full-scope paths

| Component | Path |
|-----------|------|
| Core Pipeline | `auralis/core/hybrid_processor.py`, `auralis/core/hybrid_stage_dispatch.py` (input contract; `finish_mode_output`, the one limiter + sample-count + finite tail of every mode, #6618, `45696ce74`), `auralis/core/processing/` (the shipped app path → `mode_dispatch.py` → `ContinuousMode`), `auralis/core/mastering_branches/`, `auralis/dsp/` (stage implementations); offline CLI only (#4873): `auralis/core/simple_mastering.py`, `auralis/core/stages/` (12 stage modules + the shared `hf_budget.py` and `deficit_boost.py` helpers) |
| Optimizer wrapper | `auralis/optimization/performance_optimizer.py` — wraps `AdaptiveMode.process` at import time (#5142), so it sits in the audio path |
| DSP Modules | `auralis/dsp/eq/psychoacoustic_eq.py`, `auralis/dsp/dynamics/`, `auralis/dsp/basic.py`, `auralis/dsp/dc_blocker.py`, `auralis/dsp/utils/` (conversion, filters, loudness targets) (the old *advanced_dynamics.py* was deleted in #6201) |
| Audio I/O | `auralis/io/unified_loader.py`, `results.py`, `saver.py`, `formats.py`, `wav_sanitize.py` |
| Player RT Processing | `auralis/player/realtime/` (incl. `peak_ceiling.py`, `StreamingPeakCeiling`, #5721, `67b63aa9b`) |
| Chunked Mastering (offline CLI) | `auralis/core/mastering_chunk_loop.py`, `mastering_chunk_assembly.py`, `mastering_process_chunk.py`, `mastering_config.py` |
| Backend Chunking | `auralis-web/backend/core/chunked_processor.py` |
| Rust DSP Bindings | `vendor/auralis-dsp/src/*.rs` — since #5764 the only live binding is `compute_fingerprint` (reads audio, emits none; adapter `auralis/analysis/fingerprint/rust_fingerprint.py`). the dead Rust `process_chunks` binding and *chunk_processor.rs* were deleted in #5738 (`58e9cc87d`), so a Rust chunk path reappearing is new surface to verify |

## The 6 Invariants

### INV-1: Sample Count Preservation

**Rule**: `len(output) == len(input)` at EVERY processing stage.

**How to verify**:
- Find every function that takes audio data as input and returns audio data
- Check that no operation changes the array length: no trimming, padding, resampling, or filtering that alters length
- Watch for: `np.pad()`, `np.trim_zeros()`, `signal.resample()`, array slicing that changes length, `np.concatenate()` with extra samples
- Chunked processing: verify `sum(chunk_lengths) == total_length` after reassembly. On the backend path `total_length` is what the decoder actually yields, not the probed container duration: a lossy file's probe counts encoder priming (2112 samples for iTunes AAC, about a frame for MP3) the decoder strips, so the LAST chunk emits what the source holds and is neither padded with silence up to the probe (`chunk_segment_extraction.py`) nor tail-cut into real audio (`ChunkBoundaryManager.trim_context` keeps the core measured from its start) (#6345, `53701f202`, `tests/backend/test_chunk_short_source_6345.py`)
- Offline chunk planning folds a final remainder under `max(MIN_FINAL_CHUNK_SAMPLES, crossfade)` into the previous chunk (`next_core_samples` / `count_chunks`, #6139, `fe1273670`, pinned by `tests/auralis/core/test_short_final_remainder_6139.py`): the samples are still rendered, so counting chunks as `ceil(total / chunk)` is the stale form
- `HybridProcessor.process()` input: channels-first, non-floating or >2-D arrays raise `ValueError`, and a multichannel channels-first array is refused by name, rather than returning a silent unprocessed copy (#6118, `f227aeb83`, #6298, `b9b38d2fa`, `tests/auralis/core/test_hybrid_input_contract_6118.py`); a genuinely too-short clip still comes back as an untouched copy. `validate_and_normalize_input` ends with `remove_dc()` (causal 5 Hz high-pass, `auralis/dsp/dc_blocker.py`, #5187): length-preserving, and causal on purpose so independently rendered chunks agree at their seams
- Every mode ends in `finish_mode_output` (`auralis/core/hybrid_stage_dispatch.py`, #6618, `45696ce74`), which raises `RuntimeError` on a shape mismatch after the limiter: a mode body that re-pastes its own tail is a regression
- WAV writers: a file past 4 GiB is written as RF64 (`wav_container`) and every writer reads its frame count back (`verify_written_frames` in `auralis/io/formats.py`, #6357, `194942547`), so a lost tail raises instead of passing silently

**Pass criteria**: Every audio processing function preserves sample count, or explicitly documents why it doesn't (e.g., resampling).

### INV-2: Copy Before Modify

**Rule**: `audio.copy()` before ANY in-place NumPy operation.

**How to verify**:
- Find every function that receives an audio array parameter
- Check that it creates a copy before modifying: `output = audio.copy()` or `result = np.copy(audio)`
- In-place operations to watch for: `audio *= gain`, `audio += offset`, `audio[i] = ...`, `np.multiply(a, b, out=a)`, `audio.clip(...)` without assignment
- Views are NOT copies: `audio[::2]` creates a view, modifying the view modifies the original
- One intentional exception (#6717): `HybridProcessor._process_impl` passes `consume_input=True` to `_process_adaptive_mode`, and with `quality_gate_enabled` off `ContinuousMode.process` lets the stages overwrite that buffer (`overwrite_input` in `_apply_dsp_stages`). That buffer is the processor's own DC-blocked, validated copy, never the caller's array: a direct `_process_adaptive_mode` / `process_adaptive_mode` call defaults to `consume_input=False` and must leave its argument unchanged (`tests/auralis/core/test_whole_track_memory_6717.py`, 62e75af10). A caller's array reaching a stage under `consume_input=True` is a violation

**Pass criteria**: No function modifies its input array. All modifications happen on explicit copies.

### INV-3: Dtype Preservation

**Rule**: Audio stays `float32` or `float64` throughout — no silent casts.

**How to verify**:
- Check return types of all processing functions
- Watch for operations that change dtype: integer division `//`, mixing float32 and float64 arrays (a numpy-scalar parameter promotes float32 to float64 under NEP 50 — coerce with `float()`, #6117, `066f471c5`), `np.int16` casts mid-pipeline
- Rust DSP boundary: verify PyO3 returns match expected Python dtype
- `results.py` output formatting: verify pcm16/pcm24 conversion only happens at final output

**Pass criteria**: Audio dtype is preserved or explicitly converted with documented intent.

### INV-4: NaN/Inf Safety

**Rule**: Guards on division, log, sqrt — no NaN/Inf propagation between stages.

**How to verify**:
- Find all division operations: `/`, `np.divide()`, `1.0 / x`
- Find all log operations: `np.log()`, `np.log10()`, `np.log2()`
- Find all sqrt operations: `np.sqrt()`
- Check for guards: `np.maximum(x, epsilon)` before division, `np.clip(x, min_val, ...)` before log, `np.abs(x)` before sqrt
- Check for NaN propagation: does any stage check `np.isnan()` or `np.isinf()` in output?
- In-stage `validate_audio_finite(..., repair=True)` must pass `repair_max_fraction=MAX_IN_STAGE_REPAIR_FRACTION` (`auralis/utils/audio_validation.py`, #6105): a mostly-non-finite buffer raises `ModuleError` instead of being zeroed into silence. Only the last-boundary writers (`io/saver.py`, `player/realtime/processor.py`) repair unconditionally; `finish_mode_output` uses `repair=False` and fails fast. The streamed-decode sanitiser (`auralis/io/wav_sanitize.py`) rewrites only non-finite samples and keeps codec overshoot (#6360, `ada4fd7e4`)
- Epsilon guards use the named `AMPLITUDE_EPS` / `SILENCE_STD_THRESHOLD` in `auralis/dsp/utils/conversion.py` (#6230), not retyped literals. Scalar level maths goes through that module's `amplitude_to_db` / `db_to_amplitude` / `peak_db` / `rms_db` / `level_stats` (#6712, #6597, 45f9e29a3): `amplitude_to_db` maps a non-positive or NaN value to `silence_db`, and `crest_db` is 0.0 for silence rather than NaN. An inline `20 * np.log10(x)` / `10 ** (x / 20)` on a scalar is the stale form unless it is an array curve with a comment saying so
- Fingerprint analysis is not audio output but feeds every master: `AudioFingerprintAnalyzer` zeroes non-finite INPUT samples, `require_finite` raises `FingerprintUnavailable` for a non-finite dimension, and `rust_fingerprint_to_schema` lets a NaN `bass_mid_ratio` through to that check instead of clamping it to +60 dB (#6144, `fd712e278`)
- `validate_and_normalize_input` (`auralis/core/hybrid_stage_dispatch.py`) validates finiteness before its short-buffer and silence early returns, so a short non-finite buffer raises like a long one — regression guard: fixed in `73cc8b982` (#5191), pinned by `tests/auralis/core/test_short_buffer_nonfinite_5191.py`
- Filter corners go through `normalized_corner()` (`auralis/dsp/utils/filters.py`), which clamps only to what `butter` accepts (1e-4 to 0.99 of Nyquist) so no corner is unstable; the old 0.01 floor silently moved corners below 220 Hz at 44.1 kHz (#6300, `7a8ec0fb1`, `tests/auralis/dsp/test_eq_corner_placement_6300.py`)
- Filtering short buffers: stages call `sosfiltfilt_safe` (`auralis/dsp/utils/filters.py`); the remaining raw `sosfiltfilt(` sites degrade on short buffers instead of raising (#5736, `69e35eaa3`, pinned by `tests/auralis/core/test_tiny_final_chunk_5736.py`)

**Pass criteria**: Every potentially NaN/Inf-producing operation has a guard. No stage can pass NaN/Inf to the next.

### INV-5: Clipping Prevention

**Rule**: Audio clamped to `[-1.0, 1.0]` before output.

**How to verify**:
- Find every function that returns audio destined for output (playback, streaming, file writing)
- Check for clipping: `np.clip(audio, -1.0, 1.0)`, `audio.clip(-1.0, 1.0)`
- Inter-stage clipping: check if intermediate stages can produce values > 1.0 that accumulate
- Watch for: gain application without subsequent limiting, additive mixing without normalization
- Ceilings are sample-local: `ContinuousMode`'s final ceiling is a look-ahead `BrickWallLimiter` (`OUTPUT_PEAK_CEILING_DB` in `auralis/dsp/utils/loudness_targets.py`, #6635, `310fbf3a2`) that ramps in over the look-ahead (#5701, `de3ac4063`, #5699, `b1f25b34c`), the mode tail repeats it in `finish_mode_output`, and the real-time chain's ceilings share one `StreamingPeakCeiling` envelope carried across chunks (#5721, `67b63aa9b`). Inter-stage clipping is checked explicitly: `_check_and_reduce_peak` runs after EQ and dynamics stages at -0.5 dBFS in ContinuousMode (#6874, `6c3f163a0`), mirrored offline in `auralis/core/mastering_branches/continuous.py` (#6875, `1636dbfbe`). A per-buffer `ceiling / max(abs(buf))` multiply is a regression (the gain steps at the chunk edges)

- Offline CLI: `process_chunks` measures the real post-guard, post-crossfade peaks in a first render pass and applies one uniform `two_pass_correction_gain` (≤ 1, targets 0.99 sample peak and -0.5 dBTP) in the second (#5694, `8d0252a02`), so the final write clamp is a backstop, not the only guard. It is the only ceiling: the input-peak-keyed `apply_true_peak_guard` was deleted because it attenuated hot masters by up to 0.76 dB for nothing (#6320, `364525e69`), so a pre-render gain keyed to the INPUT peak is a regression (pinned by `tests/auralis/core/test_hot_master_no_input_peak_guard_6320.py`)
- `io/saver.py` clamps to [-1, 1] only for PCM subtypes: a float subtype keeps values past full scale on purpose, so an intermediate file does not clip what the headroom stages handle (#6316, `e44b2b9f6`). Only the final PCM/stream encode must clamp

**Pass criteria**: Final output is always clamped. Intermediate stages that can exceed [-1.0, 1.0] have downstream clamping.

### INV-6: Chunk Safety

**Rule**: True copies (not views), correct reassembly order, seams free of discontinuity — exact tiling on the backend's emitted path (no crossfade since #4642), an equal-gain crossfade over a settled overlap in the offline engine loop.

The engine-side parallel processor was deleted in #4565. Two live chunk paths remain — verify both:

**How to verify** — offline engine loop (`auralis/core/mastering_chunk_loop.py`, `auralis/core/mastering_chunk_assembly.py`, `auralis/core/mastering_process_chunk.py`):
- Each chunk is read from the file with `CROSSFADE_DURATION_SEC` of overlap (`read_chunk`) and rendered independently; no stage mutates a buffer a later chunk reuses
- Per-chunk envelopes (transient shaper, loudness limiter) restart fresh *by design*; the crossfade must outlast their settle time, enforced in `SimpleMasteringConfig.__post_init__` (#5339, `3edbd9f21`). A new per-chunk-stateful stage missing from that check is a violation
- The seam blend in `assemble_write_region` is equal-gain raised-cosine (amplitude sum 1) for this correlated overlap; equal-power sin/cos here bulges +3 dB (#4966, `f86b611e8`)
- `sum(written) == total_frames`: the final short chunk is neither zero-padded nor dropped, in the measurement pass and the render pass alike (#5694: the two passes must stay identical, and the correction one constant per file)

**How to verify** — backend processor (`auralis-web/backend/core/chunked_processor.py`, `auralis-web/backend/core/processor_pool.py`):
- Chunk reassembly: ordering is index-based, not arrival-order
- Short source: the last chunk emits the samples the source really holds; `extract_chunk_segment` pads a short chunk with silence only when it is neither the last nor the penultimate (the penultimate segment ends where the last one's content begins), and the penultimate chunk's end trim is relative to its core, not its buffer tail (#6345, #6427, `b75f14dfa`). A last chunk with no decoded audio renders as an empty segment that `render_chunk` neither encodes nor caches (`tests/backend/test_chunk_empty_last_segment_6427.py`)
- A failed or empty render falls back to `silence_fallback` (`auralis-web/backend/core/chunk_boundaries.py`, #6639, `09c352bcf`): intentional, but it must take the source's channel count and dtype, and `ChunkedAudioProcessor._dsp_fallback` marks it so it is not cached as a mastered chunk (#6444, `39f0807bd`)
- Segment tiling: each chunk is rendered with context and trimmed to a non-overlapping `CHUNK_INTERVAL` segment (`auralis-web/backend/core/chunk_file_loading.py` / `chunk_segment_extraction.py`, `auralis-web/backend/core/chunk_render.py`) — no gap, overlap or repeated samples. *chunk_crossfade.py* was deleted in #5776 (`a014ad667`); a crossfade reappearing anywhere in the emitted path is a regression of #4642 (the old helper's curve was equal-gain sin²/cos², #3878)
- No shared mutable state between concurrent workers — mastering targets read by workers must be immutable. A leased warm processor is reset before reuse (`HybridProcessor.reset_for_new_input`, called on acquire in `auralis-web/backend/core/processor_lease.py`, #6542, `1080b714b`, `tests/backend/test_warm_lease_renders_fresh_6542.py`), so a chunk rendered without pre-roll does not start from the previous stream's limiter/EQ state
- Chunk geometry comes from `auralis-web/backend/core/chunk_boundaries.py`, never a literal (`CHUNK_INTERVAL` is derived from `CHUNK_DURATION` and `OVERLAP_DURATION`, #6638, `8e077d220`; the chunk count follows the decoded length for header-less VBR MP3s, #6448, `e9539aec0`)

**Pass criteria**: Chunked processing produces the same result as whole-file processing (within floating-point tolerance), and `sum(chunk_lengths) == total_length`.

## Output Format

### Verification Report

```
| Invariant | Status | Files Checked | Violations |
|-----------|--------|---------------|------------|
| INV-1: Sample Count | PASS/FAIL | N | M |
| INV-2: Copy Before Modify | PASS/FAIL | N | M |
| INV-3: Dtype Preservation | PASS/FAIL | N | M |
| INV-4: NaN/Inf Safety | PASS/FAIL | N | M |
| INV-5: Clipping Prevention | PASS/FAIL | N | M |
| INV-6: Chunk Safety | PASS/FAIL | N | M |
```

### Per-Violation Detail

```
#### VIOLATION: <invariant> in <file>:<line-range>
- **Function**: `function_name()`
- **Issue**: <what is wrong>
- **Evidence**: <code snippet showing the violation>
- **Risk**: <what could go wrong — audio artifacts, corruption, crash>
- **Existing Issue?**: Check `gh issue list --state all` for duplicates (open-only hides closed regressions)
```

### Summary

```
## Verdict
- Total files scanned: N
- Total violations: M
- CRITICAL violations: X (these MUST be fixed before release)
- Recommendation: PASS / NEEDS ATTENTION / FAIL
```

## Rules

- **Read-only**: Do NOT modify any files. Report only.
- **Evidence-based**: Every FAIL must include a code snippet proving the violation.
- **No false positives**: If unsure, re-read surrounding code. Only report confirmed violations.
- **Acknowledge intentional exceptions**: Some operations legitimately change sample count (resampling) or dtype (final output). Note these as "intentional, not a violation."
