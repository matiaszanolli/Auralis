# Tech-Debt Audit — 2026-12-04

Fresh audit of master, run with the ten dimensions of `.claude/commands/audit-tech-debt.md`, `--depth deep`, no `--limit`. Baseline counts were captured at `387e5ad15`. Other terminals kept committing during the run, so the dimension agents read trees between `387e5ad15` and `1c872ceb3`. DB schema moved 34 -> 35 with #6411 in that window. The comparison column is the 2026-11-17 report.

## Executive Summary

**97 open findings: 0 CRITICAL, 0 HIGH, 1 MEDIUM, 96 LOW.** The dimension agents reported 107. Six were merged as cross-dimension duplicates (see "Merge log"). Four were fixed during the run, and one MEDIUM was partly fixed and downgraded to a LOW residue (see "Fixed during this run").

| Dim | Name | Raw | Open | Notes |
|---|---|---|---|---|
| 1 | Stale Markers | 2 | 0 | The 3 genuine src markers cite OPEN #5484/#5098/#6721, matching CLAUDE.md. Both findings (stale prose citing closed #3892/#3807) were fixed in `a80acde09`. |
| 2 | Dead Code & Unused Surface | 14 | 14 | `ruff` F401/F811/F841/F821 = 0, no unused `type: ignore`, `cargo check` clean. The debt is helpers orphaned by the last two weeks' fixes, plus two route-only islands (TD2-13, TD2-14) that need a product decision. |
| 3 | Logic Duplication | 13 | 13 (1 MEDIUM) | **TD3-01 MEDIUM**: the on-demand fingerprint path stores through `add()`, which lacks the #6095/#6524/#6558/#3306 guards `upsert()` carries. TD3-02 (MEDIUM) was fixed in-run, leaving a LOW residue. Most of the rest is frontend copy-paste. |
| 4 | Magic Numbers & Hardcoded Constants | 11 | 8 | The #6636 sample-rate sweep held. Chunk geometry has no bypass. The debt is the retyped -0.3 dBFS ceiling, hand-rolled env parsing and three processor-cache caps. |
| 5 | Stub & Placeholder Implementations | 5 | 4 | `NotImplementedError`/`todo!()`/`unimplemented!()` = 0. All 721 mixin host hooks have a provider. What is left is inert-but-wired surface. |
| 6 | Test Hygiene | 9 | 7 | No unconditional skip or `xfail`, and no skip guards a closed CRITICAL/HIGH. The always-skipping single-chunk invariant and the naive chunk-count assertion were fixed in `2c19b9f22`. |
| 7 | Stale Documentation & Comments | 20 | 18 | The path gate is clean and versions agree. The debt is symbol-level comment rot, plus `WEBSOCKET_API.md` lagging the emitted payloads. |
| 8 | Backwards-Compat Cruft & No-Variants | 11 | 11 | No live base+variant pair. The new debt is compat shims for a single-version desktop app (`tracks` alias, "older backend" fields) and a ~3.5k-line dead search cluster. |
| 9 | File / Function / Module Complexity | 10 | 10 | Python files >300 LOC: 9 -> 0, and the #5839 nesting guard passes. Debt has moved to function length (48 Python functions >100 lines) and to 37 slack ratchet ceilings. |
| 10 | Audit-Finding Rot | 12 | 12 | All 510 `#N` citations resolve and every "still open" claim is true. Root cause of most: the `/audit-sync` BASELINE is 419 commits behind. |
| | **Total** | **107** | **97** | |

**Direction vs 2026-11-17.** The mechanical census kept improving.
- Python files over 300 LOC are 9 -> 0.
- `NotImplementedError` is 0.
- `'any'` in shipped TS is 0.
- No skip is unconditional.
- Both previous MEDIUM duplication fixes (#6596, #6597) held.
- The previous TD6-01 MEDIUM (#6598) is fixed.

Most of what is new is fallout from fast recent work:
- Helpers orphaned by #6468/#6693/#6717.
- Compat aliases added by #6485.
- Comments naming finders deleted in #6610 and selectors deleted on 2026-11-17.
- Skill files describing code that moved after the last `/audit-sync`.

There is no HIGH. No duplicated DSP scaffolding pair drops `audio.copy()` or a sample-count guard, and no magic constant would truncate audio under documented use.

**One MEDIUM, by promotion rule (divergent bug-fix history):** TD3-01. It has a correctness flavour (a fingerprint can be stored against the wrong track, or with a sentinel value, on the on-demand path), so route it to `/audit-engine` / `/audit-backend` as Related.

## Fixed during this run

`36b7586fb`, `a80acde09` and `2b43da8fa` are on origin. `2c19b9f22` is committed locally, not pushed.

- **TD1-01: `helpers.py` docstring calls a live module "dead" and cites a closed issue** (Stale Markers): fixed in `a80acde09`.
- **TD1-02: Test docstrings still say the `max_trim_fraction` cap is a pending "separate concern"** (Stale Markers): fixed in `a80acde09`.
- **TD6-01: `test_single_chunk_preserves_exact_duration` can never run: its `processor` fixture is always multi-chunk** (Test Hygiene): fixed in `2c19b9f22`.
- **TD6-02: `test_chunk_count_calculation` re-derives the chunk count with the formula `content_chunk_count()` replaced, and passes only because 90 s coincides** (Test Hygiene): fixed in `2c19b9f22`.
- **TD3-02: Two ffprobe parsers with diverging `N/A` handling** (Logic Duplication, MEDIUM): the parse divergence was fixed in `2b43da8fa`. A LOW residue (the duplicated probe cap) stays open as TD3-02 below.
- **Phase 1 metric `sample_rate=44100 defaults`** (Audit-Finding Rot): after #6636 (`e6d667576`) moved every default to `DEFAULT_SAMPLE_RATE`, the literal-only grep read 4, all of them docstring examples, while the 16 real defaults were unchanged. The grep now matches both spellings and excludes docstring example lines. The metric is renamed `sample_rate default (44.1k)` (`36b7586fb`).

## Baseline Snapshot

Captured at `387e5ad15` with the Phase 1 greps in `.claude/commands/audit-tech-debt.md`. The labels follow the #4564 metric notes.

| Metric | 2026-12-04 | 2026-11-17 | Read it as |
|---|---|---|---|
| markers, genuine (src) | 3 | 1 | `TODO(#5484)`, `TODO(#5098)` and `TODO(#6721)`, all OPEN and 11-79 days old. The +2 is prose deferrals turned into markers (#6599/#6600) and #6356 handing its marker to #6721. CLAUDE.md principle 5's "3" holds. |
| markers, genuine (tests/) | 0 | 0 | None cites a closed issue. |
| markers, raw (pre-filter) | 6 | 4 | Diagnostic only. The gap of 3 is `XXXXXXXX.bak` temp names (2) and a `0.xxxxxxxx` test string. |
| prose deferrals (non-test) | 10 | 11 | All read. None is an untracked deferral. The `ffmpeg_probe.py` bundling note is tracked by OPEN #6180 (it cites the label `SEC-M2`). See TD10-08 on the metric note. |
| NotImplementedError | 0 | 0 | As the metric note expects. |
| type: ignore (py) | 51 | 48 | `mypy --warn-unused-ignores` reports none unused. 10 are the `[override]` ignores behind TD5-04. |
| @ts-ignore/@ts-expect-error | 42 | 30 | 0 in shipped code, and 12 hits are prose (TD10-09). |
| 'any' non-test (ts) | 0 | 0 | Clean. |
| 'any' raw incl. tests (ts) | 538 | 515 | Trend continuity only. |
| skipped tests (py) | 19 | 31 | 17 conditional `skipif` plus 2 string literals in a fixture. 0 unconditional skips and 0 `xfail` (TD10-07). |
| skipped tests (ts) | 0 | 0 | Confirmed with a wider grep. |
| py files >300 LOC | 0 | 9 | Every previous TD9 split target is enrolled in `loc-ceilings.json`, and none regrew. |
| ts/tsx files >300 LOC | 75 | 73 | 77 at `1c872ceb3`. 1 is shipped: `CozyLibraryView.tsx` (335, OPEN #6413). The rest are tests and mocks (TD9-10). |
| allow(dead_code) (rust) | 0 | 0 | Clean. Two `#[cfg(test)]`-only items are TD2-08. |
| sample_rate default (44.1k) | 16 | 20 (= 16) | **A drift indicator, not a debt count** (#4924). Flat: the same 16 files, with zero new sites. The 2026-11-17 figure of 20 included 4 docstring examples that the fixed grep (`36b7586fb`) excludes. #6636 only renamed the literal to `DEFAULT_SAMPLE_RATE`. |

## Top 10 Quick Wins

| # | ID | Effort | Win |
|---|---|---|---|
| 1 | TD3-01 | small | The one MEDIUM. Route `FingerprintGenerator` through `upsert()` and check its result, then delete or narrow `add()`. This puts the #6095/#6524/#6558/#3306 guards on the on-demand path. |
| 2 | TD9-01 | trivial | `check_loc_ratchet.py --update` reclaims 218 lines of silent regrowth room across 37 ceilings. Run it once the two files with parallel-session WIP settle (see Deferred). |
| 3 | TD7-09 | small | `album_id` is missing from `TrackPayload` and `WEBSOCKET_API.md`, so `queue_changed` drops a field `player_state` carries. |
| 4 | TD7-10 | small | `WEBSOCKET_API.md` lists `fingerprint_progress` statuses the backend never sends. |
| 5 | TD2-01, TD2-02 | trivial | Delete `_raise_if_dsp_fallback`/`DspFallbackError` (orphaned by #6468) and `fingerprint_store_maintenance.delete_entry` (orphaned by #6693). |
| 6 | TD4-01 | trivial | Two modules retype -0.3 dBFS instead of importing `OUTPUT_PEAK_CEILING_DB` (a sibling #6635 missed). |
| 7 | TD8-01 | trivial | Drop the `SetQueueRequest.tracks` alias that only tests send. |
| 8 | TD10-12 | small | Re-run `/audit-sync`. The BASELINE is 419 commits behind, and this clears TD10-03/04/05 at once. |
| 9 | TD10-06 | trivial | The `tech-debt` label dump in Phase 1 uses `--limit 500` while 745 such issues exist, so dedup silently misses a third of them. |
| 10 | TD6-09 | trivial | `pytest-baseline.json` is empty but reports `failedTests: 147` (absorbs TD7-19). |

## Top 5 Medium Investments

| # | ID | Effort | Investment |
|---|---|---|---|
| 1 | TD8-02 | small, ~3.5k lines | Delete the dead `components/library/SearchBar.tsx` and the unmounted `Search/` GlobalSearch cluster with its tests, next to the live search. |
| 2 | TD2-13 | medium, ~1,440 lines | The mastering-recommendation subsystem behind `GET /api/player/mastering/recommendation/{id}` has no caller in the repo. Ship it or delete it (product decision). |
| 3 | TD2-14 | large | The `/api/processing` job API, `/api/files/upload`, `/api/audio/formats` and `/api/library/refresh-references` have no frontend or desktop client. Ship them or delete them (product decision). |
| 4 | TD3-07 | medium | Collapse the six Create/Edit playlist dialog file pairs into one dialog with a mode. |
| 5 | TD9-02, TD9-03, TD9-04 | small to medium | Extract the three longest Python functions: `setup_routers` (238 lines of 15 pasted blocks, into a table loop), `upload_files` (198, into per-file steps) and `stream_normal_audio` (215, whose deferral issue #5032 is closed). |

## Merge log

Six cross-dimension duplicates were folded. Each kept finding carries a **Merged** line naming the copy it absorbed.

| Dropped | Kept | Why |
|---|---|---|
| TD4-09 (`max_page_count` "~4GB") | TD7-02 | Comment drift. Dim 7 also found the direction is wrong. |
| TD4-10 (Rust `TG_WIN` comment) | TD7-03 | Comment drift, not a tunable. |
| TD7-04 (chunk budget cites `SimpleChunkCache`) | TD4-08 | The finding is the bare 512 MB constant whose rationale is deleted code. |
| TD5-03 (no-op `HybridProcessor.close()`) | TD8-03 | Same chain. TD8-03 carries the regression of #4744. |
| TD7-19 (`pytest-baseline.json` metadata) | TD6-09 | Test-gate hygiene. |
| TD4-06 (k-NN count retyped in `album_target`) | TD2-04 | The module has no production importer, so deleting it removes the retype. |

TD4-03 (`_PROCESSOR_CACHE_MAX` 8 vs 32) and TD3-11 (two `ProcessorCacheKey` types) both touch `streamlined_processor_cache.py` but are different defects, so both stay. TD8-10's 13 breadcrumb sites do not overlap Dim 7's comment findings.

## Findings

### HIGH (0)

None.
### MEDIUM (1)

#### Dimension 3: Logic Duplication

##### TD3-01: Fingerprint persistence exists twice; the on-demand queue's `add()` path lacks the guards the batch path's `upsert()` path earned
- **Severity**: MEDIUM (promotion row: duplicated logic with divergent bug-fix history; #6095, #6524, #6558 and #3306 each landed on the extractor/upsert path only)
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/backend/analysis/fingerprint_generator.py:85-141` (`get_or_generate`, store step at `:130-139`) and `auralis/library/repositories/fingerprint_crud_mixin.py:36-118` (`add` / `update`) vs `auralis/services/fingerprint_extractor.py:67-135,217-238` (`extract_and_store`, `_prepare_for_storage`) and `auralis/library/repositories/fingerprint_upsert_mixin.py:48-80`
- **Status**: NEW (adjacent to closed #5918, which fixed the generator's `_record_to_dict` copy of the same 25-column read)
- **Age**: `fingerprint_repo.add` call from `8a8bd5a4c` 2026-02-21; the upsert-side guards are #6095 (`326e43923` 2026-10-26), #6524 (`bd7b6f4e6` 2026-11-23), #6558
- **Effort**: small
- **Description**: Two classes run the same "compute the windowed fingerprint, then persist it" flow. Both compute through `compute_windowed_fingerprint`, but they persist through different repository methods. `FingerprintExtractor.extract_and_store` (batch workers) validates and stores through `FingerprintUpsertMixin.upsert`: it strips non-dimension keys and rejects a vector with fewer than 25 dimensions (`_prepare_for_storage`, #3306), re-stats the file and raises `AudioChangedDuringAnalysis` if it changed during analysis (#6558), passes `expected_filepath=` so a reused track id cannot receive another file's fingerprint (#6095), and `upsert` whitelists column names (#2286) and refuses the claim sentinel `lufs == -100.0` (#6524). `FingerprintGenerator.get_or_generate` (the on-demand `FingerprintQueue`, wired at `config/startup/fingerprint.py:81-109`) persists through the older ORM `FingerprintCrudMixin.add(track_id, fingerprint_data)`, which does `TrackFingerprint(track_id=..., **fingerprint_data)` and has none of those four guards. It also ignores `add()`'s return value: a failed write (returns `None`) still logs "Generated and cached fingerprint".
- **Evidence**:
  - `fingerprint_generator.py:136-137`: `await asyncio.to_thread(fingerprint_repo.add, track_id, fingerprint_data)` then `logger.info(f"✅ Generated and cached fingerprint ...")` regardless of the result.
  - `fingerprint_crud_mixin.py:62-66`: `fingerprint = TrackFingerprint(track_id=track_id, fingerprint_version=FINGERPRINT_ALGORITHM_VERSION, **fingerprint_data)` (no completeness, whitelist, sentinel or filepath check).
  - `fingerprint_extractor.py:106-116`: the stat-before / stat-after comparison, then `self.fingerprint_repo.upsert(track_id, fingerprint, expected_filepath=filepath)`.
  - `FingerprintCrudMixin.add/update` have exactly one production caller (the generator, line 136); the 20+ other callers are tests (`tests/.../test_similarity_system.py:88`, `test_knn_build_keyset_5747.py:39`, load-stress fixtures).
- **Impact**: any fix to "what a storable fingerprint is" has to be made in two places and one has already been missed four times. Concretely, a slow on-demand extraction that outlives a library reset can store a fingerprint on a reused track id (the #6095 hazard), and a `lufs == -100.0` or partial dict reaches the table through `add()`.
- **Siblings**: `auralis/analysis/fingerprint/fingerprint_service.py:258-286` (a third wrapper, `_compute_fingerprint` + `upsert`, used by the player) and `auralis-web/backend/core/fingerprint_loading.py:213-260` (Tier 3 extraction); both already go through `upsert`.
- **Related**: `/audit-concurrency` for the reused-track-id window; `/audit-engine` for the ignored `add()` return. Different from open #6403 (repository rollback/expunge scaffolding).
- **Suggested Fix**: in `fingerprint_generator.py:136` call `fingerprint_repo.upsert(track_id, fingerprint_data, expected_filepath=filepath)` and check its return, as `FingerprintExtractor` does; move `FingerprintExtractor._prepare_for_storage` (completeness + key strip) to a function in `auralis/analysis/fingerprint/schema.py` and call it from both. Then delete `FingerprintCrudMixin.add`/`update` and repoint the test fixtures at `upsert` (or keep a test-only `add` inside `tests/` fixtures), so `auralis/library/repositories/fingerprint_upsert_mixin.py` is the one write path.
### LOW (96)

#### Dimension 2: Dead Code & Unused Surface

##### TD2-01: `_raise_if_dsp_fallback` and `DspFallbackError` were orphaned by the #6468 deletion (zero references anywhere)
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis-web/backend/core/chunk_stream_state.py:46-55`
- **Status**: NEW
- **Age**: `7915875c3` 2026-12-04 (deleted `get_wav_chunk_path`, the only caller); function added by `ab415133f` 2026-11-20 (#6444)
- **Effort**: trivial
- **Description**: `_raise_if_dsp_fallback` refused to publish a fallback render as a durable cache entry. Its only caller was the `get_wav_chunk_path` pipeline that #6468 deleted. The live render path now handles fallbacks in `chunk_render_miss.py:103` (`fallback = processor._dsp_fallback`). `DspFallbackError` is raised only by the orphaned function and caught nowhere.
- **Evidence**: `grep -rnw "_raise_if_dsp_fallback\|DspFallbackError" auralis auralis-web scripts tests` returns only the two definitions and the `raise` at `chunk_stream_state.py:54` (0 test files). Quote: `def _raise_if_dsp_fallback(processor: "ChunkedAudioProcessor", chunk_index: int) -> None:`.
- **Impact**: A guard that reads as enforcing "a fallback is never persisted" while enforcing nothing. `tests/backend/test_dsp_fallback_not_persisted_6444.py` is what holds that invariant now.
- **Siblings**: TD2-02, TD2-03 (same "left by the last refactor" class).
- **Related**: #6468 (closed), #6444.
- **Suggested Fix**: Delete both. Add a 3-line check (grep for the two names) to the #6468 follow-up so the next deletion catches it.

##### TD2-02: `fingerprint_store_maintenance.delete_entry` has no caller since the #6693 extraction
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis/analysis/fingerprint/fingerprint_store_maintenance.py:25-45`
- **Status**: NEW
- **Age**: `3a9df19f4` 2026-11-20
- **Effort**: trivial
- **Description**: The extraction moved `FingerprintStorage`'s delete/sweep/clear into a maintenance module. `sweep_orphans` (`config/startup/fingerprint_store.py:15`) and `clear_all_entries` (`core/cache_cleanup.py:11`) are imported; `delete_entry` is not imported by anyone, production or test. The module docstring still advertises "deleting one entry".
- **Evidence**: `grep -rnw delete_entry auralis auralis-web scripts tests` returns the definition and its own docstring example only.
- **Impact**: A public-looking maintenance entry point with no caller and no test; it re-derives the cache path through two private `FingerprintStorage` methods, so it will also break silently if those are renamed.
- **Siblings**: TD2-01.
- **Related**: —
- **Suggested Fix**: Delete `delete_entry` and the "deleting one entry" phrase in the module docstring.

##### TD2-03: `ContinuousDspOps._normalize_chunk_loudness` is a test-only wrapper whose docstring describes a live path that no longer calls it
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis/core/processing/continuous_dsp_ops.py:156-168` (also the cross-reference at `:174` and `:219`)
- **Status**: NEW
- **Age**: `d18aaef68` 2026-11-23 (#6717 inlined the call into `_apply_final_normalization`, `:271`)
- **Effort**: small
- **Description**: Production now calls `self._chunk_loudness_gain_db(...)` directly (`:271`) and applies the gain itself. The wrapper `_normalize_chunk_loudness` (`return amplify(audio, gain_db) if gain_db else audio`) is called only by `tests/auralis/core/test_normalize_chunk_loudness_ramp_5578.py` and `test_normalize_chunk_loudness_floor_knee_6108.py` (`test_per_chunk_loudness_scale_5700.py` names it in its docstring). Its docstring ("Used only for fixed targets without `source_lufs`") reads as a production contract.
- **Evidence**: `grep -rnw _normalize_chunk_loudness auralis auralis-web` returns `:156`, the two docstring mentions and nothing else.
- **Impact**: Two test files pin the behaviour of a method production does not run, while the gain helper production does run is only covered through it. A change to the real path can pass these tests while the call-through wrapper stays green.
- **Siblings**: TD2-07 (test-only accessors).
- **Related**: —
- **Suggested Fix**: Delete the wrapper; rewrite the two tests to call `_chunk_loudness_gain_db` (assert the dB value, or apply `amplify` in the test); fix the two docstring references.

##### TD2-04: `auralis/core/processing/album_target.py` (127 lines) has no production importer; reported 2026-11-17 as TD2-07, never filed
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis/core/processing/album_target.py:1-127`; only importer `tests/auralis/core/test_album_target_3481.py`
- **Status**: NEW (the 2026-11-17 report's TD2-07 is not among issues #6608-#6616; the numbered gap is exactly TD2-07, so it was dropped at publish time)
- **Age**: `3612e400b` 2026-08-21 ("Phase 1 of #3481"); still maintained: `b39797900` 2026-11-23 edited it for the #6356 targets law
- **Effort**: small
- **Description**: `AlbumTarget`, `average_targets` and `derive_album_target` are imported by nothing in `auralis/`, `auralis-web/backend/`, `scripts/` or `tools/`. #6199 deleted `process_album` and "its unwired album-target plumbing" and left this module; there is no Phase 2.
- **Evidence**: `grep -rn "album_target" --include='*.py' auralis auralis-web scripts` -> the module's own lines only; the single test imports `derive_album_target`.
- **Impact**: Dead code is being edited by live refactors (#6356 touched it six lines) and carries a 275-line test. It reads as shipped album-consistent mastering; it is not on any audio path.
- **Siblings**: TD2-05.
- **Related**: #6199 (closed), #3481.
- **Suggested Fix**: Delete the module and its test, or file the Phase 2 wiring issue and add a `# TODO(#NNNN):` marker at the top (CLAUDE.md principle 5).
- **Merged**: also reported as TD4-06: `derive_album_target` retypes the soft k-NN neighbour count that `derive_target` owns (Dim 4); folded in here. That copy's evidence is in the dimension file.

##### TD2-05: `DynamicsSettings` and `DynamicsMode` have no production consumer; two regression files guard their clamping
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis/dsp/dynamics/settings.py:32-40,62-87` and the barrel `auralis/dsp/dynamics/__init__.py:19-28`
- **Status**: NEW
- **Age**: not determined (last touched by `fc5982d0b` 2026-11-21, a small edit that left the class in place)
- **Effort**: small
- **Description**: The live compressor takes `CompressorSettings` (`dynamics/compressor.py:16,22`, `player/realtime/auto_master.py:19,71`). `DynamicsSettings` (gate fields, `adaptation_speed`, `target_lufs`, `target_lra`, a nested `CompressorSettings`) and the `DynamicsMode` enum (`TRANSPARENT`, `MUSICAL`, `BROADCAST`, `MASTERING`, `ADAPTIVE`) are constructed only by `tests/regression/test_dynamics_settings_bounds.py` and `test_dynamics_runtime_settings.py`. vulture reports `TRANSPARENT`, `MUSICAL`, `enable_gate`, `enable_compressor` as unused for the same reason.
- **Evidence**: `grep -rnE "DynamicsSettings|DynamicsMode" auralis auralis-web scripts` -> `settings.py` and the `__init__` re-export only.
- **Impact**: `__post_init__` clamps (`gate_ratio`, `target_lra`, ...) are regression-tested as if they protected the engine; no engine input passes through them. A reader tuning dynamics will look here first.
- **Siblings**: TD2-04.
- **Related**: —
- **Suggested Fix**: Delete `DynamicsMode` and `DynamicsSettings`, drop them from the barrel, move the two tests' `CompressorSettings` clamp cases into `test_compressor_*` and delete the rest.

##### TD2-06: `auralis/optimization/` profiling is write-only: no production code reads the report
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis/optimization/profiling/performance_profiler.py:56-73` (`get_performance_report`); `auralis/optimization/performance_optimizer.py:37-40` (`shutdown`); `auralis/core/hybrid_setup.py:77,128-138`; `auralis/core/hybrid_processor.py:55,82`
- **Status**: Regression of #6124 (closed 2026-10-28, `c8f9f5804`: title said "write-only and its total_calls is wrong"; only the second half was fixed)
- **Age**: `c8f9f5804` 2026-10-28
- **Effort**: small
- **Description**: `apply_module_optimizations()` wraps `AdaptiveMode.process` in `profiler.time_function`, which appends to `timings`, `counters` and `total_time_ms` on every call. The only reader of those, `get_performance_report()`, is called by `tests/auralis/optimization/test_performance_profiler_6124.py` and nothing else. `PerformanceOptimizer.shutdown()` only logs and has no caller. `processor.performance_optimizer` (set at `hybrid_setup.py:77`, declared at `hybrid_processor.py:82`, exempted from `close()` at `:55`) is never read. Two comments in `hybrid_setup.py` still describe behaviour that was deleted in #5325: "the optimizer tracks hot methods internally" (`:133`) and "ContentAnalyzer.analyze_content caching is managed by the performance_optimizer" (`:137`).
- **Evidence**: `grep -rn "get_performance_report\|performance_optimizer\." auralis auralis-web scripts` -> definition and `hybrid_setup.py` set-up only. `scripts/check_optimization_importers.py` and a CI step (`.github/workflows/path-references.yml:64`) exist to police the importers of this package.
- **Impact**: Per-call instrumentation (lock acquire, list append, trim) on the mastering entry point whose output is never observed, plus a CI guard that protects it. CLAUDE.md calls the package LIVE (#5142); the call is live, the observation is not.
- **Siblings**: —
- **Related**: #6124 (closed), #5325 (closed), #5142.
- **Suggested Fix**: Either expose the report (a debug route or a log line at shutdown) so the profiler has a reader, or delete `auralis/optimization/` entirely, the `AdaptiveMode.process` wrap, `processor.performance_optimizer`, the test and the importer-guard script. If kept, delete `PerformanceOptimizer.shutdown` and the two stale comments.

##### TD2-07: Accessors and wrappers on live classes that only tests call
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis-web/backend/core/chunked_processor.py:183-191` (`chunk_rms_history`, `chunk_gain_history`) and `:226-228` (`_get_chunk_path`); `auralis-web/backend/core/processor_maintenance.py:74-84` (`active_processors`); `auralis/core/processing/stage_snapshot.py:189-191` (`StageJournal.snapshots`); `auralis/library/repositories/settings_repository.py:142-149` (`reset_to_defaults`); `auralis/dsp/utils/stereo.py:95` (`adjust_stereo_width`); `auralis/optimization/profiling/performance_profiler.py:56` is TD2-06 and is not repeated
- **Status**: NEW (closed #6609/#6610/#6611 deleted the previous generation; these are the remainder or the newer ones)
- **Age**: `_get_chunk_path` lost its last production caller in `7915875c3` 2026-12-04 (#6468); the rest not determined
- **Effort**: small
- **Description**: Each has zero production callers (AST name scan, then `grep -rnw`); each has test callers. Details: `_get_chunk_path` is a one-line delegator to `ChunkPathCache.get_chunk_path`; production calls `_lookup_cached_chunk`. Three proactive-buffer tests still stub it on a MagicMock (`test_proactive_buffer_cancellation_5378.py:304,335,361`, `test_proactive_buffer_offload.py:45`), so those stubs are vacuous. `SettingsRepository.reset_to_defaults` is a one-line forwarder to `reset_to_defaults_with_previous_folders` (the router uses the latter, `routers/settings.py:203`); only `tests/regression/test_detached_instance_error.py` and `tests/concurrency/test_settings_lock_all_writers_5334.py` call the forwarder. `adjust_stereo_width` is a public DSP function with four test files; production uses `adjust_stereo_width_multiband` only.
- **Evidence**: `grep -rnw "_get_chunk_path\|chunk_rms_history\|chunk_gain_history\|active_processors\|reset_to_defaults\|adjust_stereo_width" auralis auralis-web/backend` -> definitions and docstring mentions. Not flagged on purpose (self-documented as kept): `executors.get_*_executor`, `ChunkSingleFlight.in_flight`, `SeekableSource.converted`, `ConvertedWavRegistry.release_idle`, `scan_folder`, `gapless_prebuffer.has_prebuffered_track/get_prebuffered_track`, `PlaybackController.is_paused`, `snapshot_index`, `get_playback_info` (#6611 documented each as such).
- **Impact**: Each is maintenance weight and a place tests pin behaviour production does not run (same shape as TD2-03).
- **Siblings**: TD2-03.
- **Related**: #6611 (closed; decided the documented-keep set).
- **Suggested Fix**: Delete the six, repoint their tests at the real method (`_lookup_cached_chunk`, `reset_to_defaults_with_previous_folders`, `adjust_stereo_width_multiband`, `_level_manager.history`), drop the vacuous mocks.

##### TD2-08: Rust `compute_frequency_distribution` and `FrequencyBands::sum` are called only from `#[cfg(test)]`
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `vendor/auralis-dsp/src/frequency_analysis.rs:58-61,108-113`
- **Status**: NEW
- **Age**: `249c9f0ee` 2026-11-08 (#6341 made production call `accumulated_power` + `band_distribution` directly)
- **Effort**: trivial
- **Description**: The production fingerprint path (`fingerprint_compute.rs:149-153`) calls `frequency_analysis::accumulated_power` then `band_distribution`. `compute_frequency_distribution` (a two-line composition of those) is called by tests (`fingerprint_compute.rs:891-922`, `frequency_analysis.rs:149,156`); `FrequencyBands::sum` only by `frequency_analysis.rs:150`. Both are `pub` in a `pub mod`, so rustc cannot warn. The sibling `compute_bass_mid_ratio` at `fingerprint_compute.rs:84` is already marked `#[cfg(test)]`, which is the project's own precedent for this case. `allow(dead_code)` count remains 0; `cargo check --offline` has no warnings. Every other `pub fn` in the crate has a production caller.
- **Evidence**: grep split at `#[cfg(test)]` boundaries; `compute_frequency_distribution` has 0 production calls.
- **Impact**: A pub wrapper that looks like the entry point to the band analysis and is not.
- **Siblings**: closed #6615 (`AudioFingerprint::to_dict`, the same class).
- **Related**: —
- **Suggested Fix**: Mark both `#[cfg(test)]` (or move them into the test module).

##### TD2-09: Python package barrels again re-export names with no importer anywhere (production or test)
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis/analysis/__init__.py:11-26` (all 8 names); `auralis/dsp/dynamics/__init__.py` (`BrickWallLimiter`, `BrickWallLimiterSettings`, `EnvelopeFollower`, `CompressorSettings`, `DynamicsMode`); `auralis/core/processing/base/__init__.py` (`NormalizationStep`, `PeakNormalizer`, `SafetyLimiter`, `ProcessingLogger`); `auralis/io/loaders/__init__.py` (`check_ffmpeg`, `check_ffprobe`, `SUBPROCESS_TEXT_KWARGS`); `auralis/dsp/eq/__init__.py` (`apply_eq_gains`, `apply_eq_mono`); `auralis/core/config/__init__.py` (`create_preset_profiles`, `AdaptiveConfig`); `auralis/library/repositories/__init__.py` (`BaseRepository`, `FingerprintSchedulerRepository`, `ProcessingJobRepository`, `SettingsRepository`); `auralis/library/metadata_editor/__init__.py` (`MutagenFile`); `auralis/library/models/__init__.py` (`TimestampMixin`)
- **Status**: Regression of #6614 (closed 2026-11-20, `c5e1a48f4`, which pruned 46 other names and recorded "none of these barrels is a published API")
- **Age**: not determined; `core/processing/base` and `dsp/dynamics` were in #6614's candidate packages but these names survived it
- **Effort**: small
- **Description**: AST import graph over `auralis/`, `auralis-web/backend/`, `scripts/`, `tools/`, `launch-auralis-web.py` and `tests/` (relative imports resolved, `pkg.name` attribute access counted): 30 names with zero importers through the package. Consumers import the leaf modules (e.g. `adaptive_normalization.py:22-25` imports all four `base` names from `.base.normalization_step` etc.). `auralis/analysis/__init__.py` is the largest: importing `auralis.analysis` eagerly loads five analyzer modules that nobody gets through the barrel (`core/hybrid_processor.py:28` imports `.analysis` of `core`, not this one). Excluded: root `auralis/__init__.py`, `auralis/io/__init__.py` `load/save/pcm16/pcm24` (documented top-level API).
- **Evidence**: custom script; e.g. `grep -rnE "from auralis\.analysis import|from \.\.?analysis import" auralis auralis-web scripts tests` -> two hits, both `core/analysis`.
- **Impact**: Import-time edges, and a reader cannot tell which spelling is canonical.
- **Siblings**: TD2-10 (frontend barrels).
- **Related**: #6614, #6274, #6198 (closed).
- **Suggested Fix**: Prune each barrel to the names with an importer; for `auralis/analysis/__init__.py` reduce the module to its docstring (the subpackage name stays importable).

##### TD2-10: Frontend barrels re-export about 85 names that nothing imports through them
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis-web/frontend/src/hooks/library/index.ts` (12 of 14 names: `useLibraryQuery`, `useLibraryWithStats`, `useLibraryChangeSync`, `useLibraryPagination`, `useLibraryStats`, `useLibraryScan`, `useTrackSelection`, `useScanProgress`, `useArtworkRevision`, ...); `components/shared/Toast/index.ts` (9); `components/shared/MediaCard/index.ts` (9); `components/shared/ui/loaders/index.ts` (6, incl. `LoadingSpinner` and four skeletons); `hooks/fingerprint/index.ts` (6); `components/layouts/Sidebar/index.ts` (4); `hooks/player/index.ts` (4); `components/player/QueuePanel/index.ts` (3); `hooks/shared/index.ts` (3); plus `components/background`, `ContextMenu`, `EnhancementToggle`, `SimilarTracksModal`, `AlbumCharacterPane` (type names), `design-system/index.ts` (16 type-only names)
- **Status**: NEW (closed #5778 deleted 25 barrels with no importer; these barrels have importers but not for these names)
- **Age**: not determined
- **Effort**: small
- **Description**: Import graph (`@/` and relative specifiers, `import type`, re-exports): for each `export { X } from` in an `index.ts`, no non-test, non-barrel file imports `X` from that barrel, and no test does either (85 names; about 50 are runtime values, the rest are types). Real consumers deep-import (`@/hooks/library/useLibraryScan` and so on): `useLibraryScan` has 6 production importers, none through the barrel. Types in `design-system/index.ts` are public contract and can stay.
- **Evidence**: custom script `barrel.py` (scratchpad); spot check: `rg -w useLibraryStats src` -> 3 production files, all deep imports.
- **Impact**: Two import spellings per hook; the barrel hides the fact that `Toast`/`MediaCard` leaves are used only internally.
- **Siblings**: TD2-09.
- **Related**: #5778 (closed).
- **Suggested Fix**: Drop the dead names from each barrel, or (preferable for `hooks/library`) delete the barrel and let callers keep their deep imports.

##### TD2-11: About 100 KB of tracked frontend and root files have no referrer
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis-web/frontend/scripts/mui-upgrade-baseline.txt` (26 KB) and `mui-upgrade-typecheck-baseline.txt` (54 KB); `FIGMA_TOKENS_EXPORT.json` (15 KB, repo root); `auralis-web/frontend/scripts/diagnose-memory-linux.sh` and `diagnose-memory-windows.bat`; `auralis-web/frontend/public/manifest.json`; `auralis-web/frontend/.claude/issues/3487/CLOSED.md`; `master-video-audio.sh` (repo root)
- **Status**: NEW
- **Age**: baselines `68f94f458`/`1d274c167` 2026-05-25/27; Figma export `6c9da3d60` 2025-12-01; manifest `f2143dd79` 2026-07-25
- **Effort**: trivial
- **Description**: The MUI baselines are snapshots from before the MUI upgrade; `package.json` is now on `@mui/material ^9.0.1` and the upgrade epic is closed (`CLOSED.md` says "epic complete via #3737/#3738/#3739"). `git grep` finds no reference to `mui-upgrade` outside `docs/audits`. `FIGMA_TOKENS_EXPORT.json` is referenced only from `docs/archive/`. `diagnose-memory-*` appear only in archived testing docs and one old audit. `public/manifest.json` ("Auralis Browser Preview (Unsupported)") is not linked from the tracked `index.html` (only the favicon is). `master-video-audio.sh` has no referrer except itself; it wraps `auto_master.py` and may be a personal utility, so confirm before deleting.
- **Evidence**: `git grep -l -- "<name>" -- . ':!docs/audits' ':!.codebase-memory'` for each.
- **Impact**: Noise in reviews and in grep-based audits (the baselines contain stale stack traces and file paths).
- **Siblings**: closed #6616 (the previous round of tracked detritus).
- **Related**: —
- **Suggested Fix**: `git rm` the first seven; decide on `master-video-audio.sh` (move to `scripts/` with a README line, or delete).

##### TD2-12: Implicit re-exports through a neighbour module now fail mypy (`fetch_artwork.py:34`, `outbound/queue.py:15`), and `SanitizingFormatter` is re-exported for tests only
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis/utils/logging.py:250-252`; `auralis/cli/fetch_artwork.py:34`; `auralis-web/backend/websocket/outbound/queue.py:15`
- **Status**: NEW
- **Age**: `logging.py` re-export from #6534 (2026-11); `queue.py` import from `6c34d3b46` 2026-12-04 (#6483)
- **Effort**: trivial
- **Description**: `logging.py` carries `from .log_formatter import SanitizingFormatter, install_sanitizing_formatter  # noqa: E402, F401` with the comment "re-exported so callers keep importing it from here". `install_sanitizing_formatter` has one production importer going through it (`cli/fetch_artwork.py:34`) while the backend imports it from the owner (`config/bootstrap.py:152`); `SanitizingFormatter` is imported through `logging` by three tests only. `mypy auralis/ auralis-web/backend/` reports `auralis/cli/fetch_artwork.py:34: Module "auralis.utils.logging" does not explicitly export attribute "install_sanitizing_formatter"`. A second instance: `websocket/outbound/queue.py:15` does `from .player import RepeatMode, TrackPayload` but `RepeatMode` is only `from schemas import RepeatMode` inside `player.py:17`, giving `does not explicitly export attribute "RepeatMode"`.
- **Evidence**: mypy output, run 2026-12-04 with the CI command (9 errors total; these are two of them).
- **Impact**: Same "kept so callers keep importing it" class as #6684, and the type-check gate in CLAUDE.md is red because of it.
- **Siblings**: closed #6684.
- **Related**: the other 7 mypy errors are not dead-code issues: `core/job_lifecycle.py:89` (`mode: str` into a `Literal` field), `core/stream_track_resolution.py:59` (`"None" not callable`), three `dict` without type args in `core/stages/{transient_shaper,stereo_expansion,resonance_notches}.py`, and two `broadcast_typed` overload errors in `services/playback_service.py:94,96` (that file has uncommitted edits in the working tree). Owner: `/audit-backend` for the first, second and last; the stages ones are trivial annotations.
- **Suggested Fix**: Import `install_sanitizing_formatter` from `auralis.utils.log_formatter` in `fetch_artwork.py` and the three tests, delete the re-export line and its comment; import `RepeatMode` from `schemas` in `outbound/queue.py`.

##### TD2-13: The mastering-recommendation subsystem (about 1,440 lines) is reachable only from a REST route nothing in the repo calls
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: route `GET /api/player/mastering/recommendation/{track_id}` at `auralis-web/backend/routers/enhancement.py:124-125` and `routers/enhancement_recommendation.py`; behind it `services/recommendation_analysis.py` (71), `cache/recommendations_mixin.py` (99) and the `mastering_recommendations` dict in `cache/manager.py:97` / `cache/clearing_mixin.py:72,103`, `core/chunk_mastering.py` (95), `ChunkedAudioProcessor.get_mastering_recommendation`/`mastering_recommendation`/`adaptive_mastering_engine` (`chunked_processor.py:174-175,261-263`), `auralis/analysis/adaptive_mastering_engine.py` (278), `mastering_fingerprint.py` (220), `mastering_profile.py` (253), `mastering_profiles_builtin.py` (205), `mastering_recommendation.py` (114)
- **Status**: NEW (adjacent to closed #6579, which deleted the `mastering_recommendation` broadcast and left the route "no client calls")
- **Age**: not determined ("Priority 4" feature, per the handler docstring)
- **Effort**: medium
- **Description**: `rg` over `auralis-web/frontend/src`, `desktop/`, `scripts/` and `auralis/` finds no caller: the frontend has no `recommendation` symbol at all outside tests. Inside the repo `AdaptiveMasteringEngine`, `MasteringFingerprint` (7-field), `MasteringProfile*` and `MasteringRecommendation` are imported only by this chain. The audio path uses the 25D fingerprint and `mastering_target_service`, not these profiles. `MasteringFingerprint.compare` has no caller even inside the chain (`mastering_fingerprint.py:201`).
- **Evidence**: `grep -rnE "adaptive_mastering_engine|AdaptiveMasteringEngine|mastering_profile|recommend_weighted" --include='*.py' auralis auralis-web scripts` -> only the files above. Tests exist (`test_mastering_recommendation_response.py`, `test_recommendation_cache.py`, `test_recommendation_abuse_bounds_5956.py`, `test_play_does_not_spawn_recommendation_5887.py`), which keep it looking live.
- **Impact**: A second analysis stack (7-field fingerprint plus profile database) next to the 25D one, a per-track cache with its own clearing logic, and at least four closed hardening issues (#5887, #5938, #5956, #6579) spent on code whose only consumer is absent. A reader of `chunk_render.py` or the cache manager has to learn it to know it is irrelevant.
- **Siblings**: TD2-14.
- **Related**: #5708 (open, same "work done for nothing" pattern in `load_file`).
- **Suggested Fix**: Product decision: delete the route and the chain (with the four test files and the cache plumbing), or wire a UI and keep it. If deleted, the `mastering_recommendations` field, `RecommendationCacheMixin`, `AdaptiveMasteringEngine` slot on `ChunkedAudioProcessor` and `enhancement_recommendation.py` go together.

##### TD2-14: REST endpoints with no client in the repo: the `/api/processing` job API, `/api/files/upload`, `/api/audio/formats`, `/api/library/refresh-references`
- **Severity**: LOW
- **Dimension**: Dead Code & Unused Surface
- **Location**: `auralis-web/backend/routers/processing_api.py:170-179` (`/process`, `/upload-and-process`, `/job/{id}`, `/job/{id}/download`, `/job/{id}/cancel`, `/jobs`, `/queue/status`, `/presets`, `/parameters`, `/jobs/cleanup`); `routers/files.py` (`POST /api/files/upload`, `GET /api/audio/formats`); `routers/library.py` (`POST /api/library/refresh-references`)
- **Status**: NEW
- **Age**: not determined
- **Effort**: large (product decision)
- **Description**: A static scan of every `add_api_route` / `@router.<verb>` path against non-test `auralis-web/frontend/src`, `desktop/`, `scripts/` and `launch-auralis-web.py` finds no caller for these 13 routes (only the msw mocks in `frontend/src/test/mocks/handlers.ts` mention `processing/parameters`). Auralis is a single-client desktop app, so a route with no client is not a public API. The frontend has no upload code (`rg -n "FormData|upload"` finds nothing in non-test source). `refresh-references` is also reachable internally through `_refresh_reference_cloud` (`config/startup/components.py:118-138`), which makes the route redundant. Verified false positives dropped from the scan: `settings/reset` and `scan-folders` (called through `ENDPOINTS` constants in `settingsService.ts`).
- **Evidence**: `rg -n "upload-and-process|audio/formats|files/upload|refresh-references|processing/(process|jobs|job)" auralis-web/frontend/src desktop scripts` (non-test) -> no hits.
- **Impact**: This is the surface that absorbed the most hardening in the last two months (upload quota #6513/#6517/#6453, #6167, #5962, #5943, #5969, #5994, #6717 sizing for whole-track jobs) for a path no shipped UI can reach. `GET /api/processing/parameters` was just given real data by #6468 although no client reads it.
- **Siblings**: TD2-13.
- **Related**: #6374 (open, reference-mode jobs fail), #5708, #6717.
- **Suggested Fix**: Decide per route whether an external client is intended (then say so in `docs/subsystems/backend-api.md` and keep one contract test per route) or delete: `processing_api.py` plus `core/processing_engine.py` job plumbing and `files_upload*.py` are the large pieces. At minimum remove `refresh-references` (internal trigger already exists) and `/api/audio/formats`.

#### Dimension 3: Logic Duplication

##### TD3-02: The decode-budget cap on a probe is still spelled twice (residue of the ffprobe parser divergence)
- **Severity**: LOW (was MEDIUM under the divergent-fix row; the divergent parse was fixed during this run)
- **Dimension**: Logic Duplication
- **Location**: `auralis/io/loaders/ffmpeg_loader.py::_probe_or_fail` vs `auralis/io/audio_probe.py::_reject_oversize_probe`
- **Status**: Partially fixed in `2b43da8fa` (this run)
- **Age**: `_probe_audio` `b29ff6b64` 2026-02-17; `_get_info_with_ffprobe` `4e29b31a5` 2025-09-29
- **Effort**: small
- **Description**: As reported, `ffmpeg_probe._probe_audio` and `audio_probe._get_info_with_ffprobe` parsed the same ffprobe JSON by hand and handled `"N/A"` three ways. With `format.duration == "N/A"` the load path lost a valid sample rate and channel count, so `_probe_or_fail` refused a playable file as corrupted, and the info path escaped with a bare `ValueError`. Commit `2b43da8fa` moved the parse into `auralis/io/loaders/ffprobe_output.py::parse_ffprobe_output`, which both call, with regression test `tests/auralis/io/test_ffprobe_na_fields.py`. What remains is the duration and decoded-size cap. `_probe_or_fail` applies `MAX_DURATION_SECONDS` / `oversize_decode_detail` itself, while the info path goes through `_reject_oversize_probe` and `oversize_probe_detail`.
- **Evidence**: `auralis/io/loaders/ffmpeg_loader.py:67-110` (`_probe_or_fail`); `auralis/io/audio_probe.py::_reject_oversize_probe`; `auralis/io/loader.py::oversize_probe_detail` (its docstring says it is the single definition).
- **Impact**: A third spelling of "the probe says this file is out of bounds". It is the shape that let the two parsers drift.
- **Siblings**: none beyond the two named.
- **Related**: `/audit-engine` for the original N/A behaviour (fixed).
- **Suggested Fix**: Have `_probe_or_fail` call `oversize_probe_detail()` (or `_reject_oversize_probe`, moved beside it in `loader.py`), so the probe cap has one definition.

##### TD3-03: The 25 dimension names are still hand-typed as value enumerations in six places beside `DIMENSION_NAMES`
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis/core/utils/fingerprint_unpacker.py:65,117-145,208-234` (`_DIMENSION_KEYS` identity map, `as_dict`), `auralis-web/backend/core/fingerprint_loading.py:104-131`, `auralis/library/models/fingerprint.py:194-230` (`to_vector`), `auralis/analysis/fingerprint/dimension_weights.py:74-108` (`to_array`), `auralis/library/repositories/fingerprint_scheduler_repository.py:154-165`, `auralis/analysis/fingerprint/catalog.py:34`
- **Status**: NEW (adjacent to closed #5786, which derived the five *name lists* from `schema.DIMENSION_NAMES` but did not touch the value-bearing enumerations)
- **Age**: `to_vector` `1ee77eba0` 2025-10-31; `fingerprint_loading` dict `2c20bd145` 2026-10-22; `_DIMENSION_KEYS` `114b5fd5d` 2026-10-24
- **Effort**: small
- **Description**: `auralis/analysis/fingerprint/schema.py:100` is the one ordered tuple (`DIMENSION_NAMES`), and `fingerprint_generator._record_to_dict`, `routers/fingerprint_status.py:150` and `routers/albums_fingerprint.py:27` already read a row as `{name: getattr(fp, name) for name in DIMENSION_NAMES}`. Six other sites re-type all 25 names:
  - `fingerprint_unpacker._DIMENSION_KEYS` is a 25-entry map of each name to itself (`'lufs': 'lufs'` ...), used only as a membership test in `__getattr__`; `as_dict()` then re-types the 25 names a second time.
  - `fingerprint_loading.load_from_database` builds the dict as 25 literal `fp_record.<name>` lines. Its own twin, `FingerprintGenerator._record_to_dict`, was already fixed once for wrong key names (#5918, "tempo" vs `tempo_bpm`).
  - `TrackFingerprint.to_vector` and `DimensionWeights.to_array` list the 25 fields in positional order. I verified `to_array` matches `DIMENSION_NAMES` today (`True`, 25 names), but nothing enforces it; `schema.py:97` names the order as one that `to_vector` "depends on".
  - The scheduler's claim placeholder passes 25 zero kwargs.
  - `catalog.py:34` re-derives `DIMENSION_NAMES = tuple(DIMENSION_SCHEMA)`, the exact line #5786 put in `schema.py:100`.
- **Evidence**: `fingerprint_unpacker.py:208-210` `_DIMENSION_KEYS.update({'lufs': 'lufs', 'crest_db': 'crest_db', ...`; `fingerprint_loading.py:105` `'sub_bass_pct': fp_record.sub_bass_pct,`.
- **Impact**: adding or reordering a dimension is a six-file hand edit; a mis-ordered `to_vector` silently corrupts every similarity distance and K-NN graph, with no test tying it to `DIMENSION_NAMES`.
- **Siblings**: `TrackFingerprint.to_dict` (`models/fingerprint.py:134-191`) is a deliberate grouped (nested) view and stays.
- **Related**: none.
- **Suggested Fix**: in `fingerprint_unpacker.py` delete `_DIMENSION_KEYS` and test `name in FINGERPRINT_DEFAULTS` (or `DIMENSION_NAMES`), and make `as_dict()` `{k: self._get(k) for k in DIMENSION_NAMES}`; in `fingerprint_loading.py:104` use `{name: getattr(fp_record, name) for name in DIMENSION_NAMES}`; `to_vector` -> `[getattr(self, n) for n in DIMENSION_NAMES]`; `to_array` likewise; scheduler placeholder -> `**dict.fromkeys(DIMENSION_NAMES, 0.0)` with the `lufs` override; `catalog.py` imports `DIMENSION_NAMES` from `schema`. Add one test asserting `FingerprintUnpacker.as_dict()` and `TrackFingerprint.to_vector()` order equal `DIMENSION_NAMES`.

##### TD3-04: Frontend response guards live in two modules plus seven local inline guards; two are byte-identical
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/frontend/src/api/responseGuards.ts` (the canonical module, 248 lines) vs `auralis-web/frontend/src/services/api/cacheShapeGuards.ts:77-96`; local guards at `services/queueService.ts:76-77`, `services/playlistService.ts:247-248`, `hooks/fingerprint/useAlbumFingerprint.ts:139-140`, `hooks/fingerprint/useSimilarTracks.ts:39-41`, `hooks/library/useFingerprintCoverage.ts:60-66`, `components/library/EditMetadataDialog/useMetadataForm.ts:35-39`
- **Status**: NEW (recent commits #6063/#6454 moved most guards into `responseGuards.ts`; these were left)
- **Age**: `6b3207650` 2026-11-17 (#6063) added the two `added_count` copies; `cacheShapeGuards.ts` renamed in #6197
- **Effort**: small
- **Description**: `responseGuards.ts` documents itself as the one home ("New guards belong in `@/api/responseGuards`"), and its private `asObject` / `isItemArray` / `optionalListGuard` helpers are the shared vocabulary. Yet the frontend still has two guard modules and each remaining guard re-spells the same `v !== null && typeof v === 'object' && typeof (v as {...}).x === 'number'` preamble. `isAddTracksToQueueResult` (`queueService.ts:76`) and `hasNumericAddedCount` (`playlistService.ts:247`) are the same expression character for character, for the same `{added_count: number}` envelope. `cacheShapeGuards.ts` is a second guard module holding one guard (`isCacheStatsShape`) and two wire types, and it ends with an orphaned doc comment ("Unwrap a cache-endpoint response into its typed payload (#4440)") for a function that no longer exists. `services/api/__tests__/responseGuards.any.test.ts` tests `api/responseGuards.ts` from the `services/api` directory.
- **Evidence**: `queueService.ts:76-77` `const isAddTracksToQueueResult = (v: unknown): v is AddTracksToQueueResult => v !== null && typeof v === 'object' && typeof (v as { added_count?: unknown }).added_count === 'number';` and `playlistService.ts:247-248` `const hasNumericAddedCount = (v: unknown): v is { added_count: number } => v !== null && typeof v === 'object' && typeof (v as { added_count?: unknown }).added_count === 'number';`.
- **Impact**: a guard-policy change (for example rejecting arrays, which `asObject` does and the inline copies do not: `typeof [] === 'object'`) has to be made in eight places; a reader looking for "the guards" finds two modules.
- **Siblings**: `settingsService.ts:95-98` `isSettingsResponse` correctly composes `isUserSettingsShape`; it is the model the others should follow.
- **Related**: `/sync-contracts`.
- **Suggested Fix**: add `hasNumericField(key)` and `hasArrayField(key)` factories next to `optionalListGuard` in `api/responseGuards.ts` (built on `asObject`) and replace the six local guards with them (the two `added_count` guards collapse to one `hasNumericField('added_count')`). Move `CacheStats`, `CacheHealth` to `types/` and `isCacheStatsShape` into `api/responseGuards.ts`, delete `services/api/cacheShapeGuards.ts` and its orphan docblock, and move `responseGuards.any.test.ts` beside `api/responseGuards.ts`.

##### TD3-05: The repeat-mode set is declared once on the backend (#6483) but spelled three ways on the frontend
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/frontend/src/types/domain.ts:127` (`type RepeatMode = 'off' | 'all' | 'one'`), `auralis-web/frontend/src/store/slices/queueTypes.ts:15-18` (`VALID_REPEAT_MODES`, `isRepeatMode`), `auralis-web/frontend/src/hooks/player/useQueueModeMutations.ts:43` (inline `['off', 'all', 'one'].includes(mode)`)
- **Status**: NEW (the backend half is #6483, `6c34d3b46`, 2026-12-04; its message says "the frontend declares RepeatMode once in types/domain.ts since #6048")
- **Age**: `VALID_REPEAT_MODES` `095ec1182` 2026-10-22; inline tuple `55b3cf20a` 2026-11-17
- **Effort**: trivial
- **Description**: The type is a literal union, the allowlist is a separately typed `readonly RepeatMode[]` array (the compiler cannot tell if a member is missing from it), and `setRepeatMode` re-types the list again instead of calling the `isRepeatMode` guard that sits in the same store and is used by `useQueueFetch.ts:64`, `playerStateSnapshot.ts:138` and `useQueueSubscription.ts:90`. The preset mirror right above it in `domain.ts:109-122` already shows the right pattern (`ENHANCEMENT_PRESETS` const plus an `isEnhancementPreset` guard derived from it).
- **Evidence**: `useQueueModeMutations.ts:43` `if (!['off', 'all', 'one'].includes(mode)) {`.
- **Impact**: a fourth mode added to the union would pass `tsc`, be accepted by the allowlist only if someone remembers it, and be rejected by the mutation guard.
- **Siblings**: none beyond the three.
- **Related**: backend `schemas/player.py:15-18` is the matching single source.
- **Suggested Fix**: in `types/domain.ts` declare `export const REPEAT_MODES = ['off', 'all', 'one'] as const; export type RepeatMode = typeof REPEAT_MODES[number]; export const isRepeatMode = ...`; delete `VALID_REPEAT_MODES` and `isRepeatMode` from `queueTypes.ts` (keep the `queueSlice.ts:20` re-export pointing at `domain.ts`), and make `useQueueModeMutations.ts:43` call `!isRepeatMode(mode)`.

##### TD3-06: "Reference-consuming mode" is the tuple `("reference", "hybrid")` in three files, and the `"adaptive"` mode default is a bare literal at nine sites
- **Severity**: LOW (at parity today, but the tuple's own history is the divergent-fix pattern: #4735 was a write gated on `hybrid` alone while the read covered both)
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/backend/routers/processing_models.py:55-62` (`requires_reference`), `auralis-web/backend/core/job_lifecycle.py:100` (`mode in ("reference", "hybrid") and reference_path`), `auralis-web/backend/core/job_execution.py:146` (`job.mode == "reference" or job.mode == "hybrid"`); default `"adaptive"` at `core/job_models.py:52`, `core/job_lifecycle.py:74`, `core/processing_engine.py:140`, `routers/processing_models.py:28`, `routers/processing_parameters.py:54`, `core/job_execution.py:187`, `auralis/core/hybrid_processor_singleton.py:128`, `auralis/core/config/settings.py:25`, `auralis/library/models/processing_job.py:33` (DB column default)
- **Status**: NEW (the closed #6632 consolidated the *preset* default; this is the separate processing-*mode* concept)
- **Age**: `("reference","hybrid")` in job_lifecycle from `aafcd2213` 2026-07-30; predicate in `processing_models` is #5058
- **Effort**: small
- **Description**: `auralis/core/config/settings.py:17-18` is the one definition of `ProcessingMode` and `PROCESSING_MODES`, and the backend already imports `ProcessingMode` from it. The question "does this mode need a reference file" is answered by three independent spellings, one of which is a method on the request model that the other two do not call. The comment at `job_lifecycle.py:90-99` records that the write path and the read path once disagreed (#4735: `reference` jobs lost their reference path and every one raised `ValueError`).
- **Evidence**: `processing_models.py:62` `return self.mode in ("reference", "hybrid")`; `job_execution.py:146` `if job.mode == "reference" or job.mode == "hybrid":`.
- **Impact**: a fourth reference-consuming mode (or renaming one) is a three-file edit with no compiler help, on the path where a miss was previously a 100% failure.
- **Siblings**: `hybrid_processor.py:268-270` validates against `PROCESSING_MODES` correctly.
- **Related**: none.
- **Suggested Fix**: in `auralis/core/config/settings.py` add `REFERENCE_MODES: tuple[str, ...] = ("reference", "hybrid")`, `DEFAULT_PROCESSING_MODE: ProcessingMode = "adaptive"` and `def mode_uses_reference(mode: str) -> bool`; call it from `processing_models.requires_reference`, `job_lifecycle.py:100` and `job_execution.py:146`, and use `DEFAULT_PROCESSING_MODE` for the nine defaults (the DB column default stays a literal beside a comment, as `UserSettings.default_preset` does).

##### TD3-07: `CreatePlaylistDialog` and `EditPlaylistDialog` are two parallel sets of near-identical files
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/frontend/src/components/playlist/` : `CreatePlaylistDialog.tsx` / `EditPlaylistDialog.tsx` (80 / 82 lines), `CreatePlaylistFormFields.tsx` / `PlaylistFormFields.tsx` (61 / 56), `CreatePlaylistDialogActions.tsx` / `EditPlaylistDialogActions.tsx` (38 / 38), `useCreatePlaylistForm.ts` / `useEditPlaylistForm.ts` (80 / 84), `CreatePlaylistDialog.styles.ts` / `EditPlaylistDialog.styles.ts` (22 / 22), `InitialTracksInfo.tsx` / `PlaylistTrackCount.tsx` (28 / 25)
- **Status**: NEW
- **Age**: `7c5eae081` 2025-11-23 (extraction of the form fields)
- **Effort**: medium
- **Description**: Six file pairs differ only in names and in four small variation points. `diff` of the `*DialogActions` pair shows only `onCreate`/`onSave` and the labels ("Create Playlist"/"Save Changes", "Creating..."/"Saving..."). The `*.styles.ts` pair is the same two styled boxes under different export names (`TrackCountInfoBox` vs `TrackCountBox`). The `*FormFields` pair differs by the `initialTrackIds` prop and one `<InitialTracksInfo>` child. The two form hooks share `name`, `description`, `loading`, the Enter-key handler, the reset and the toast/failure plumbing and differ in the create-vs-update call, the prefill `useEffect`, and the post-create reset. The two dialog shells differ in title, the extra info child, and a `playlist` null guard. `GradientButton` / `CancelButton` and the dialog container are already shared.
- **Evidence**: `diff` of `CreatePlaylistDialogActions.tsx` vs `EditPlaylistDialogActions.tsx` is 5 changed lines (names, `onCreate`->`onSave`, two label strings).
- **Impact**: any fix to the shared form behaviour (validation, Enter handling, a11y labels, error messages through `failureMessage`) is made twice; the Edit half was untested until #6477.
- **Siblings**: `components/library/EditMetadataDialog/` has its own dialog/action layout but shares `StyledDialog`.
- **Related**: `/audit-frontend`.
- **Suggested Fix**: one `PlaylistDialog` taking `mode: 'create' | 'edit'` (or a `submitLabel`, `busyLabel`, `onSubmit` and optional `footer` slot), one `PlaylistFormFields`, one `PlaylistDialogActions({ submitLabel, busyLabel, onSubmit })`, one `usePlaylistForm({ initial, submit })`, one styles file, and a single `TrackCountNote({ text })`. Keep `CreatePlaylistDialog` / `EditPlaylistDialog` as 15-line wrappers if the import sites should not change.

##### TD3-08: The aurora "primary" button is written out eight times, and the glass status-card surface twice with its fix comment copied
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/frontend/src/components/library/Styles/Button.styles.ts:21-49` (`GradientButton`) and `:75-99` (`SaveButton`, identical after stripping comments; `SaveButton` is used only in `EditMetadataDialog.tsx:99`, `GradientButton` only in the two playlist `*DialogActions`), `components/settings/SettingsDialog.styles.ts:16-21` (`SaveButtonGradient`), inline `sx` blocks in `components/library/Details/AlbumActionButtons.tsx:41-77`, `Details/ArtistHeader.tsx:100-128`, `Details/PlaylistDetailView.tsx:100-117`, `Details/DetailError.tsx:35-52`, and the `variant="primary"` of `design-system/primitives/Button.tsx:93-107`; surface duplicate at `components/settings/FingerprintCoverageCard.tsx:51-66` and `components/settings/ScanStatusCard.tsx:60-75`
- **Status**: NEW
- **Age**: `GradientButton`/`SaveButton` `b21447340` 2025-11-23
- **Effort**: small
- **Description**: `design-system/primitives/Button` already defines the primary variant (aurora gradient, `onAccent` text, scale hover). Three further definitions exist as styled wrappers (two of them byte-identical) and four call sites pass a ~25-line `sx` that re-declares gradient, colour, padding, radius, shadow, focus ring and a *different* hover (`translateY(-2px)` + `glowMd`, versus the primitive's `scale(1.02)`). The two settings cards repeat the same 7-line glass surface sx including the identical "#6056 ... surfaceTranslucent resolves per mode (#4534)" comment, i.e. a fix applied twice.
- **Evidence**: the `GradientButton` vs `SaveButton` strip-comments diff is empty; `transform: 'translateY(-2px)'` appears in exactly the four `Details/` files.
- **Impact**: a colour-contrast or hover change to the primary button (#4534 and #6056 are both such fixes) must be applied in up to eight places and the hover feel already differs between screens.
- **Siblings**: `Button.styles.ts:55-69` `CancelButton` is single.
- **Related**: `/audit-frontend` Dim 5 (design-system adherence); dedup at merge.
- **Suggested Fix**: delete `SaveButton`; make `GradientButton` the single styled wrapper (or fold its `&:disabled` and glow into the `primary` variant in `design-system/primitives/Button.tsx`), repoint `EditMetadataDialog` and the four `Details/` `sx` blocks to `<Button variant="primary">`, and add a `GlassStatusCard` styled box in `components/settings/` for the two cards.

##### TD3-09: `formatShortcut` is implemented in the shortcut service and again as `defaultFormatShortcut` in the hook; two thin wrappers sit between them
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/frontend/src/services/keyboardShortcutsService.ts:250-282` (`formatShortcut`) vs `auralis-web/frontend/src/components/shared/useShortcutFormatting.ts:21-50` (`defaultFormatShortcut`); wrappers at `hooks/app/useKeyboardShortcuts.ts:37-38,124`
- **Status**: NEW (adjacent to closed #4556, which unified only `isMacPlatform()` and left the formatter bodies)
- **Age**: `44591440c` 2025-11-23; `bc679bd93` 2026-07-27 (#4556)
- **Effort**: trivial
- **Description**: The two bodies are the same 28 lines (modifier glyphs via `isMacPlatform()`, the same 8-entry `keyMap`, the same join rule). The app always supplies the service's formatter (`ComfortableApp.tsx:76,203` passes `formatShortcut` from `useAppKeyboard`), so the hook's default is a second copy that only the component tests exercise. `hooks/app/useKeyboardShortcuts.ts:37` and `:124` wrap the service method twice more.
- **Evidence**: both files contain `const keyMap: Record<string, string> = { ' ': 'Space', 'ArrowUp': '↑', ... 'Delete': 'Del' };`.
- **Impact**: a new key glyph (for example `Backspace`) must be added twice or the help dialog and the live labels disagree.
- **Siblings**: none.
- **Related**: none.
- **Suggested Fix**: export a pure `formatShortcut(definition)` from `keyboardShortcutsService.ts` (the method delegates to it), import it in `useShortcutFormatting.ts` as the default, and have `useKeyboardShortcuts.ts:37,124` re-export it instead of wrapping.

##### TD3-10: Four components re-paste the virtualized-grid row renderer; one of the four is dead
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/frontend/src/components/library/Items/albums/VirtualizedAlbumGrid.tsx:69-130`, `Items/albums/EraSection.tsx:122-190`, `Views/TrackGridView.tsx:66-140`, `Items/albums/AlbumGridContent.tsx:89-150` (dead)
- **Status**: NEW (the shared hooks `useGridVirtualizer` / `useContainerWidth` / `useAppScrollElement` exist; the rendering half was not extracted)
- **Age**: `99c92976a` 2025-12-20 (grid virtualisation); a11y fix #6465 `8c41fb79f` 2026-12-04
- **Effort**: small
- **Description**: Each component repeats: `canVirtualize = scrollElement !== null && containerWidth > 0`; a `position: relative` container of `virtualizer.getTotalSize()` height; per virtual row an absolutely positioned `div` with `transform: translateY(${virtualRow.start - (virtualizer.options.scrollMargin ?? 0)}px)` and `gridTemplateColumns: repeat(${columns}, minmax(0, 1fr))`; `items.slice(row * columns, ...)`; and a non-virtualised CSS-grid fallback. Today's #6465 fix (aria-setsize / aria-posinset from the flat index) had to be hand-applied to `VirtualizedAlbumGrid` and `EraSection` separately, which is the cost this duplication carries; `TrackGridView` is the sibling the fix did not touch. `AlbumGridContent.tsx` has no importer anywhere in `src/` (the barrel was deleted in #5778; only two comments in `TrackGridView.tsx` name it).
- **Evidence**: `rg "AlbumGridContent" src` finds no import; `translateY(${virtualRow.start - (virtualizer.options.scrollMargin ?? 0)}px)` appears at `VirtualizedAlbumGrid.tsx:109`, `EraSection.tsx:170`, `TrackGridView.tsx:124`, `AlbumGridContent.tsx:131`.
- **Impact**: row geometry, the scroll-margin correction and list semantics are changed in several places per fix.
- **Siblings**: `Items/artists/ArtistListContent.tsx` and `Views/TrackListViewContent.tsx` use `useGridVirtualizer` with a list rather than a grid, and are not part of this.
- **Related**: `/audit-frontend` Dim 2 (dead `AlbumGridContent.tsx`, about 163 lines).
- **Suggested Fix**: add `VirtualGridRows<T>` beside `useGridVirtualizer.ts` (props: `virtualizer`, `items`, `columns`, `gap`, `renderItem(item, flatIndex)`, `fallbackMinColumn`) that owns the container, the row transform and the fallback grid, and use it in the three live components; delete `AlbumGridContent.tsx`.

##### TD3-11: Two unrelated types are both named `ProcessorCacheKey` in the same package
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/backend/core/processor_cache_key.py:17-45` (`NamedTuple(track_id, preset, config_hash, targets_hash)`) vs `auralis-web/backend/core/streamlined_processor_cache.py:40` (`tuple[int, str | None, float, str]` = track, preset, intensity bucket, file signature)
- **Status**: NEW
- **Age**: `b749b99a9` 2026-08-16 (alias); NamedTuple from #3733
- **Effort**: trivial
- **Description**: `processor_factory.py` and `processor_lease.py` import the NamedTuple; `streamlined_worker.py:32` and `streamlined_processor_cache.py` use the bare-tuple alias of the same name for a different cache (the worker's wrapper cache, keyed on intensity and file signature, where the factory's key deliberately omits intensity, #4707). A grep or an IDE rename for `ProcessorCacheKey` returns both, and `prune_processors_for_track` relies on "track_id at index 0" for the alias while the NamedTuple has named access.
- **Evidence**: `streamlined_processor_cache.py:40` `ProcessorCacheKey = tuple[int, str | None, float, str]`.
- **Impact**: confusion between two caches with different invalidation inputs (the audit's cache-key sibling group names exactly this risk).
- **Siblings**: `ProcessorPool.cache_key` (`processor_pool.py:48`) is a third, string-keyed spelling for the job pool.
- **Related**: none.
- **Suggested Fix**: rename the alias to `WorkerProcessorKey` (or a `NamedTuple`) in `streamlined_processor_cache.py`, `streamlined_worker.py` and `streamlined_processor_disposal.py`.

##### TD3-12: The snapshot-under-lock, swallow-and-log callback registry is written twice in the player
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis/player/integration_manager.py:88-89,171-201` (`callbacks`, `_callbacks_lock`, `add_callback`, `_notify_callbacks`) vs `auralis/player/playback_notifier.py:25-28,80-110` (`add_callback`, `_notify_callbacks`, `_dispatch_callbacks`)
- **Status**: NEW
- **Age**: #2433 and #2308 (each fixed one copy's snapshot race independently)
- **Effort**: small
- **Description**: Both keep a list plus a lock, append in `add_callback`, take `list(self.callbacks)` under the lock, then call each callback outside the lock inside `try/except Exception: debug(f"Callback error: {e}")`. The comments cite two separate race fixes, #2433 on one and #2291/#2308 on the other, applied by hand to each. `IntegrationManager` additionally warns when `add_callback` runs after the first event; `PlaybackNotifierMixin` additionally defers while a lock-held hook is active (#3781, #6085).
- **Evidence**: `integration_manager.py:194-201` and `playback_notifier.py:103-110` are the same loop and the same `debug(f"Callback error: {e}")`.
- **Impact**: a change to the dispatch policy (log level, one bad callback unregistering, ordering) is a two-file edit.
- **Siblings**: `auralis/library/scanner/scanner.py:289` has a one-off progress-callback `try/except`.
- **Related**: `/audit-concurrency` owns the lock-held dispatch rule.
- **Suggested Fix**: add `auralis/player/callback_registry.py::CallbackRegistry` (`add`, `remove`, `dispatch(state_info)`) holding the list, the lock, the snapshot and the guarded loop; both classes own one and keep their own deferral / first-event policy around `dispatch`.

##### TD3-13: `usePlayerDisplay` re-derives `progressPercent` and the percentage clamp; only its one-line alias `formatSecondToTime` is used in production
- **Severity**: LOW
- **Dimension**: Logic Duplication
- **Location**: `auralis-web/frontend/src/hooks/player/usePlayerDisplay.ts:105-112,130-135,185-187`; the live copy is `components/player/progressBarMath.ts:10-17` (`progressPercent`) and `utils/timeFormat.ts:14` (`formatTime`)
- **Status**: NEW
- **Age**: not individually traced
- **Effort**: trivial
- **Description**: The hook's `progressPercentage` memo is the body of `progressPercent()` (finite check, `/ duration * 100`, clamp 0-100). `ProgressBar.tsx:6` and `TimeDisplay.tsx:17` import only `formatSecondToTime` from this file, which is `return formatTime(seconds)`; `usePlayerDisplay` itself is exported from `hooks/player/index.ts:21` and used by `__tests__/usePlayerDisplay.test.ts` and nothing else. The same clamp `Math.min(Math.max(x, 0), 100)` is also typed in `ProgressBar.tsx:49`, `BufferingIndicator.tsx:73` and `usePlayerDisplay.ts:132`.
- **Evidence**: `usePlayerDisplay.ts:109-111` vs `progressBarMath.ts:12-16` are the same statements.
- **Impact**: low; a duplicated hook with no production consumer keeps a second percent/time rule alive for tests.
- **Siblings**: the `Math.min(Math.max(...))` clamp appears at 21 non-test sites; no `clamp` helper exists.
- **Related**: `/audit-frontend` Dim 2 (hook with no production caller).
- **Suggested Fix**: delete `usePlayerDisplay` and its test, point `ProgressBar.tsx` / `TimeDisplay.tsx` at `formatTime` from `@/utils/timeFormat`, and add one `clampPercent` to `progressBarMath.ts` for the three clamp sites.

#### Dimension 4: Magic Numbers & Hardcoded Constants

##### TD4-01: Backend level guard and content analyzer retype the -0.3 dBFS output ceiling
- **Severity**: LOW
- **Dimension**: Magic Numbers
- **Location**: `auralis-web/backend/core/level_peak_guard.py:18-19`, `auralis/core/analysis/content_analyzer.py:216`
- **Status**: NEW (sibling the closed #6635 missed; its fix, `OUTPUT_PEAK_CEILING_DB`, is intact and not regressed)
- **Age**: 68ec1bc5f 2026-10-28 (#5558); `content_analyzer.py` literal 342b8b5a4 2025-10-24
- **Effort**: trivial
- **Description**: `auralis/dsp/utils/loudness_targets.py` owns `OUTPUT_PEAK_CEILING_DB = -0.3` and lists every reader ("HybridProcessor's brick-wall limiter, the continuous mode's final peak control, the reference-profile check and the backend's target-level headroom"). `level_peak_guard.py` is a reader of the same ceiling ("the brick-wall limiter's ceiling, -0.3 dBFS") but types `-0.3` itself. `content_analyzer` classifies "over_leveled" at `peak_db > -0.3`, which is the same "at or above the output ceiling" test.
- **Evidence**:
  - `level_peak_guard.py:18-19`: `# The brick-wall limiter's ceiling, -0.3 dBFS.` / `PEAK_CEILING = db_to_amplitude(-0.3)`
  - `content_analyzer.py:216`: `elif peak_db > -0.3 and crest_db < 12.0:`
- **Impact**: Retuning `OUTPUT_PEAK_CEILING_DB` moves the limiter but leaves the post-limiter level-smoothing boost cap (#5558) at the old ceiling. The boost can then push a chunk past the new limiter ceiling, which is the exact bug #5558 fixed.
- **Siblings**: The seven sites in closed #6635 (all now import the constant).
- **Related**: #6635, #5558.
- **Suggested Fix**: `PEAK_CEILING = db_to_amplitude(OUTPUT_PEAK_CEILING_DB)` in `level_peak_guard.py` (import from `auralis.dsp.utils.loudness_targets`). In `content_analyzer.py`, compare against `OUTPUT_PEAK_CEILING_DB`. Add `level_peak_guard` to the constant's docstring list of readers.

##### TD4-02: Engine env-tunable limits hand-roll an integer parser that diverges from `get_int_env`
- **Severity**: LOW
- **Dimension**: Magic Numbers
- **Location**: `auralis/io/loader.py:33-67`, `auralis/services/fingerprint_worker.py:45-72`, vs `auralis-web/backend/core/env_config.py:22-52`
- **Status**: NEW (related to closed #5991, which fixed the same bypass for `AURALIS_SCAN_TIMEOUT` only)
- **Age**: ffc081b2f 2026-07-30 (`MAX_DECODED_BYTES`); loader duration cap #3758 2026-05
- **Effort**: small
- **Description**: `env_config.get_int_env` is the checked-in home for env-tunable integers (warn and fall back on a malformed or below-minimum value). The engine cannot import the backend, so `loader.py` re-implements it twice inline with `try: int(os.environ.get(...)) except ValueError`, and `fingerprint_worker.py` has a third float variant with its own `<= 0` check. The loader copies accept `0` and negative values, which `get_int_env(min_value=1)` rejects, and they log nothing on a bad value. `AURALIS_MAX_DURATION_SECONDS=0` or `-1` therefore makes every file fail the duration cap. The same values feed `chunk_metadata._bounded_chunk_count`.
- **Evidence**:
  - `loader.py:35-40`: `try: MAX_DURATION_SECONDS = int(_os.environ.get("AURALIS_MAX_DURATION_SECONDS", "7200")) except ValueError: MAX_DURATION_SECONDS = 7200`
  - `loader.py:59-64`: the same shape for `MAX_DECODED_BYTES`.
  - `fingerprint_worker.py:57-72`: `raw = os.environ.get('AURALIS_FINGERPRINT_TRACK_TIMEOUT') ... float(raw) ... if value <= 0:`
- **Impact**: Three parsers with three validation rules. One of the two documented memory-safety overrides (#4875, #3758) has no lower bound and no warning.
- **Siblings**: `get_int_env` call sites in `auralis-web/backend` (about 25) all get the checked behavior.
- **Related**: #5991, #3758, #4875.
- **Suggested Fix**: Move `get_int_env` (and a float twin) to `auralis/utils/env.py`. Make `auralis-web/backend/core/env_config.py` re-export it. Use it for the three engine reads with `min_value=1`.

##### TD4-03: Two modules define a `_PROCESSOR_CACHE_MAX` with different values, and the engine has a third cap
- **Severity**: LOW
- **Dimension**: Magic Numbers
- **Location**: `auralis-web/backend/core/streamlined_processor_cache.py:52` (`= 8`), `auralis-web/backend/core/processor_factory.py:40` (`get_int_env(..., 32)`), `auralis-web/backend/core/processor_registry.py:33-36` (`_CONSUMER_CACHE_MAX` 2 / 4), `auralis/core/hybrid_processor_singleton.py:35` (`_PROCESSOR_CACHE_MAX_SIZE = 10`)
- **Status**: NEW
- **Age**: b749b99a9 2026-08-16 (8); ab6d6ef90 2026-08-21 (10)
- **Effort**: small
- **Description**: Four LRU caps bound HybridProcessor-related caches, in four places and three styles. Two of them carry the same identifier `_PROCESSOR_CACHE_MAX` with different meanings: 8 `CachedProcessor` wrappers in the cache worker, and 32 real HybridProcessors (env-tunable) in the factory. `streamlined_worker` imports the first and `processor_factory` defines the second, so a grep or a `patch("..._PROCESSOR_CACHE_MAX")` is ambiguous. Only the factory's value is env-tunable or listed in `backend/CONFIG.md`. `processor_registry.py` carries a comment cross-reference to the other one by module path.
- **Evidence**: see Location. `processor_registry.py:31-32`: "the live stream keeps AURALIS_PROCESSOR_CACHE_MAX. The cache worker keeps the current and previous track warm (see streamlined_processor_cache._PROCESSOR_CACHE_MAX)".
- **Impact**: A reader tuning "the processor cache" has to find four constants. The shared name invites patching the wrong one.
- **Siblings**: TD4-04.
- **Related**: closed #6649 (same name-collision class for chunk constants).
- **Suggested Fix**: Rename the wrapper cap to `_CACHE_WORKER_WRAPPER_MAX` (or move it into `processor_registry._CONSUMER_CACHE_MAX` next to the 2 / 4 caps). Keep the factory's env-tunable one as `_PROCESSOR_CACHE_MAX`. Optionally collect the four caps in `config/limits.py` or a single docstring table.

##### TD4-04: Bounded-history and cache caps are typed as instance-attribute literals (five sites)
- **Severity**: LOW
- **Dimension**: Magic Numbers
- **Location**: `auralis-web/backend/core/mastering_target_service.py:56` (`self._max_cache_entries = 256`), `auralis-web/backend/cache/manager.py:100` (`self.MAX_RECOMMENDATIONS = 256`), `auralis/analysis/dynamic_range.py:26` (`self.max_crest_history = 200`), `auralis/analysis/phase_correlation.py:31` (`self.max_history_length = 100`), `auralis/player/realtime/performance_monitor.py:24` (`self.max_history = 100`)
- **Status**: NEW (sibling of closed #6642 / TD4-09, whose list named `level_manager`, `seekable_source` and the loop sleeps; these sites were not in it)
- **Age**: 68e05a1b6 2026-05-26 (backend two); 1341cd460 2025-09-17 and da3aaadd4 2025-10-02 (engine three)
- **Effort**: small
- **Description**: #6642 gave `LEVEL_HISTORY_MAXLEN`, `_PROBE_CACHE_SIZE` and the cadences module-level names with a rationale. These five bounds are still literals assigned in `__init__`. `MAX_RECOMMENDATIONS` is spelled like a constant, is read through a Protocol annotation in `recommendations_mixin.py:31`, and is re-read by tests (`tests/backend/test_readiness_and_stream_end_contracts.py:135`), yet it is a per-instance literal. Two of the engine ones state their rationale only in a comment ("Keep 10 seconds at 20Hz") that silently depends on a call rate defined elsewhere.
- **Evidence**: `self.MAX_RECOMMENDATIONS = 256`, `self._max_cache_entries = 256`, `self.max_crest_history = 200  # Keep 10 seconds at 20Hz`.
- **Impact**: Memory bounds and window lengths are invisible to a constants sweep. The `256` appears under two names with no stated relation.
- **Siblings**: `cache/models.py` already names `TIER2_MAX_SIZE_MB` and `RECOMMENDATION_TTL_S`, so the sibling in the same module family is correct.
- **Related**: #6642.
- **Suggested Fix**: Hoist each to a module-level named constant with a one-line rationale. Put `RECOMMENDATION_CACHE_MAX` beside `RECOMMENDATION_TTL_S` in `cache/models.py` and use it from `manager.py`. Put `TARGET_CACHE_MAX_ENTRIES` at module scope in `mastering_target_service.py`.

##### TD4-05: Two analysis FFT sizes are still typed inline after #6229 centralised `DEFAULT_FFT_SIZE`
- **Severity**: LOW
- **Dimension**: Magic Numbers
- **Location**: `auralis/analysis/quality_assessors/utilities/estimation_ops.py:31` (`_NOISE_FFT = 4096`), `auralis/analysis/quality/quality_metrics.py:70` (`fft_size=8192`), `auralis/core/dsp/resonance_notcher.py:91` (`max(4096, ...)`)
- **Status**: NEW
- **Age**: 2bcf42344 2026-10-26 (`_NOISE_FFT`, committed after #6229 landed); ae2e2a765 2025-10-02 (8192)
- **Effort**: trivial
- **Description**: `dsp/constants.py` states "Import this instead of retyping the literal (#6229)" for `DEFAULT_FFT_SIZE = 4096`. `_NOISE_FFT = 4096` equals it with no import or comment. `QualityMetrics` builds its `SpectrumSettings` with an inline `8192`, deliberately higher than the pipeline default but with no name or reason, and `spectrum_bands.py:28` separately documents that an 8192-point FFT is what resolves the narrow low bands. `resonance_notcher.py:91` floors its FFT at a bare 4096.
- **Evidence**: `_NOISE_FFT = 4096`, `SpectrumSettings(fft_size=8192, frequency_bands=128, sample_rate=sample_rate)`.
- **Impact**: Low. The three do not drift together, and the 8192 is intentional. They are the last unnamed FFT sizes in `auralis/analysis` and `auralis/core/dsp`.
- **Siblings**: `analysis/ml/feature_extractor.py:43` `FFT_SIZE = 4096` is a deliberate model-contract constant (commented, not a finding).
- **Related**: #6229.
- **Suggested Fix**: `_NOISE_FFT = DEFAULT_FFT_SIZE`. Add `QUALITY_SPECTRUM_FFT_SIZE = 8192` with the low-band-resolution rationale in `quality_metrics.py`. Name the notcher floor `MIN_NOTCH_FFT`.

##### TD4-07: Frontend settings dialog falls back to a literal `44100`; one `or 44100` comment is stale
- **Severity**: LOW
- **Dimension**: Magic Numbers
- **Location**: `auralis-web/frontend/src/components/settings/SettingsDialogContent.tsx:73`, `auralis-web/backend/core/chunked_processor.py:122`
- **Status**: NEW (an omission next to #6636; the regression test pins `DEFAULT_STREAM_SAMPLE_RATE` and the DB column, not this site)
- **Age**: dc4380720 2026-10-21 (dialog); 1e07141d7 2026-09-16 (comment)
- **Effort**: trivial
- **Description**: `sampleRate={getValue('sample_rate') ?? 44100}` is a fourth hand-typed copy of the default sample rate. `tests/regression/test_default_sample_rate_6636.py` holds `DEFAULT_SAMPLE_RATE`, the `UserSettings` column default, `DEFAULT_STREAM_SAMPLE_RATE` and `UnifiedConfig` equal, and its regex scan covers Python only. The sibling fallbacks in the same JSX (`volume ?? 0.8`, `bit_depth ?? 16`) are commented or spec values. Separately, `chunked_processor.py:122` still says "`or 44100` only narrows `int | None`" directly above `self.sample_rate or DEFAULT_SAMPLE_RATE`, a leftover from before #6636.
- **Evidence**: `sampleRate={getValue('sample_rate') ?? 44100}`; `# `or 44100` only narrows ...` / `sample_rate_valid: int = self.sample_rate or DEFAULT_SAMPLE_RATE`.
- **Impact**: Cosmetic today. If the default moved, the dialog would show a rate the backend does not use.
- **Siblings**: `AudioSettingsPanel.tsx:85-87` lists 44100/48000/96000 as option enum values, which is spec and not flagged.
- **Related**: #6636.
- **Suggested Fix**: Import `DEFAULT_STREAM_SAMPLE_RATE` from `services/audio/audioConstants.ts` in the dialog. Fix the `chunked_processor.py` comment to name `DEFAULT_SAMPLE_RATE`.

##### TD4-08: The on-disk chunk-cache budget is a bare 512 MB whose stated rationale is deleted code
- **Severity**: LOW
- **Dimension**: Magic Numbers
- **Location**: `auralis-web/backend/core/chunk_disk_prune.py:22-27`, `auralis-web/backend/core/chunk_cache_manager.py:111,121`
- **Status**: NEW
- **Age**: 0797b61c8 2026-10-22 (constant); `SimpleChunkCache` removed in #5492 (2026-09-16)
- **Effort**: trivial
- **Description**: The comment says "Mirrors the 512 MB in-memory cap of SimpleChunkCache", but that class was deleted in #5492 (`stream_chunk_ops.py:63` says so). The budget now has no counterpart. It is also the one backend byte budget with no env override and no home in `config/limits.py`, which says it is the "single source of truth for the size and count caps". The 512 is retyped in the `chunk_cache_manager.py` docstring ("Default 512 MB"). The tier-2 sizing in `cache/models.py` (`TIER2_MAX_SIZE_MB = 240`) is a separate budget that nothing relates to it.
- **Evidence**: `MAX_CHUNK_DISK_BYTES = 512 * 1024 * 1024  # 512 MB`, preceded by the `SimpleChunkCache` comment.
- **Impact**: Whoever tunes cache size has to rediscover why 512 and whether it must agree with another cap.
- **Siblings**: `files_upload_budget.py:15` `MAX_PROCESSING_UPLOAD_DIR_BYTES` (2 GiB) is documented in place but also outside `limits.py`.
- **Related**: #5492, #3834.
- **Suggested Fix**: Rewrite the comment to state the actual rationale (a bound on `/tmp/auralis_chunks`). Move the constant to `config/limits.py` via `get_int_env("AURALIS_CHUNK_DISK_MB", 512)`, with the docstring pointing at the name.
- **Merged**: also reported as TD7-04: on-disk chunk budget comment mirrors the deleted `SimpleChunkCache` (Dim 7); folded in here. That copy's evidence is in the dimension file.

##### TD4-11: The "sweep every 256 calls" interval is defined twice, in `limits.py` and the WebSocket limiter
- **Severity**: LOW
- **Dimension**: Magic Numbers
- **Location**: `auralis-web/backend/config/limits.py:237` (`RATE_LIMIT_EVICTION_INTERVAL = 256`), `auralis-web/backend/websocket/rate_limiter.py:25` (`IP_LOG_SWEEP_INTERVAL = 256`)
- **Status**: NEW (the HTTP one is the closed #3902 constant; the WebSocket twin was not touched)
- **Age**: 7d3d02cdb 2026-10-28
- **Effort**: trivial
- **Description**: `limits.py` documents `RATE_LIMIT_EVICTION_INTERVAL` as the "internal memory/CPU tuning knob" for the HTTP limiter, and `websocket/rate_limiter.py` already imports `WS_MAX_MESSAGES_PER_SECOND` / `WS_MESSAGE_WINDOW_SECONDS` from the same module. Its own sweep interval is a same-valued module constant instead of a `limits.py` entry.
- **Evidence**: `IP_LOG_SWEEP_INTERVAL = 256` beside `from config.limits import WS_MAX_MESSAGES_PER_SECOND, WS_MESSAGE_WINDOW_SECONDS`.
- **Impact**: Tiny. The two knobs can drift and a limits sweep finds only one.
- **Siblings**: None.
- **Related**: #3902, #3901.
- **Suggested Fix**: Add `WS_RATE_LIMIT_SWEEP_INTERVAL` to `config/limits.py` (alongside the other `WS_*` limits) and import it. Or reuse `RATE_LIMIT_EVICTION_INTERVAL` if one value is intended.

#### Dimension 5: Stub & Placeholder Implementations

##### TD5-01: `PresetProfile` still carries six fields no DSP stage reads, served by `GET /api/processing/presets`
- **Severity**: LOW
- **Dimension**: Stub Implementations
- **Location**: `auralis/core/config/preset_profiles.py:35-42,50` (`compression_threshold`, `compression_attack`, `compression_release`, `limiter_threshold`, `limiter_release`, `peak_target_db`); projected at `auralis-web/backend/routers/processing_parameters.py:66-83`
- **Status**: NEW (sibling of CLOSED #6650, which removed the same class of field from `ProcessingParameters` but left `PresetProfile`)
- **Age**: fields predate `f4daed1a8` 2026-08-26 (#5220 made the endpoint project them); `e9981e10c` 2026-11-22 last touched the file
- **Effort**: small
- **Description**: `_preset_to_payload()` reports a full compressor/limiter block (threshold, attack, release, limiter threshold/release) and `peak_target_db` as "the preset". The only consumer of `PresetProfile` in the engine is `core/analysis/target_preset_overrides.py`, which reads `eq_blend`, `low_shelf_gain`, `low_mid_gain`, `mid_gain`, `high_mid_gain`, `high_shelf_gain`, `dynamics_blend`, `compression_ratio`, `target_lufs`, `name`. Six fields have no reader outside the router: a repo-wide grep for each finds the router line only, or an unrelated same-named field on `SpectrumParameters` (`spectrum_mapper/data_classes.py`). The `ProcessingParameters` guard test (#5576/#6650) checks a different dataclass, so nothing stops `PresetProfile` drifting the same way.
- **Evidence**:
  ```
  grep compression_attack|compression_release|limiter_release|peak_target_db  -> routers/processing_parameters.py only
  compression_threshold / limiter_threshold -> only SpectrumParameters (a separate dataclass)
  routers/processing_parameters.py:71  "attack": profile.compression_attack,
  routers/processing_parameters.py:82  "peak_target_db": profile.peak_target_db,
  tests/backend/test_processing_api.py:117-126 pin these values against PresetProfile
  ```
  The frontend never calls `/api/processing/*` (only `src/test/mocks/handlers.ts` references it), so the payload has no UI consumer either.
- **Impact**: Retuning `compression_attack=25.0` or `limiter_threshold=-2.5` changes nothing audible but reads as tuning. A reader of `GET /presets` sees a compressor and limiter spec the engine does not implement (the stage is an instantaneous waveshaper, per #6650). `test_presets_match_the_engines_profiles` pins the placebo values.
- **Siblings**: `PresetProfile.peak_target_db`'s default `-0.35` and the `-0.50` literal in `create_preset_profiles()`; `PresetsResponse.presets: dict[str, Any]` (`routers/processing_models.py:138`) hides the shape from the schema.
- **Related**: #6650 (CLOSED, same class), #5220 (CLOSED, made the endpoint project the profile), #5576 (CLOSED), #4861 (CLOSED product decision about the preset catalog; do not read this as a request to drop the route). The whole `/api/processing/*` group has no frontend caller, which is a product question for `/audit-backend`, not debt to decide here.
- **Suggested Fix**: Delete the six fields from `PresetProfile` and from `create_preset_profiles()`. Trim `_preset_to_payload()` to `compressor.ratio`, `eq.*` and `level_matching.target_lufs`, and drop `limiter` and `peak_target_db`. Update the assertions at `tests/backend/test_processing_api.py:117-126`. Extend the #5576 reader guard to `PresetProfile` so a new field must have a reader.

##### TD5-02: `create_processor_config()` log line still cites CLOSED #3490 as the wire-up plan
- **Severity**: LOW
- **Dimension**: Stub Implementations
- **Location**: `auralis-web/backend/core/job_config.py:106-113` (and the surrounding bookkeeping at `:62-103`)
- **Status**: Regression of #6600 (the docstring at `:50` and the `TODO(#5098)` marker at `:64` were fixed; the runtime log string at `:111` was not)
- **Age**: de35981be 2026-08-22 (string); b66924e58 2026-11-21 (partial fix)
- **Effort**: trivial
- **Description**: `ProcessingSettings` accepts `eq`, `dynamics`, `level_matching`, `genre_override`, `sample_rate`, `fingerprint`, and `create_processor_config()` only logs and records them in `job.ignored_settings`. Wiring them is tracked by OPEN #5098 (listed under Skipped). The one remaining defect is the log message, which still says "See #3490 for the wire-up plan." #3490 is CLOSED. The `TODO(#5098)` comment also says "until then the frontend should hide the controls", but no frontend code calls `/api/processing/process` at all, so there is nothing to hide.
- **Evidence**:
  ```python
  # job_config.py:109-111
  "by the offline pipeline — HybridProcessor drives these from "
  "internal fingerprint analysis. See #3490 for the wire-up plan.",
  # job_config.py:64
  # TODO(#5098): wire these into HybridProcessor; until then the frontend should
  ```
- **Impact**: An operator following the log to #3490 lands on a closed, unrelated-looking HIGH issue. The "hide the controls" instruction names a consumer that does not exist.
- **Siblings**: `job_models.py:69` and `job_finalize.py:102` (the `ignored_settings` plumbing that exists only to describe the no-op).
- **Related**: #5098 (OPEN), #6600 (CLOSED, partial), #3490 (CLOSED), #5060 (CLOSED).
- **Suggested Fix**: Change the log string to cite #5098, and reword the TODO to "no client sends these today". Longer term, once the #5098 decision is made, either wire the fields or delete them from `ProcessingSettings` (422 at the boundary) together with `ignored_settings`.

##### TD5-04: Four of five `detailed_analysis` overrides have no caller, and the abstract base signature fits none of them
- **Severity**: LOW
- **Dimension**: Stub Implementations
- **Location**: `auralis/analysis/quality_assessors/base_assessor.py:23-47` (abstract `assess`, `detailed_analysis`); overrides at `auralis/analysis/quality/frequency_assessment.py:131`, `dynamic_assessment.py:59`, `stereo_assessment.py:68`, `loudness_assessment.py:82`, `distortion_assessment.py:70`
- **Status**: NEW (#5768 CLOSED deleted ~470 lines of uncalled helpers in this package but left these overrides)
- **Age**: ae2e2a765 2025-10-02 (`detailed_analysis`); `c497d1022` 2026-11-22 last touched dynamic/loudness
- **Effort**: small
- **Description**: `BaseAssessor` declares `assess(audio_data, **kwargs)` and `detailed_analysis(audio_data, **kwargs)` as abstract, so every assessor must write both. Only `QualityMetrics.assess_quality` calls them, and it calls `assess()` on all five but `detailed_analysis()` on `distortion_assessor` alone (`quality_metrics.py:194`). The other four overrides (~100 lines across frequency, dynamic, stereo, loudness) have no production caller and no test. Each assessor's real parameter is a different pre-computed dict (`spectrum_result`, `dynamic_result`, `phase_result`, `loudness_result`), not `audio_data`, so all ten overrides carry `# type: ignore[override]`. The base class contract is a placeholder nobody honours. `QualityMetrics` is on the live path via `continuous_quality.py:54` and `mastering_evaluation.py:42`.
- **Evidence**:
  ```
  grep -rn "detailed_analysis" auralis auralis-web/backend  -> 1 caller (quality_metrics.py:194, distortion only) + 6 defs
  grep -rn "detailed_analysis" tests                        -> 1 test, DistortionAssessor only
  10x "# type: ignore[override]" in auralis/analysis/quality/*_assessment.py
  ```
- **Impact**: Four unexercised implementations that must be kept in step with their `assess()` siblings. Ten suppressed override errors hide the interface mismatch, and `detailed_analysis` forces new assessors to write a method nobody calls.
- **Siblings**: `frequency_assessor.identify_frequency_issues` and `stereo_assessor.identify_stereo_issues` are the live per-assessor extras (called at `quality_metrics.py:200-201`).
- **Related**: #5768 (CLOSED). The type-ignore count belongs to the baseline `type: ignore (py)` figure (10 of 51).
- **Suggested Fix**: Delete the `detailed_analysis` overrides on the frequency, dynamic, stereo and loudness assessors, and delete the abstract `detailed_analysis` from `BaseAssessor`. Keep `DistortionAssessor.detailed_analysis` as a plain method (it has a caller and a test). Then either drop `assess` from the ABC or give the base a generic `assess(self, measurement: Any) -> float`, which removes the 10 `type: ignore[override]`.

##### TD5-05: `MetadataEditor.get_supported_formats()` is a hand-typed list with no production caller, and it has drifted from the real dispatch
- **Severity**: LOW
- **Dimension**: Stub Implementations
- **Location**: `auralis/library/metadata_editor/metadata_editor.py:61-63`
- **Status**: NEW
- **Age**: e9f70a3c9 2025-10-23
- **Effort**: trivial
- **Description**: The method returns the literal `['mp3', 'flac', 'm4a', 'aac', 'ogg', 'wav', 'wma']`. No production code calls it (only `tests/auralis/library/test_metadata_editor.py` and `test_wma_asf_metadata_5536.py`). The real dispatch is `tag_mappings.EXTENSION_FORMAT_MAP` (11 extensions including `mp4`, `oga`, `aif`, `aiff`), and `metadata_editor.py:107,172` also handles `opus`. The class docstring advertises AIFF, which the list omits. The list has no connection to what the editor actually handles.
- **Evidence**:
  ```python
  def get_supported_formats(self) -> list[str]:
      """Get list of supported audio formats"""
      return ['mp3', 'flac', 'm4a', 'aac', 'ogg', 'wav', 'wma']
  ```
- **Impact**: A hardcoded answer to "what can this edit?" that disagrees with the code that does the editing, kept alive only by two tests asserting membership.
- **Siblings**: `auralis/io/unified_loader.py:157` and `routers/files.py:63` are separate, legitimate format registries (an extension-set test, `tests/regression/test_format_consistency_and_rf64.py`, keeps those two aligned).
- **Related**: `/audit-backend` does not own this; Dim 4 (dead code) would also catch it.
- **Suggested Fix**: Delete the method and repoint the two tests at `EXTENSION_FORMAT_MAP`. If a caller is wanted, return `sorted(EXTENSION_FORMAT_MAP)` plus `opus`, and add `opus` to the map so there is one source of truth.

#### Dimension 6: Test Hygiene

##### TD6-03: 112 tests assert only types, `hasattr` or `len(x) > 0`, a class of weak test the weak-assertion gate cannot see
- **Severity**: LOW
- **Dimension**: Test Hygiene
- **Location**: `tests/auralis/analysis/test_simple.py` (19 tests, lines 33-409), `tests/test_unified_loader.py:159-171,267-310`, `tests/regression/test_config_changes.py:356-377`, `tests/regression/test_version_compatibility.py:272-305,356-367`, `tests/backend/test_chunked_processor.py:370-375`, `tests/boundaries/test_string_input_boundaries.py` (11), `tests/backend/test_database_migrations.py` (5)
- **Status**: NEW (sibling of closed #5154/#6237, whose gate covers only `is not None` and tautologies like `assert True`)
- **Age**: `4250aefad` 2026-10-24 (`test_simple.py`), `f41f26642` 2026-11-22 (`test_unified_loader.py`)
- **Effort**: medium
- **Description**: `check_weak_assertions.py` flags a test whose *only* assertions are `X is not None` plus a fixed list of tautologies. An AST scan of `tests/` (every `assert` is `isinstance`, `hasattr`, `callable`, `len(x) > 0/1`, or an `or` of those; no `pytest.raises`/`approx`/`assert*` helper) finds 112 tests outside both baselines. Spot-checked examples that name a behaviour they do not check:
  - `test_simple.py::test_analyze_file` asserts `isinstance(result, dict)` under the comment `# Should have some analysis results`; `test_a_weighting_curve` / `test_c_weighting_curve` assert `len(weights) == len(frequencies)` although A-weighting at 1 kHz is 0 dB by definition; `test_calculate_rolloff` asserts `isinstance(rolloff, float)`.
  - `test_unified_loader.py::test_load_with_path_object` (a `Path`, via the fixture) is a strictly weaker duplicate of `test_load_wav_file_success`: it asserts only `isinstance(audio_data, np.ndarray)` and never reads `sample_rate`; `test_load_with_all_kwargs` patches `resample_audio` to return `np.random.randn(22050, 2)` and then asserts `isinstance(audio_data, np.ndarray)`, so it cannot detect the resampler being skipped.
  - `test_config_changes.py::test_eq_processing_still_works` runs `HybridProcessor.process()` and asserts `len(result) > 0`, not `len(result) == len(eq_audio)` (the first CLAUDE.md invariant); `test_version_compatibility.py::test_track_metadata_fields_stable` does ten `hasattr(track, ...)` checks on an ORM row and never compares `track.year == 2024` or `track.title`.
- **Evidence**: scan output (112 tests; top files: `test_simple.py` 19, `boundaries/test_string_input_boundaries.py` 11, `test_database_migrations.py` 5, `boundaries/test_library_operations_boundaries.py` 5, `test_unified_loader.py` 4). Boundary tests whose contract really is "must not crash" are a fair fraction of the 112; I list them only as a population, not as defects.
- **Impact**: These stay green against a wrong value, which is the defect class #5154/#6237 closed twice and a gate then ratcheted, but one step to the side of the gate.
- **Siblings**: the 28 baselined weak tests in `weak-assertions-baseline.json`.
- **Related**: none.
- **Suggested Fix**: Extend `scripts/check_weak_assertions.py` (it already has `_is_fixture_or_skipped` and a tautology list) with a third rule, "every assert is `isinstance`/`hasattr`/`callable`/`len(x) > 0`", baselined like the others (112 entries, shrink-only). Then strengthen in place the concrete cases above (`weights[1] == pytest.approx(0, abs=0.1)`, `len(result) == len(eq_audio)`, `track.year == 2024`); delete `test_load_with_path_object` and the `resample_audio` patch from `test_load_with_all_kwargs` in favour of a real resample asserting the output length.

##### TD6-04: Three of the 30 zero-assertion baseline entries are nested helper closures, not tests, and the gate counts nested functions
- **Severity**: LOW
- **Dimension**: Test Hygiene
- **Location**: `zero-assertions-baseline.json` entries `tests/auralis/player/test_enhanced_player.py::test_callback`, `...::test_callback2`, `tests/auralis/utils_module/test_logging.py::test_handler`; `scripts/check_weak_assertions.py:150,216`
- **Status**: NEW (sibling of closed #5811, which removed phantom entries for tests that no longer exist)
- **Age**: `c3492d1c6` 2026-10-22
- **Effort**: trivial
- **Description**: `test_callback` and `test_callback2` are `def`s nested inside `TestEnhancedPlayer.test_callback_system` (`test_enhanced_player.py:174,185`), registered as listeners; `test_handler` is a closure nested in `test_logging.py` (lines 120, 148) used as a log handler. pytest never collects them. The gate's `for node in ast.walk(tree)` visits every `FunctionDef` at any depth, so it keys a closure named `test_*` as a "test with no assertion". An AST check of both baselines confirms exactly these 3 of 58 entries are not module- or class-level functions. Their names also collide (three `test_handler` closures share one key), so the key cannot be strengthened away.
- **Evidence**: AST cross-check output `zero 3 ['tests/auralis/player/test_enhanced_player.py::test_callback', '...::test_callback2', 'tests/auralis/utils_module/test_logging.py::test_handler']`; the enclosing tests `test_callback_system` (asserts `len(callback_called) == 1` and `== 3`) are fine.
- **Impact**: Three of 30 baseline slots re-permit nothing real and make the "shrink only" count look 10% worse than it is; any future nested helper named `test_*` gets flagged as a false offender and baselined instead of renamed.
- **Siblings**: none.
- **Related**: none.
- **Suggested Fix**: Restrict the two loops in `check_weak_assertions.py` to module-level and class-level defs (iterate `tree.body` and `ClassDef.body`, as pytest does), or rename the closures (`on_playback`, `capture`); then `--zero --update` to drop the 3 entries.

##### TD6-05: Self-skip guards that cannot fire (`similarity_system`, `lowmid_transient_enhancer`, `resource_exhaustion`)
- **Severity**: LOW
- **Dimension**: Test Hygiene
- **Location**: `tests/auralis/analysis/fingerprint/test_similarity_system.py:110,116,127,162,175,205,239,263`; `tests/auralis/dsp/test_lowmid_transient_enhancer.py:101-102,133-134`; `tests/edge_cases/test_resource_exhaustion.py:82-88`
- **Status**: NEW (sibling of closed #5808 and #6655)
- **Age**: `bc533e03b` 2026-09-14 (similarity), various
- **Effort**: small
- **Description**: Each guard converts a fixture-contract failure into a skip.
  - `test_similarity_system.py` builds its own library with 10 tracks and 10 fingerprints (`populated_library`, `np.random.seed(42)`), then skips at 8 sites on `fingerprint_count < 5` / `< 2` / `< 10`, or `not sim.fit(...)`. A fixture that stops populating (the `Artist(name=...)` without `normalized_name` hazard recorded in project memory makes `TrackRepository.add()` return None silently) would turn all 8 tests into skips instead of failing. `test_library_has_fingerprints` has the right form (`assert fingerprint_count > 0`).
  - `test_lowmid_transient_enhancer.py` skips with "No transients detected - test precondition not met" when the enhancer modifies nothing, on synthetic audio with a `0.6`-amplitude click on a `0.25` sine. That is the regression the test names (`#2202`: the expansion result discarded), so the skip hides it.
  - `test_resource_exhaustion.py:82` does `import psutil` outside the `try`, and the `try` wraps only `psutil.Process()`/`memory_info()`, which cannot raise `ImportError`.
- **Evidence**: single-file run of `test_similarity_system.py` + `test_lowmid_transient_enhancer.py`: `26 passed`, 0 skipped, so every guard is dead today; `test_resource_exhaustion.py:82-88` as above.
- **Impact**: If any precondition breaks, the suite reports skips (invisible to both CI gates, TD6-07) rather than the failure that would have surfaced it.
- **Siblings**: TD6-01.
- **Related**: none.
- **Suggested Fix**: Replace the `pytest.skip` branches with `assert` on the precondition (`assert fingerprint_count >= 5`, `assert np.any(modified_mask), "enhancer left the buffer untouched (#2202)"`), delete the `fit` skip, and move `import psutil` to module scope in `test_resource_exhaustion.py`, deleting the dead `except ImportError`.

##### TD6-06: `tests/performance/test_phase5d_example.py` runs every test twice against a copy of the same fixture, and its `LibraryManager` premise was deleted
- **Severity**: LOW
- **Dimension**: Test Hygiene
- **Location**: `tests/performance/test_phase5d_example.py:1-188`; `tests/performance/conftest.py:201-272`
- **Status**: NEW
- **Age**: `bc533e03b` 2026-09-14 (`test_phase5d_example.py`), `f8181b858` 2025-12-12 (fixtures)
- **Effort**: small
- **Description**: The module docstring and class docstring describe "dual-mode" tests running "with both LibraryManager and RepositoryFactory patterns"; `LibraryManager` no longer exists (#4915). The fixture `performance_data_source` is parametrized `["factory_instance1", "factory_instance2"]` and returns `repository_factory_performance` or `repository_factory_performance_v2`, and the two fixtures (`conftest.py:202-222`, `226-246`) are line-for-line identical (fresh in-memory SQLite engine, `RepositoryFactory`). So each of the 6 tests runs twice against the same implementation, and `repository_factory_performance_v2` has no consumer outside this file, which is the "no variants" rule's own shape. `test_query_by_id_performance` also carries a silent `if not track or not track.id: return` (line 82-83) after a `try/except SQLAlchemyError: pass`, so a failing `add()` makes it pass with no assertion; `test_interface_availability` and `test_method_signatures_consistent` assert only `hasattr`/`callable` on repository attributes (TD6-03).
- **Evidence**: grep: `repository_factory_performance_v2` appears only in `tests/performance/conftest.py:226,250,272`; `grep -rn performance_data_source tests` finds only this file and its conftest.
- **Impact**: Doubled runtime in the nightly job for no added coverage, a docstring that describes deleted code, and one test that cannot fail on its setup.
- **Siblings**: none (`tests/performance/` runs nightly only, #6708).
- **Related**: none.
- **Suggested Fix**: Delete `repository_factory_performance_v2` and the `performance_data_source` param, take `repository_factory_performance` directly, drop the two `hasattr` tests (the repositories are exercised by every other test), turn the `return` into an `assert track`, and drop the `phase5d` marker if nothing else uses it.

##### TD6-07: CI has no skipped-count ratchet, the half of #6657 that was never built
- **Severity**: LOW
- **Dimension**: Test Hygiene
- **Location**: `scripts/check_pytest_baseline.py` (no `skipped` handling), `.github/workflows/backend-tests.yml:177-185`
- **Status**: Regression of #6657 (CLOSED; the Rust build and FFmpeg install landed, the `-rs` summary and skip ratchet in its Suggested Fix did not)
- **Age**: `6a96dea1a` 2026-11-23 (last edit to the script)
- **Effort**: small
- **Description**: `pytest -q -m "not slow" -p no:randomly --durations=25 --junitxml=pytest-results.xml || true` is followed by `check_pytest_baseline.py ... --strict-stale`. `grep -n skip scripts/check_pytest_baseline.py` returns nothing: the checker reads failures and a collected count, never `<skipped>` elements. 29 test modules depend on `shutil.which("ffmpeg")`, 4 on `auralis_dsp`, ~17 on POSIX guards. If the `build-rust-dsp` action or the apt `ffmpeg` step degrades quietly (a cached runner image, a changed path), those tests flip from run to skipped and both gates stay green. `test_no_unaccountable_skips_4691.py` only covers module-level `pytestmark = skip` in `tests/backend`.
- **Evidence**: grep result above; `backend-tests.yml:133` installs ffmpeg, `:158-162` builds the Rust module, neither is followed by a post-condition check.
- **Impact**: The failure mode #4691 exists for (mass skip passing as green) is guarded only by two setup steps that fail loudly today, not by the gate.
- **Siblings**: TD6-05 (skip branches that hide precondition failures).
- **Related**: none.
- **Suggested Fix**: In `check_pytest_baseline.py`, count `<skipped>` in the junit, print the top reasons (`-rs` equivalent) and fail when the count exceeds a checked-in ceiling (`pytest-skips-ceiling.json`, currently the measured CI figure), with `--update` to ratchet down. Extend `test_no_unaccountable_skips_4691.py` to walk `tests/` rather than `tests/backend`.

##### TD6-08: `Integration.test.tsx` is a 539-line reducer test under a "component integration" header, duplicating `store/slices/__tests__/` and `redux-flow.test.tsx`
- **Severity**: LOW
- **Dimension**: Test Hygiene
- **Location**: `auralis-web/frontend/src/components/__tests__/Integration.test.tsx:1-539`; `src/components/__tests__/redux-flow.test.tsx:1-486`
- **Status**: NEW (siblings #5424 closed: double `vi.mock`; #5119 guard test exists)
- **Age**: `b25d63181` 2026-11-17
- **Effort**: medium
- **Description**: The header of `Integration.test.tsx` claims coverage of "Component interaction with Redux store", "WebSocket message subscriptions", "Real-time updates" and "Component composition". The file contains one `render(...)` (line 164, `ConnectionStatusIndicator`), under a `vi.mock('@/contexts/WebSocketContext', ...)` shaped for the providers `test-utils` mounts; the other ~27 tests dispatch actions to a `configureStore` and assert slice state (`queue reordering`, `clearing entire queue`, `cache clearing`, `reconnection attempts`), which `src/store/slices/__tests__/queueSlice.test.ts`, `cacheSlice.test.ts` and `connectionSlice.test.ts` already cover per reducer, and which `redux-flow.test.tsx` (zero `render(` calls; header says "Unit tests for Redux action/reducer flows") covers again as cross-slice flows. Both exceed the 300-line limit, and 11 other specs each hand-write their own `{ isConnected: true, subscribe, ... }` WebSocket context factory over the global `vi.mock('../contexts/WebSocketContext')` in `src/test/setup.ts:24-48` (e.g. `Integration.test.tsx:36`, `redux-flow.test.tsx:60`, `CozyLibraryView.test.tsx:19`, `VolumeScale.test.tsx:38`, `ConnectionStatusIndicator.test.tsx:39`); the comment at `Integration.test.tsx:37-40` records the drift cost (omitting `setResumePositionGetter`/`reissueActiveStreamAs` "throws at render time").
- **Evidence**: `grep -c "render(" Integration.test.tsx redux-flow.test.tsx` = 1 and 0; the slice test files named above.
- **Impact**: Two "integration" files that are not, so the integration layer reads as covered; the shared-mock drift is maintained by hand in 11 places.
- **Siblings**: `src/tests/integration-tests-exercise-production-code.test.ts` (the #5119 guard) is the right mechanism and is not tripped because the file does import production slices.
- **Related**: `/audit-frontend`.
- **Suggested Fix**: Move the single render test into `ConnectionStatusIndicator.test.tsx`, delete the reducer tests that duplicate `store/slices/__tests__/` (keep any genuine cross-slice case, e.g. `playerQueueSync.test.ts` already has them), and fold `redux-flow` into `src/store/__tests__/`. Add `createWebSocketContextMock(overrides?)` to `src/test/` (the setup factory already has the full shape) and use it in the 11 inline factories.

##### TD6-09: `pytest-baseline.json` is empty but still reports `failedTests: 147` and carries a 3 KB changelog in `_comment`
- **Severity**: LOW
- **Dimension**: Test Hygiene
- **Location**: `pytest-baseline.json:2-6`
- **Status**: NEW
- **Age**: `1866f21bd` 2026-11-22
- **Effort**: trivial
- **Description**: `generatedFrom` records `{"totalTests": 6889, "failedTests": 147}` next to `"failures": []`; the script writes it on `--update` (`check_pytest_baseline.py:191`) and the entries have since been removed by hand, as the `_comment` itself explains, so the numbers describe a run that no longer corresponds to the list. The `_comment` is 3107 characters of per-issue removal history (#5169 ... #6709) that git history already holds.
- **Evidence**: `python -c json.load(...)`: `len(_comment) = 3107`, `generatedFrom = {'totalTests': 6889, 'failedTests': 147}`, `failures = []`.
- **Impact**: A reader (or audit) sees "147 failed" in the file that CLAUDE.md says is empty; the long comment makes the file read as a live list.
- **Siblings**: `weak-assertions-baseline.json` and `zero-assertions-baseline.json` have the same long `_comment` (226 and 221 chars, fine).
- **Related**: none.
- **Suggested Fix**: Collapse `_comment` to the two-line usage note ("Known-failing tests (#4562); empty by policy; regenerate from a CI junit artifact") and make the script drop `generatedFrom` (or write `failedTests: 0`) whenever the failure list is empty.

---
- **Merged**: also reported as TD7-19: `pytest-baseline.json` still records `failedTests: 147` beside an empty failures list (Dim 7); folded in here. That copy's evidence is in the dimension file.

#### Dimension 7: Stale Documentation & Comments

##### TD7-01: executors.py docstring says "two pools" and "a third" when there are four
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis-web/backend/core/executors.py:7`, `:11`, `:36-38` (and `:96`, see TD7-06)
- **Status**: NEW
- **Age**: `a4f899592` 2026-10-26 added `TRANSPORT_EXECUTOR` without updating the header; `d06072220` 2026-09-13 added `JOB_EXECUTOR`
- **Effort**: trivial
- **Description**: The module docstring opens "Two explicit pools, installed at lifespan startup", has a section headed "**Why two pools.**", then introduces `STREAM_EXECUTOR`, `IO_EXECUTOR`, "A small `TRANSPORT_EXECUTOR`" and "A third, small `JOB_EXECUTOR`". The code (`_POOLS`) has four pools, and CLAUDE.md says "Four thread pools: stream, I/O, job, transport (#5086)".
- **Evidence**:
  ```
  7: Two explicit pools, installed at lifespan startup, replacing the single
  11: **Why two pools.** Nothing called `loop.set_default_executor(...)`, so all
  36: A third, small `JOB_EXECUTOR` runs full-track mastering-job DSP (#5335).
  169: _POOLS: tuple[_Pool, ...] = (_STREAM, _IO, _JOB, _TRANSPORT)
  ```
- **Impact**: The first thing a reader of the module sees contradicts the registry below it and CLAUDE.md. A fifth pool would copy the wrong count.
- **Siblings**: `~207 to_thread sites` (line 12) is now 259 (`git grep -c to_thread`), a point-in-time number with no marker.
- **Related**: none
- **Suggested Fix**: Reword to "Four explicit pools (streaming, I/O, job, transport)", retitle the section "Why separate pools", change "A third" to "Two small ones", and drop the call-site count or mark it "(at #5086)".

##### TD7-02: `PRAGMA max_page_count` comment is wrong on size and on direction
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis/library/database_engine.py:94-95`
- **Status**: NEW
- **Age**: comment predates the split; moved by `0c1166bb6` 2026-10-22 (#5837), earlier `b02c8543a` 2026-07-29
- **Effort**: trivial
- **Description**: `# Increase max page count for larger working set` over `PRAGMA max_page_count=1073741823  # ~4GB max database`. The page size is never set, so it is SQLite's default 4096 B: 1,073,741,823 pages x 4096 B is about 4.4 TB (4 TiB), not 4 GB. Measured on this venv's SQLite 3.50.4: default `max_page_count` is 4294967294 (about 16 TiB), so the pragma *lowers* the cap, it does not increase it. (The value 1073741823 was the default before SQLite 3.45.)
- **Evidence**:
  ```
  94:        # Increase max page count for larger working set
  95:        cursor.execute("PRAGMA max_page_count=1073741823")  # ~4GB max database
  ```
  `sqlite3.sqlite_version` 3.50.4, `PRAGMA max_page_count` -> 4294967294, `PRAGMA page_size` -> 4096; `git grep page_size -- auralis` finds nothing.
- **Impact**: A reader sizing a library or debugging "database or disk is full" will believe the cap is 4 GB and that the line raises a limit. Neither is true.
- **Siblings**: none
- **Related**: none (behaviour is harmless; whether the pragma should exist at all is a `/audit-engine` question)
- **Suggested Fix**: Either delete the two lines (the default is higher) or fix the comment: "Cap the database at 1073741823 pages (4 TiB at the default 4096-byte page); this is below SQLite 3.45+'s default, kept as a runaway-growth guard".
- **Merged**: also reported as TD4-09: `PRAGMA max_page_count=1073741823` is labelled "~4GB" and is not that (Dim 4); folded in here. That copy's evidence is in the dimension file.

##### TD7-03: Rust `TG_WIN` comment states the wrong sample rate for its duration
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `vendor/auralis-dsp/src/rhythm.rs:46`
- **Status**: NEW
- **Age**: `643023e17` 2025-12-10 (line carried through later rewrites)
- **Effort**: trivial
- **Description**: `const TG_WIN: usize = 384; // tempogram window (frames) ≈ 8.9 s @ 512/44.1k`. 384 frames x 512 / 44100 = 4.46 s. 8.9 s is what the window is at 22.05 kHz (384 x 512 / 22050 = 8.92 s), which is the rate the fingerprint path analyses at (`auralis/analysis/fingerprint/windows.py::FINGERPRINT_SAMPLE_RATE = 22050`; librosa's tempogram default is also sr=22050).
- **Evidence**: `rhythm.rs:46` as above; `windows.py:22` `FINGERPRINT_SAMPLE_RATE: int = 22050`.
- **Impact**: Anyone judging how much of a track the tempo/beat stage sees reads 2x too little. The Rust crate is where the "is this window long enough" question gets asked.
- **Siblings**: `frequency_analysis.rs:55` / `fingerprint_compute.rs:24` label the `air` band "8000-20000 Hz" although analysis is at 22.05 kHz (Nyquist 11 kHz); that is the known air-band ceiling, already tracked.
- **Related**: Existing #6721 (air band stops at 11 kHz)
- **Suggested Fix**: `// tempogram window (frames) ≈ 8.9 s @ 512/22.05k (the fingerprint analysis rate)`.
- **Merged**: also reported as TD4-10: Rust `TG_WIN` comment states its 8.9 s window at the wrong sample rate (Dim 4); folded in here. That copy's evidence is in the dimension file.

##### TD7-05: five comments cite repository finders deleted in #6610
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis/library/models/album.py:74` (`AlbumRepository...get_recent()`), `auralis/library/models/artist.py:72` and `auralis/library/repositories/artist_repository.py:95` (`get_by_name`), `auralis/library/models/genre.py:40` (`get_by_name`), `auralis/library/repositories/track_repository.py:57` (`get_by_artist`)
- **Status**: NEW (the closed sweep #6674 ran 2026-11-22, after #6610 landed on 11-21, and missed these)
- **Age**: `ca2c30488` 2026-11-21 (#6610)
- **Effort**: trivial
- **Description**: #6610 deleted `get_by_name` (artist, genre), `get_recent` (album, track) and `get_by_artist` (track). Comments still describe them as live read paths: "get_by_id/get_by_name legitimately need the collections", "get_by_id/get_by_name load the collection instead", "get_by_id/get_by_name hand the artist straight to to_dict()", "AlbumRepository.get_all()/.search()/.get_recent() via with_expression()", "(extends the get_by_artist fix in #2523)". Only `get_by_id` survives on those repositories (`git grep -E 'def (get_by_name|get_recent|get_by_artist)'` is empty).
- **Evidence**:
  ```
  models/artist.py:72:    # ask for them (get_by_id/get_by_name legitimately need the collections
  models/genre.py:40:    # do not ask for it (get_by_id/get_by_name load the collection instead), in
  repositories/artist_repository.py:95: # Single-artist detail reads: get_by_id/get_by_name hand the artist straight
  models/album.py:74:    # Populated by AlbumRepository.get_all()/.search()/.get_recent() via
  ```
  (the `.sql` migration comments naming `get_recent` / `get_popular` are historical records of a past schema and should stay)
- **Impact**: These comments justify why the `*_count_expr` columns are left `None` on "detail" reads. The claim now refers to methods that cannot be found, which makes the reasoning unverifiable.
- **Siblings**: `auralis/library/repositories/artist_repository.py::_ARTIST_DETAIL_OPTIONS` is the live constant the comment is about.
- **Related**: #6610 (closed), #6674 (closed)
- **Suggested Fix**: Replace each with the surviving names: "get_by_id" alone for artist/genre/album, drop `.get_recent()` from album.py, and reword the `track_repository.py` clause to cite #2523 without naming the deleted method.

##### TD7-06: three comments cite `library/database.py` for behaviour that lives in `database_engine.py`
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis-web/backend/core/executors.py:96`, `auralis-web/backend/config/limits.py:98`, `auralis/analysis/fingerprint/fingerprint_service.py:60`
- **Status**: NEW
- **Age**: `0c1166bb6` 2026-10-22 (#5837 split `database.py`)
- **Effort**: trivial
- **Description**: #5837 moved engine construction (pool sizing, PRAGMAs, FK enforcement, the `0o700` data-dir restriction) out of `database.py` into `database_engine.py`. Three comments still send the reader to `database.py`:
  - `executors.py:96` "(pool_size=5 + max_overflow=5 = 10, auralis/library/database.py)" - the numbers are at `database_engine.py:68-69`.
  - `limits.py:98` "Mirrors the 0o700 hardening ``library/database.py`` already applies to ``~/.auralis``" - it is `database_engine.py:40-43` (`restrict_to_owner`).
  - `fingerprint_service.py:60` "the other two engines on this same library.db (database.py, migration_engine.py) both enable it" - the FK pragma is in `database_engine.py`.
- **Evidence**: `git grep -n 'database\.py' -- auralis auralis-web/backend` (non-test) returns these three plus the `split from database.py` provenance lines (which are correct).
- **Impact**: The pool ceiling in `executors.py` is a safety invariant (IO pool must stay <= the SQLAlchemy ceiling, #4810); its pointer should land on the right file.
- **Siblings**: TD7-01 (same file)
- **Related**: #5837 (closed)
- **Suggested Fix**: Point the three at `auralis/library/database_engine.py`. Better for `executors.py`: import a named constant for the pool ceiling instead of a comment (`_DB_POOL_CEILING = 10` duplicates `pool_size + max_overflow`).

##### TD7-07: frontend comments name selectors and a file deleted by the 2026-11-17 selector sweep
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis-web/frontend/src/store/slices/playerSlice.ts:87` and `:271-272`, `auralis-web/frontend/src/store/slices/queueSlice.ts:285-286`, `auralis-web/frontend/src/config/timing.ts:35-36`, `auralis-web/frontend/src/store/slices/connectionSlice.ts:41`
- **Status**: NEW
- **Age**: `13603c945` 2026-11-17 (#5129, #6040 deleted the selector cluster and `store/selectors/{cache,combined,connection}.ts`)
- **Effort**: trivial
- **Description**: Comments still cite deleted selectors: `playerSlice.ts:87` "selectPlaybackProgress/selectFormattedTime keep reporting..."; `playerSlice.ts:271` "`store/selectors/player.ts` carries the canonical `selectStreaming` / `selectEnhancedStreamingState`" (`selectStreaming` is gone; the other survives only as a `playerSelectors` member); `queueSlice.ts:285` "selectQueueState is exported from store/selectors/index.ts (memoized)" (no such export; `store/selectors/queue.ts` has `selectCurrentQueueTrack`, `selectRemainingTime`, `selectTotalQueueTime`, `selectFormattedRemainingTime`); `timing.ts:35` "feeds canReconnect in selectors/connection.ts" and `connectionSlice.ts:41` "made canReconnect give up" (`canReconnect` and `selectors/connection.ts` do not exist; `git grep canReconnect` finds comments and tests only).
- **Evidence**: `git grep -nw 'selectQueueState\|selectPlaybackProgress\|selectFormattedTime\|selectStreaming' -- auralis-web/frontend/src` -> only these comments.
- **Impact**: `timing.ts` is the "one budget every layer agrees on" file; its justification points at a selector that no longer enforces anything. A reader cannot tell whether reconnect gating still exists.
- **Siblings**: `queueSlice.ts:282` cites `store/selectors/index.ts` for `selectCurrentQueueTrack`; true only because `index.ts` is a barrel.
- **Related**: #6419 (open: three queue selectors have no production consumer) touches the same files; fix the comments in that PR.
- **Suggested Fix**: Delete the dead clauses. `timing.ts`: "the WebSocketManager default, the production cap in useWebSocketConnection and the Redux slice's initial state must stay equal (`connectionSlice.test.ts` pins it)". `queueSlice.ts:285`: drop the sentence. `playerSlice.ts`: say "the playback progress and formatted time read currentTime/duration".

##### TD7-08: `compression_expansion.py` docstring cites `generate_compression`, deleted with `parameter_generator_dynamics.py`
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis/core/processing/base/compression_expansion.py:116-118`
- **Status**: NEW
- **Age**: `b39797900` 2026-11-23 (#6356 deleted `parameter_generator*.py`)
- **Effort**: trivial
- **Description**: "``comp_params`` carries ``threshold``/``attack``/``release`` as well (reporting values, see ``generate_compression``)". `generate_compression` no longer exists (`git grep -w generate_compression` returns only this line).
- **Evidence**: `compression_expansion.py:117`.
- **Impact**: The sentence is the only explanation of why the stage ignores three of its inputs; the pointer to where they are produced is dead.
- **Siblings**: `auralis/core/processing/parameter_generator_eq.py:13` names the deleted ``delta_eq``, but in the past tense ("used to run"), which is acceptable.
- **Related**: none
- **Suggested Fix**: Name the live producer (`mastering_targets.generate_targets_from_fingerprint`, which now emits the compression targets) or say "reporting values from the targets law".

##### TD7-09: WEBSOCKET_API.md and the `TrackPayload` TypedDict omit `album_id`, which `player_state` carries
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis-web/backend/WEBSOCKET_API.md:234-236`, `auralis-web/backend/websocket/outbound/player.py:19-27`, `auralis-web/backend/services/queue_enrichment.py:38-47`
- **Status**: NEW
- **Age**: `c1e162f26` 2026-11-21 (#6586 added `TrackInfo.album_id`)
- **Effort**: small
- **Description**: `TrackInfo.album_id: int | None` (player_state.py) is dumped in every `player_state` snapshot (`state_manager.py:205` does `cast(PlayerStatePayload, state.model_dump())`) and the frontend reads it (`types/ws/base.ts:67`, `artworkService.ts`). The doc lists TrackInfo as `id, title, artists, artist, album, duration, artwork_url, format` and says it is `TrackPayload`; the `TrackPayload` TypedDict has the same eight keys, so `PlayerStatePayload.current_track` is typed narrower than what is sent. `to_track_payload()` builds `queue_changed.tracks` field by field and drops `album_id`, so the same track has `album_id` in `player_state.queue` and not in `queue_changed.tracks`.
- **Evidence**:
  ```
  WEBSOCKET_API.md:234 `TrackInfo` (`TrackPayload`): `id`, `title`, `artists: string[]`, `artist`,
  outbound/player.py: class TrackPayload(TypedDict, total=False): id, title, artists, artist, album, duration, artwork_url, format
  queue_enrichment.py:38 return TrackPayload(id=..., ..., format=track.format)   # no album_id
  ```
- **Impact**: Contract drift between the doc, the TypedDict that is meant to be the wire contract (`tests/backend/test_ws_type_registry_drift_4680.py` pins types, not payload keys) and the emitted frames.
- **Siblings**: `types/ws/base.ts:67` declares `album_id?` optional, so the frontend tolerates it missing from queue frames.
- **Related**: route the behaviour question (should queue frames carry `album_id` so artwork appears for queued tracks?) to `/audit-backend` / `/sync-contracts`.
- **Suggested Fix**: Add `album_id: int | None` to `TrackPayload` and to the doc line, and either add it in `to_track_payload` or document that `queue_changed.tracks` omits it.

##### TD7-10: WEBSOCKET_API.md describes `fingerprint_progress` statuses the backend no longer sends
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis-web/backend/WEBSOCKET_API.md:365-370`; also `auralis-web/frontend/src/types/ws/enhancement.ts:57-62`
- **Status**: NEW
- **Age**: `61f9b0c54` 2026-10-22 (#5777 deleted the blocking-fingerprint path)
- **Effort**: small
- **Description**: The doc says "Sent while a track's fingerprint is computed before streaming: `status: "analyzing" | "complete" | "failed" | "error" | "cached" | "queued"`". `core/stream_fingerprint.py::check_or_queue_fingerprint` is the only emitter and it "Never blocks the stream on generation": it sends `cached`, `queued` and `failed` only. `analyzing`, `complete` and `error` are never produced. The frontend type comment ("Sent by audio_stream_controller.py while computing track fingerprint (fixes #2502)") and the union repeat the old model; `useFingerprintStatus.ts` still has branches for `complete` / `analyzing`.
- **Evidence**: `git grep -nE 'status="' -- auralis-web/backend/core/stream_fingerprint.py` -> `"cached"`, `"failed"`, `"queued" if pending else "failed"`. No `analyzing`/`complete`/`error` literal anywhere in `auralis-web/backend` outside the doc.
- **Impact**: A client author handles three states that cannot occur and gets no description of the real ones ("cached" = the stream is fingerprint-mastered, "queued"/"failed" = standard per-chunk mastering).
- **Siblings**: `ProcessingToast.tsx` has its own `'analyzing'` status (unrelated type).
- **Related**: dead union members in the frontend are a Dim 6 (dead code) item; `/sync-contracts` for the registry.
- **Suggested Fix**: Rewrite the paragraph: sent once at stream start, `status` is `cached` (stream is mastered from the track's fingerprint), `queued` (no fingerprint yet; analysis queued, per-chunk mastering meanwhile) or `failed` (analysis unavailable). Narrow the TS union and drop the "computing" comment.

##### TD7-11: release docs quote schema 34 and fingerprint algorithm 16; live values are 35 and 17
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `docs/releases/CHANGELOG.md:14` and `:68`, `docs/releases/RELEASE_NOTES_1_5_1.md:97-98`
- **Status**: NEW
- **Age**: algorithm 17 `c7423089b` 2026-11-23 (two hours after the docs commit `ebcc19c7c`); schema 35 `5ef8582e4` 2026-12-04
- **Effort**: trivial
- **Description**: `CHANGELOG.md:14` "Database schema 16 -> 34 and fingerprint algorithm 4 -> 16"; `:68` "Algorithm versions 5-16 corrected individual dimensions"; `RELEASE_NOTES_1_5_1.md:97-98` "Database schema: `34`", "Fingerprint algorithm: `16`". `auralis/__version__.py` has `__db_schema_version__ = 35` and `FINGERPRINT_ALGORITHM_VERSION = 17`. The 1.5.1 milestone is still untagged, so these are the live notes. `scripts/check_doc_counts.py` checks CLAUDE.md and `_audit-common.md` only, so `docs/releases/` drifts silently (it just did twice in 11 days).
- **Evidence**: `__version__.py:8` `__db_schema_version__ = 35  # user_settings.single_key_shortcuts ... (#6411)`; `:117` `FINGERPRINT_ALGORITHM_VERSION = 17`.
- **Impact**: The compatibility section of the release notes is what a user reads before upgrading a library; it tells them the wrong migration target.
- **Siblings**: `docs/releases/RELEASE_CHECKLIST_1_5_1.md` (no numbers, clean).
- **Related**: #6391 (open, algorithm-version handshake) is about the runtime, not these docs.
- **Suggested Fix**: Update the four numbers, and extend `check_doc_counts.py` to also assert the schema/algorithm numbers in `docs/releases/CHANGELOG.md` and `RELEASE_NOTES_1_5_1.md` (or replace the literals with "see `auralis/__version__.py`").

##### TD7-12: dsp-engine.md still describes `channel_peak_offset_db` from `phase_correlation`
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `docs/subsystems/dsp-engine.md:111-112`
- **Status**: NEW
- **Age**: `c7423089b` 2026-11-23 (#6355 removed it two hours after the docs commit `ea5281f59`)
- **Effort**: trivial
- **Description**: "the peak is estimated per channel (`channel_peak_offset_db` from `phase_correlation`)". #6355 made the fingerprint measure loudness and crest on the channels, so `lufs + 0.691 + crest_db` is the per-channel peak by measurement and `plan_level` "drops channel_peak_offset_db, the correlation model #6337 added" (commit message). `git grep channel_peak_offset_db` has no hit in code. The live code uses `_PROXY_OFFSET_DB = 0.691` (`auralis/core/processing/mastering_targets.py:34`).
- **Evidence**: `mastering_targets.py:119` `peak_dbfs = current_lufs + _PROXY_OFFSET_DB + current_crest`.
- **Impact**: The doc describes a correlation-based estimate that no longer exists, in the section that explains the loudness plan.
- **Siblings**: `docs/subsystems/fingerprinting.md` is consistent (no mention of the mono-mix measurement).
- **Related**: none
- **Suggested Fix**: "the peak is the fingerprint's per-channel peak (`lufs + 0.691 + crest_db`; the fingerprint measures the channels, not the mono mix, since algorithm 17)".

##### TD7-13: TESTING_GUIDELINES.md lists four backend fixtures that were deleted
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `docs/development/TESTING_GUIDELINES.md:155-156`
- **Status**: NEW
- **Age**: `79368e528` 2026-11-23 (#6500 dropped the dead fixtures, 4 minutes after the docs commit `2b3ec762c`)
- **Effort**: trivial
- **Description**: The "Backend API" fixture table gives `sample_track_ids`, `mock_track_repository`, `mock_album_repository`, `mock_artist_repository`. `tests/backend/conftest.py` now defines `client`, `library_track`, `mock_track`, `mock_library_database`, `mock_repository_factory`, `reset_rate_limits`; the four named fixtures exist nowhere under `tests/`.
- **Evidence**: `git grep -n 'sample_track_ids\|mock_track_repository\|mock_album_repository\|mock_artist_repository' -- tests` is empty; `grep -n 'def ' tests/backend/conftest.py` lists the six above.
- **Impact**: A contributor writing a router test requests a fixture and gets "fixture not found" from a doc that says it exists.
- **Siblings**: none
- **Related**: none
- **Suggested Fix**: Delete `sample_track_ids` from the first row and the three `mock_*_repository` names from the second (`mock_repository_factory` covers them).

##### TD7-14: USER_GUIDE.md omits the Single-key shortcuts setting (#6411)
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `docs/getting-started/USER_GUIDE.md:190` and `:198-212`
- **Status**: NEW
- **Age**: `5ef8582e4` 2026-12-04
- **Effort**: trivial
- **Description**: The Interface tab row lists Theme, Show visualizations and Mini player on close. #6411 added a fourth control, **Single-key shortcuts** (`InterfaceSettingsPanel.tsx:107`, backed by `user_settings.single_key_shortcuts`, schema 35). With it off, the single-key shortcuts in the Keyboard shortcuts table (**M**, **1-3**, **/**, **?**) do not fire, but the section says they always do ("Shortcuts do not fire while you are typing in a text box" is the only condition).
- **Evidence**: `USER_GUIDE.md:190` `| **Interface** | **Theme** ..., **Show visualizations** ..., **Mini player on close** ... |`.
- **Impact**: A user who turned the switch off (or a user reading why `M` does nothing) has no documentation for it.
- **Siblings**: none
- **Related**: none
- **Suggested Fix**: Add **Single-key shortcuts** to the Interface row and one sentence under "Keyboard shortcuts" naming the keys it gates.

##### TD7-15: `src/test/README.md` shows three test files that do not exist and an import that cannot work
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis-web/frontend/src/test/README.md:34-56` (tree), `:98` (import)
- **Status**: NEW (residue; #6679/#6677 moved this file to pnpm/Vitest but kept the examples)
- **Age**: `8ac4e81bf` 2026-11-22
- **Effort**: small
- **Description**: The "Test Structure" tree lists `components/__tests__/BottomPlayerBar.test.tsx`, `hooks/__tests__/usePlayerAPI.test.ts` and `shared/__tests__/GradientButton.test.tsx`; none exists (`git ls-files | grep -E 'BottomPlayerBar|usePlayerAPI|GradientButton'` is empty, and there is no top-level `src/shared/`). The tree also omits `a11y.ts`, `contrast.ts`, `unhandledRequests.ts` and `utils/` that live next to `setup.ts`. The async example imports `waitFor` from `'vitest'` (`import { describe, it, expect, waitFor } from 'vitest'`); vitest exports no `waitFor` (it is `@testing-library/react`'s). Backticks are absent, so the path gate cannot see any of this.
- **Evidence**: `ls auralis-web/frontend/src/test` -> `a11y.ts contrast.ts mocks setup.ts __tests__ test-utils.tsx unhandledRequests.ts utils`.
- **Impact**: Copy-pasting the async example fails at type-check/runtime; the tree sends new contributors to files that are not there.
- **Siblings**: the README's "Coverage Goals" (80%/90%/95%) and "Next Steps" describe aspirations with no enforcement (`vitest.config` has no `thresholds`, by design #4640); acceptable if labelled targets.
- **Related**: none
- **Suggested Fix**: Replace the tree with the real `src/test/` listing plus one real example test per area, and import `waitFor` from `@/test/test-utils`.

##### TD7-16: UPGRADE_PLAN.md tells contributors to re-run Rust validation tests that #5764 deleted
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `vendor/auralis-dsp/UPGRADE_PLAN.md:86-89` (and `:44-46` history)
- **Status**: NEW
- **Age**: `44e4d4335` 2026-10-22 (#5764 deleted `tests/test_{hpss,yin,chroma}_rust_validation.py` and nine bindings)
- **Effort**: trivial
- **Description**: Re-evaluation trigger 2 says to re-run "the Rust validation tests (`tests/test_*_rust_validation.py`, `tests/test_pyo3_channel_axis_guards_4502.py`, `tests/vendor/test_rust_panic_handler.py`)". The glob matches nothing; the other two files exist. The history section also still lists the "11 array-accepting entry points" including `hpss`, `yin`, `envelope_follow`, `apply_multiband_eq`, `detect_onsets`, `process_chunks`; the crate now exposes one binding (`compute_fingerprint`; `lib.rs` header: "The only entry point with a production caller"). `vendor/` is outside the path gate's scope, which is why the glob survived.
- **Evidence**: `find tests -name '*rust_validation*'` is empty; `git grep -n '#\[pyfunction\]' -- vendor/auralis-dsp/src/py_bindings.rs` has one function.
- **Impact**: The upgrade checklist for the crate's next bump names a test set that does not exist, so the re-run step is silently a no-op for the fingerprint path.
- **Siblings**: none
- **Related**: #5764 (closed)
- **Suggested Fix**: Name the fingerprint tests that actually exercise the extension (e.g. `tests/test_fingerprint_extraction.py`) and mark the 11-entry-point list "(at the time of the bump; reduced to one in #5764)". Add `vendor/` markdown to the path gate's `living_docs`.

##### TD7-17: `tempo_estimate` docstring is a decision record about `auralis_dsp.detect_tempo`, which no longer exists
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis/dsp/utils/spectral.py:188-212`
- **Status**: NEW
- **Age**: `44e4d4335` 2026-10-22 (#5764 deleted `detect_tempo`); docstring from #5168 era
- **Effort**: trivial
- **Description**: "Do not wire ``auralis_dsp.detect_tempo`` in here ... is **~25-29x slower** than the NumPy implementation below" - 25 lines of benchmark numbers for a binding that was deleted in #5764 (`git grep detect_tempo -- vendor/auralis-dsp/src` is empty). The docstring also cites `fingerprint_compute.rs::estimate_tempo` as where #4599's work went; the fingerprint's tempo now also exists in `rhythm.rs::estimate_tempo`.
- **Evidence**: `spectral.py:197` "Do not wire ``auralis_dsp.detect_tempo`` in here".
- **Impact**: A public function's docstring spends most of its length warning against wiring a function nobody can import.
- **Siblings**: the same docstring's "#4599's rustfft work was not stranded ..." paragraph is also history.
- **Related**: none
- **Suggested Fix**: Cut to what `tempo_estimate` does (spectral-flux autocorrelation, NumPy, `sample_rate` required) and move the history to the commit message / #5168.

##### TD7-18: two point-in-time test reports sit in `tests/`, one runs a script that does not exist
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `tests/test_phase7b_remaster_suite.md` (184 lines), `tests/backend/test_adaptive_mastering_multistyle_results.md` (240 lines)
- **Status**: NEW
- **Age**: `549d4db0a` 2025-11-27
- **Effort**: trivial
- **Description**: `test_phase7b_remaster_suite.md` is a status tracker ("TESTING NOW", "IN PROGRESS", absolute `/mnt/Musica/...` paths) whose run instructions are `python tests/test_phase7b_remaster_comparison.py`; that file does not exist (`ls tests/test_phase7b*` -> only the `.md`). `test_adaptive_mastering_multistyle_results.md` is a dated (2025-11-27) result report for a mastering engine whose categorical branches are retired. CLAUDE.md says point-in-time material belongs in `docs/archive/`.
- **Evidence**: `git grep -n 'phase7b\|multistyle_results' -- . ':!docs/audits' ':!docs/archive'` -> only the file's own text.
- **Impact**: Looks like live test documentation to anyone listing `tests/`; the commands in it fail.
- **Siblings**: `auralis-web/frontend/.claude/issues/3487/CLOSED.md` (a one-line tracker stub inside `src` tooling dir).
- **Related**: none
- **Suggested Fix**: `git mv` both to `docs/archive/` (or delete); delete the `.claude/issues/3487` stub.

##### TD7-20: two MUI-upgrade baseline dumps from 2026-05-27 are unreferenced and name deleted files
- **Severity**: LOW
- **Dimension**: Stale Documentation & Comments
- **Location**: `auralis-web/frontend/scripts/mui-upgrade-baseline.txt` (360 lines), `auralis-web/frontend/scripts/mui-upgrade-typecheck-baseline.txt` (229 lines)
- **Status**: NEW
- **Age**: `1d274c167` 2026-05-27
- **Effort**: trivial
- **Description**: Point-in-time vitest and `tsc` output captured for the MUI upgrade (MUI is now v9; the upgrade shipped). Nothing references them (`git grep mui-upgrade` outside audits is empty). They list test and source files since deleted (`useAlbumsQuery.test.ts`, `useReduxState.test.tsx`, `selectEnhancedStreamingState src/store/selectors/index.ts:54:87`), so they show up in every grep for those names.
- **Evidence**: `git grep -l 'useReduxState' -- auralis-web/frontend/scripts` -> both files.
- **Impact**: Noise in symbol sweeps and a false suggestion that an MUI baseline still gates something.
- **Siblings**: none
- **Related**: none
- **Suggested Fix**: `git rm` both.

---

#### Dimension 8: Backwards-Compat Cruft & No-Variants

##### TD8-01: `SetQueueRequest` accepts a deprecated `tracks` alias "for one release" that nothing but tests sends
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft
- **Location**: `auralis-web/backend/routers/player_models.py:19-29`
- **Status**: NEW (alias introduced by the closed #6485, 011e3d023; the #6485 fix itself holds)
- **Age**: 011e3d023 2026-12-04
- **Effort**: trivial
- **Description**: #6485 renamed the queue body field `tracks` to `track_ids` and kept `tracks` as an `AliasChoices` alias plus `populate_by_name=True`. Auralis is a single-client desktop app whose frontend ships in the same build, so there is no "next release" for an old client to survive. The frontend sends only `track_ids`: `queueService.setQueue`, `useQueueEditMutations.ts:53`, `usePlayTrack`. Only tests still post `tracks`.
- **Evidence**:
  ```python
  # player_models.py:22-28
  ``tracks`` is accepted as a deprecated alias for one release (``track_ids`` wins when both are sent) ...
  model_config = ConfigDict(populate_by_name=True)
  track_ids: TrackIdList = Field(validation_alias=AliasChoices("track_ids", "tracks"))
  ```
  Test-only senders of the old spelling: `tests/backend/test_player_api_comprehensive.py:303,312,321`, `tests/backend/test_api_workflows_current.py:97`, `tests/backend/test_request_body_constraints_4681.py:62-64`.
- **Impact**: This is the only `AliasChoices` in the backend, so it is a one-off pattern a reader must understand. It keeps the old ambiguous name (`tracks` also means full track objects in responses) alive, and its own test (`test_track_ids_is_accepted`) pins the alias.
- **Siblings**: `config/app.py:36` is the opposite, correct precedent: "Deliberately no backward-compatible alias for the old bare name".
- **Related**: #6485 (CLOSED).
- **Suggested Fix**: Make it `track_ids: TrackIdList`, drop `AliasChoices` and `populate_by_name`. Change the tests above to `track_ids` and delete the alias-precedence test from `tests/backend/test_queue_track_ids_and_processing_track_id_6485.py`.

##### TD8-02: A second, dead `SearchBar` and an unmounted GlobalSearch cluster sit next to the live one
- **Severity**: LOW
- **Dimension**: No-Variants violation
- **Location**: `auralis-web/frontend/src/components/library/SearchBar.tsx` (241 lines), `components/library/Search/*` (7 files, 543 lines), `components/library/Styles/SearchStyles.styles.ts` (111), `components/library/__tests__/SearchBar.test.tsx` (545), `components/library/__tests__/GlobalSearch.test.tsx` (296)
- **Status**: NEW (this is the previous TD8-02; no published issue matches. The only fix landed in 4a538658e: the `_onClose` param was removed and the SearchBar spinner colour was touched, so the dead twin is still being maintained)
- **Age**: `components/navigation/SearchBar.tsx` f17c9ac14 2025-10-15; `components/library/SearchBar.tsx` b21447340 2025-11-23; `components/library/Search/GlobalSearch.tsx` 2025-11-22
- **Effort**: small
- **Description**: Two components named `SearchBar` implement the same debounced input with different APIs. Only `components/navigation/SearchBar.tsx` (94 lines) is mounted, from `components/CozyLibraryView/LibrarySearchControls.tsx:4`. `components/library/SearchBar.tsx` has zero production importers. The `components/library/Search/` cluster (`GlobalSearch`, `SearchInput`, `ResultsContainer`, `ResultGroup`, `SearchResultItem`, `ResultAvatar`), its hook `components/library/Hooks/useSearchLogic.ts` and `SearchStyles.styles.ts` are imported only by each other and by their own tests.
- **Evidence**: `grep -rn "navigation/SearchBar" src` finds exactly one production import. `grep -rn "library/SearchBar\|GlobalSearch" src` finds hits only in the files themselves, in `components/__tests__/AccentTextContrast.test.ts:31`, which lists `library/SearchBar.tsx` for its "loading spinner", and in `design-system/__tests__/spacingTokens.test.ts:68`, which allow-lists `SearchStyles.styles.ts`. `useSearchLogic` is imported only by `GlobalSearch`.
- **Impact**: A behaviour change to search (debounce, a11y name, keyboard hint) can be applied to the dead copy. Two accent-contrast commits touch it, and its roughly 1.4k lines of tests stay green. It also inflates the frontend LOC and design-token census.
- **Siblings**: `components/library/SearchResultsAnnouncement.tsx` is live (used by `CozyLibraryView.tsx:267`), so keep it. Two allow-list entries (`AccentTextContrast.test.ts:31`, `spacingTokens.test.ts:68`) go with the deletion.
- **Related**: Dim 2 (dead code) owns the generic deletion side. This stays here because the unmounted copy shares its name with the live component.
- **Suggested Fix**: Delete `library/SearchBar.tsx`, `library/Search/`, `library/Hooks/useSearchLogic.ts`, `Styles/SearchStyles.styles.ts` and both test files. Remove the two allow-list entries. Run `vitest src/design-system` for the unread-token gate.

##### TD8-03: `HybridProcessor.close()` and its three eviction callers dispose of nothing
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft (speculative seam kept after its only user went)
- **Location**: `auralis/core/hybrid_processor.py:51-58,96-131`, `auralis/analysis/fingerprint/audio_fingerprint_analyzer.py:77-78`, `auralis/core/hybrid_processor_singleton.py:90,97`, `auralis-web/backend/core/processor_factory.py:200,212`, `auralis-web/backend/core/processor_pool.py:87,108-120`
- **Status**: Regression of #4744 (CLOSED "HybridProcessor.close() is a no-op"; it was closed by documenting the no-op, not by removing it). It is the former TD5-03/TD8-08 merge, and no open issue matches.
- **Age**: 048c4f980 2026-08-21
- **Effort**: small
- **Description**: `close()` walks `vars(self)`, skips `_NOT_OWNED_BY_PROCESSOR`, and calls `close()` on any component that has one. The only component that ever did is `AudioFingerprintAnalyzer`, and its `close()` is now `"""No-op: the Rust engine holds no Python-side executor to release."""`. The docstring says so itself: "**Releases nothing today** ... Kept so the next resource needn't plumb a new hook". Three eviction paths still call it, each with a comment saying it releases nothing, and one of them ("Closed redundant processor build") exists only to close a processor that was never used.
- **Evidence**:
  ```python
  # hybrid_processor.py:96-104
  def close(self) -> None:
      """Disposal hook for an evicted processor. **Releases nothing today.** ...
      documented no-op. Kept so the next resource needn't plumb a new hook.
  ```
  ```python
  # processor_pool.py:116   HybridProcessor.close() releases nothing today
  # processor_factory.py:211  close() releases nothing today (#4744); it is the seam, not a thread-pool reclaim.
  ```
  No class under `auralis/core`, `auralis/dsp`, `auralis/optimization` or `auralis/analysis/fingerprint` other than the analyzer and `FingerprintService` defines a `close` that a `HybridProcessor` attribute reaches.
- **Impact**: About 40 lines plus 6 paragraphs of explanatory comments describe a mechanism whose existence needs explaining. The generic `vars()` walk is a latent hazard: any future attribute with a `close` (a file handle, a shared singleton) gets closed on eviction, which is why `_NOT_OWNED_BY_PROCESSOR` had to exist.
- **Siblings**: `AudioFingerprintAnalyzer.close()` plus `__init__: pass`.
- **Related**: #3746 (the original thread-pool leak, gone with the Rust rewrite), #4744.
- **Suggested Fix**: Delete `HybridProcessor.close`, `_closed`, `_NOT_OWNED_BY_PROCESSOR` and `AudioFingerprintAnalyzer.close`. Drop the `.close()` calls in the three eviction paths and the "redundant build" close. Re-add disposal when a real resource arrives, next to that resource.
- **Merged**: also reported as TD5-03: `HybridProcessor.close()` disposal chain releases nothing, and its only reachable target is a documented no-op (Dim 5); folded in here. That copy's evidence is in the dimension file.

##### TD8-04: `LibraryScanner.scan_folder` / `preview_folder` and `scan_single_directory` have no production caller
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft (kept "as a documented convenience method")
- **Location**: `auralis/library/scanner/scanner.py:259-281`, `auralis/library/scanner/scan_stages.py:263-291`
- **Status**: Regression of #4973 (CLOSED; its fix kept `scan_folder`). It was the previous TD8-15 and no open issue matches. The `**kwargs` swallowing from that report is fixed (`scan_single_directory` now forwards them).
- **Age**: 82b88ec81 2026-08-07
- **Effort**: small
- **Description**: `scan_folder`'s docstring says it is "used today by the scanner's own test suite. Has no production caller as of #4973; kept as a documented convenience method rather than deleted". `scan_single_directory` is a one-line `scan_directories([directory])` wrapper whose callers are all performance or stress tests. Production code uses `scan_directories` directly.
- **Evidence**: Callers of `scan_folder`: `tests/backend/test_file_format_support.py:296,317,336`, `tests/backend/test_performance_benchmarks.py:197,230`. Callers of `scan_single_directory`: 20+ sites under `tests/performance/` and `tests/stress/test_edge_cases.py:555`. `grep -rn "scan_folder(\|scan_single_directory(\|preview_folder" auralis auralis-web/backend` finds only the definitions.
- **Impact**: Roughly 45 lines of public-looking scanner API that exist for tests, plus a second result shape (list of dicts vs `ScanResult`) a maintainer must keep in mind.
- **Siblings**: none.
- **Related**: #4973.
- **Suggested Fix**: Delete `scan_folder`, `preview_folder` and `scan_single_directory`. Repoint the 5 `scan_folder` tests at `scanner.file_discovery.discover_audio_files` and the performance tests at `scan_directories([path])`.

##### TD8-05: `track_fingerprints.fingerprint_blob` is read and written by nothing, yet a migration adds it to old databases
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft (DB compat shim for a column nothing uses)
- **Location**: `auralis/library/models/fingerprint.py:96-101`, `auralis/library/migrations/migration_v028_to_v029.sql`, `auralis/library/repositories/fingerprint_upsert_mixin.py:39,90,103`
- **Status**: NEW (#5718 added the migration; #5755 dropped five other unread columns in v26-v28 but not this one)
- **Age**: column 31dfe0c75 2025-12-11; migration 9ef6f63cf 2026-10-26
- **Effort**: small
- **Description**: The ORM comment says "Nothing writes or reads it any more (the float columns are the fingerprint); kept so existing databases need no migration". But schema v29 is a migration whose only job is to `ALTER TABLE ... ADD COLUMN fingerprint_blob` on databases that lack it, so the ORM can select the dead column. The upsert code then carries comments about not clobbering a value no one uses.
- **Evidence**: `grep -rn fingerprint_blob auralis auralis-web/backend` outside tests: the model (`fingerprint.py:101`), three upsert comments/docstrings and the `__version__.py` history line. No `select`, `values` or column list uses it. The v029 SQL says existing rows "get NULL, which is what the column means for a fingerprint stored before quantization".
- **Impact**: Every new install and every upgrade carries a 25-byte BLOB column and a migration to create it. Raw `INSERT ... ON CONFLICT` statements must keep documenting why they leave it alone. v29 exists only because a dead ORM attribute broke reads (#5718).
- **Siblings**: The v26-v28 column drops (#5755) are the precedent.
- **Related**: #5718, #3467 (closed), `/audit-engine` for the library schema.
- **Suggested Fix**: Add a `migration_v035_to_v036.sql` (the next version) with `ALTER TABLE track_fingerprints DROP COLUMN fingerprint_blob`. Delete the ORM attribute and the upsert comments, and bump `__db_schema_version__` and the version history. Keep v029 as history (the runner skips "duplicate column"; DROP COLUMN needs SQLite >= 3.35, the same requirement v26-v28 already set).

##### TD8-06: Wire-contract fields typed optional, and defaulted, "for older backends" that cannot exist
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft
- **Location**: `auralis-web/frontend/src/types/ws/streaming.ts:96-100`, `hooks/enhancement/useStreamMessageHandlers.ts:95-96`, `types/ws/player.ts:37,107-181`, `hooks/player/playerSyncWatermarks.ts:24-27`, `hooks/enhancement/audioChunkIngest.ts:103`, `hooks/enhancement/useStreamSubscriptions.ts:66`
- **Status**: NEW
- **Age**: reason/seq tolerance 549fe2d2f 2026-11-17 and earlier
- **Effort**: small
- **Description**: The frontend and backend ship in one Electron build, but comments justify optionality and fallbacks by "pre-#4659 backends", "a backend older than #4659 sends no reason" and "A message without a numeric seq (an older backend) is always accepted". The backend now always sends these. `send_stream_end` takes `reason: str = "completed"` and always puts it in the payload (`stream_lifecycle.py:132-148`). Every `PlayerStatePayload`/player outbound TypedDict declares `seq: int` as required (`websocket/outbound/player.py:32-84`).
- **Evidence**:
  ```ts
  // streaming.ts:96  Optional so pre-#4659 backends ... still type-check; treat a missing value as 'completed'.
  reason?: 'completed' | 'stopped' | 'errored';
  // useStreamMessageHandlers.ts:95-96
  // A backend older than #4659 sends no reason, and its end always meant completion.
  const reason = message.data.reason ?? 'completed';
  ```
  `seq?: number` appears on 9 raw payload types in `types/ws/player.ts`, and `acceptSeq()` returns `true` for a non-number. The `stream_epoch` fallbacks (`audioChunkIngest.ts:103`, `useStreamSubscriptions.ts:66`, "Older backends send no epoch") are only partly the same case: the backend's `_stream_epoch_var` can be `None` outside a stream context, so check that before removing them.
- **Impact**: The optional types hide a missing field as "unknown, accept" instead of a type error, so a real backend regression that drops `seq` or `reason` is silently absorbed. The comments also point readers at a version skew that cannot happen.
- **Siblings**: `types/ws/streaming.ts:173` and the `stream_epoch` typing.
- **Related**: `/audit-integration` and `/sync-contracts` own the wire-shape correctness side.
- **Suggested Fix**: Make `reason` and `seq` required in the raw TS types. Change `?? 'completed'` to a plain read and make `acceptSeq` take `number`. Update the test builders that omit them, and reword the epoch comments once the `None` case is decided.

##### TD8-07: `Album.artist_name` is an alias of `artist` that the one producer fills with the same value
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft (alias field for a payload shape that no longer exists)
- **Location**: `auralis-web/frontend/src/components/library/Details/useAlbumDetails.ts:22-28,52-53`, `components/library/Details/AlbumHeaderActions.tsx:79`
- **Status**: NEW
- **Age**: 630eb6dea 2025-11-23
- **Effort**: trivial
- **Description**: The local `Album` type in `useAlbumDetails.ts` has both `artist: string` and `artist_name?: string`. `fetchAlbum` sets both from `data.artist ?? UNKNOWN_ARTIST_LABEL`, and the sole reader does `album.artist_name || album.artist`. The backend albums-tracks payload has no `artist_name` field.
- **Evidence**:
  ```ts
  artist: data.artist ?? UNKNOWN_ARTIST_LABEL,
  artist_name: data.artist ?? UNKNOWN_ARTIST_LABEL,   // useAlbumDetails.ts:52-53
  subtitle={album.artist_name || album.artist}        // AlbumHeaderActions.tsx:79
  ```
  `grep -rn artist_name auralis-web/frontend/src` outside tests: only those three lines and a doc example in `libraryService.ts:49`.
- **Impact**: Two names for one value, and a `||` fallback that can never take its second arm.
- **Siblings**: `useAlbumDetails.ts` also declares its own local `Album` in snake_case beside `types/domain.ts::Album`. That is a duplicate-type question for Dim 3.
- **Related**: none.
- **Suggested Fix**: Delete `artist_name` from the interface and the producer, and change the subtitle to `album.artist`.

##### TD8-08: Pure type renames that give one type two names
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft / No-Variants
- **Location**: `auralis-web/frontend/src/components/core/useConnectionStatus.ts:6` (`ConnectionStatusType = ConnectionStatus`), `hooks/enhancement/useEnhancedPlayCommand.ts:54` (`PlaybackWireType = StreamType`), `hooks/websocket/websocketConnectionState.ts:24` (`OutgoingWebSocketMessage = OutgoingCommand`), `store/slices/playerSlice.ts:27` (`PresetName = EnhancementPreset`)
- **Status**: NEW
- **Age**: 5dea5c1c2 2026-10-20 / d1fca07d0 2026-10-28 / 2ae839049 2026-11-17 / #5610
- **Effort**: small
- **Description**: Each line is `export type A = B` with no narrowing, so it is a second spelling of the same type. `ConnectionStatusType` has 2 production users (plus a test), `PlaybackWireType` 2 and `PresetName` 3, all in its own file. `OutgoingWebSocketMessage` is a 6-file production alias for `OutgoingCommand` and is re-exported through `useWebSocketConnection` and `WebSocketContext`. A type test (`types/__tests__/closedUnions.6048.test.ts:26`) pins `PlaybackWireType` equal to `StreamType`, which shows the alias carries no information.
- **Evidence**: `export type ConnectionStatusType = ConnectionStatus;`, `export type PlaybackWireType = StreamType;`, `export type OutgoingWebSocketMessage = OutgoingCommand;`, `export type PresetName = EnhancementPreset;`.
- **Impact**: A reader has to look through the alias to learn it is the same union, and a new member added to one name is assumed to differ. The `OutgoingWebSocketMessage` chain is also one of the re-export hops in TD8-09.
- **Siblings**: `design-system/primitives/{List,Chip,Tooltip,CircularProgress}.tsx` alias MUI `*Props` types (`ListProps = MuiListProps`). That is a deliberate public-surface wrapper and is not flagged.
- **Related**: none.
- **Suggested Fix**: Replace each alias with its target at the 2-6 use sites and delete the aliases, plus the `PlaybackWireType` assertion in `closedUnions.6048.test.ts`.

##### TD8-09: Split re-export blocks kept "so existing importers keep one import site"
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft (re-exports of names whose home moved)
- **Location**: `auralis-web/frontend/src/hooks/enhancement/useAudioStreamingCore.ts:52-62`, `hooks/library/useLibraryQuery.ts:30-42`, `hooks/websocket/websocketConnectionCore.ts:8,22-23`, `hooks/websocket/useWebSocketConnection.ts:34-41`; `auralis/utils/logging.py:250-252`
- **Status**: NEW (the #6684 set held, but #5478, #5840 and #6534 added new blocks of the same kind)
- **Age**: ca49fde62 2026-10-20; ae28fd850 2026-11-23 (logging)
- **Effort**: small
- **Description**: Each module re-exports names defined in a sibling it was split into, with a comment promising "existing importers". With no external consumers the only effect is that importers never moved to the real home.
  - `useAudioStreamingCore.ts` re-exports `StreamingMetadata`, `StreamType`, `StreamingCoreOptions` and `StreamingCoreReturn` from `streamingCoreTypes`. Production code (`useEnhancedSeek.ts:33`, `useEnhancedPlayCommand.ts:37`) and tests import them from the old path. It also re-exports `STREAM_START_WATCHDOG_MS`, which two tests import and "tests import the constant from here" is its stated reason.
  - `useLibraryQuery.ts` re-exports five types from `libraryQueryTypes`; `useLibraryQueries.ts:13` imports `LibraryQueryOptions` through it.
  - `websocketConnectionCore.ts` has `export * from './websocketConnectionState'` plus `handleSocketFrame`. `websocketConnectionLifecycle.ts:19`, `useOutgoingChannel.ts:24`, `components/core/AppTopBar.tsx:8` and `useConnectionStatus.ts:4` import state types through it. `useWebSocketConnection.ts` re-exports them again for `WebSocketContext`, a second hop.
  - `auralis/utils/logging.py:252` re-exports `SanitizingFormatter` and `install_sanitizing_formatter` ("so callers keep importing it from here") under `# noqa: E402, F401`. The backend already imports `auralis.utils.log_formatter` directly (`config/bootstrap.py:152`). Only `auralis/cli/fetch_artwork.py:34` and `tests/auralis/utils/test_log_sanitize_nonstr_5393.py:22` use the re-export.
- **Evidence**: Quoted comments: "Re-exported for the existing importers of this module; the definitions live in ./streamingCoreTypes (#5478)", "both are re-exported here so existing importers keep one import site", "re-exported so callers keep importing it from here".
- **Impact**: The import graph shows consumers of a barrel that is really a pass-through, and a name can have two valid import paths. The Python block needs a `noqa` that hides a real circular-import hazard (`logging` imports `log_formatter`, which imports `logging`).
- **Siblings**: `useWebSocketConnection.ts` (the second hop).
- **Related**: #6684 and #5775/#5827 (CLOSED, same class); Dim 9 for barrel size.
- **Suggested Fix**: Repoint the 8 production importers and the tests at the defining modules (`streamingCoreTypes`, `libraryQueryTypes`, `websocketConnectionState`, `useStreamStartWatchdog`, `auralis.utils.log_formatter`). Then delete the re-export statements and the `noqa`.

##### TD8-10: Deletion-narration comments that the widened breadcrumb gate cannot match
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft (breadcrumb comments)
- **Location**: see Evidence (13 sites)
- **Status**: Regression of #6680 (CLOSED; the gate was widened in `scripts/check_breadcrumbs.py` and its run is clean, but the same narration regrows in forms its patterns do not cover). #6680 and #6257 are the previous two cycles.
- **Age**: mixed, 2025-12 to 2026-11-23
- **Effort**: trivial
- **Description**: `python scripts/check_breadcrumbs.py` reports "none found". The remaining comments narrate deleted or relocated code with no live purpose, and match no `NARRATION` alternative. They lack an issue ref (the regex requires `#N` on the same clause), or use "were deleted", "moved from root" or "no longer needed" instead of "was removed in #N".
- **Evidence** (each is history with no constraint on live code):
  - `auralis-web/backend/routers/enhancement.py:84-89` is a 6-line comment with no code below it: "Moved to routers/processing_api.py (#5073): GET /api/processing/parameters was owned by this router ... It now lives on create_processing_router()".
  - `auralis-web/frontend/src/hooks/library/index.ts:11` and `hooks/player/index.ts:16`: "// New hooks moved from root" (a stale migration note above ordinary exports).
  - `hooks/shared/useConnectionRedux.ts:17-20`: "the rest had no production caller and were deleted". It also says the one remaining hook is "read by ConnectionStatusIndicator, an unmounted component tracked in #5628", so it is a dead hook (Dim 2).
  - `hooks/library/useInfiniteAlbums.ts:5`: "Replaces the former useAlbumsQuery + useInfiniteScroll pattern (both removed, #6287)".
  - `services/api/cacheShapeGuards.ts:15-16`: "Renamed from the retired client's old filename in #6197, two months after the retirement" (a leftover from the previous TD8-01).
  - `hooks/websocket/useWebSocketMessages.ts:14-16`: "the prior hook's manager-version / manager-ready machinery is no longer needed".
  - `auralis/dsp/utils/adaptive_loudness.py:60-62`: "(A bass/transient reduction used to follow, but it sat behind a test that was always true ... and has been removed.)"
  - `vendor/auralis-dsp/src/rhythm.rs:23`: "Ported from the now-deleted root-level `fingerprint-server` crate".
  - `auralis-web/backend/routers/metadata_batch.py:67-70`: "model_dump() emits field names (track/disc), not the track_number/disc_number aliases". Those aliases were deleted in #6260 (`metadata_models.py:36-39` says so), so this comment now describes a thing that no longer exists.
  - Ten routers carry a "create_X_router() used to be one N-line closure ..." paragraph: `routers/albums.py:69`, `artwork.py:48`, `enhancement.py:57`, `files.py:45`, `library_scan.py:54`, `metadata.py:48`, `player_deps.py:28`, `playlists.py:43`, `processing_deps.py:22`, `similarity.py:45`. The second half of each (how `Depends()` wiring works) is live and should stay. The "used to be" opener is history.
- **Impact**: This is the same maintenance loop as #4088, #4293, #4649, #5034, #5820, #6257 and #6680: the gate catches the phrasing it knows and the narration regrows in another. The metadata_batch comment is actively misleading.
- **Siblings**: `design-system/tokens/*.ts` headers ("Split from the former monolithic tokens.ts (#4079)", 8 files) are borderline. The note is short and sits above live "Do not add cross-category..." rules, so it is left out.
- **Related**: none.
- **Suggested Fix**: Delete the listed comments (or only the history sentence where live design text follows). Do not extend the regex again: `used to be` / `moved to` / `were deleted` all have legitimate present-tense uses, so a wider gate will false-positive on legitimate comments (see `config/app.py:36`, `converted_wav_registry.py:21`). A review-time rule is the practical gate.

##### TD8-11: `backfill_filepath_keys()` runs on every library open for a v017-to-v018 migration, 17 versions ago
- **Severity**: LOW
- **Dimension**: Backwards-Compat Cruft (DB compat shim for a schema already migrated past)
- **Location**: `auralis/library/database.py:96-106`, `auralis/library/repositories/track_repository_maintenance.py:87-124`, `auralis/library/models/track.py:50-58`
- **Status**: NEW
- **Age**: bc8c5c528 2026-08-13 (schema v18)
- **Effort**: medium
- **Description**: The comment says the v017-to-v018 migration "adds tracks.filepath_key but cannot fill it", so `LibraryDatabase.__init__` calls `backfill_filepath_keys()` on every open ("Idempotent: matches nothing on every start after the first"). The column's comment says `Nullable so the v017->v018 migration can add the column before the backfill runs; every write path populates it`. The current schema is v35, v32 made the index unique, and every write path fills the key. So each start still runs the `WHERE filepath_key IS NULL` loop, and the column stays `Mapped[str | None]` with `get_by_path` code written to tolerate NULL.
- **Evidence**:
  ```python
  # database.py:101-106
  try:
      self.repositories.tracks.backfill_filepath_keys()
  except Exception as e:  # noqa: BLE001 - never block startup on a backfill
      warning(f"filepath_key backfill skipped: {e}")
  ```
  Tests: `tests/auralis/library/test_filepath_case_matching_4842.py:209,221,235` exercise it directly.
- **Impact**: A one-shot upgrade step is a permanent startup path. It adds one indexed query per open and a swallow-all `except`, and it blocks making the column NOT NULL (the previous report's "NOT NULL tightening candidate").
- **Siblings**: `batch_processor.py:128` (NULL `file_mtime` "pre-v22 rows") is the same shape but is a cheap, data-defensive guard, not a startup pass.
- **Related**: `/audit-engine` (library) for the NOT NULL correctness side. #4842 (CLOSED).
- **Suggested Fix**: Run the backfill once, from a version-gated migration step. A SQL `UPDATE tracks SET filepath_key = filepath WHERE filepath_key IS NULL` is exact on Linux but not on case-folding platforms, so keep `make_filepath_key` in Python as a post-migration hook in `migration_steps` rather than in `LibraryDatabase.__init__`. Then drop the nullable annotation and the per-start call.

#### Dimension 9: File / Function / Module Complexity

##### TD9-01: 37 ratchet ceilings sit above their file's current size (218 lines of silent regrowth room)
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: `loc-ceilings.json` (entries listed below); script `scripts/check_loc_ratchet.py`
- **Status**: Regression of #6701 (its "ceiling has slack" half; #6701 lowered 35 slack ceilings on 2026-11-22 and the slack has built up again)
- **Age**: 2b43da8fa 2026-12-04 (last edit to `loc-ceilings.json`, which lowered `ffmpeg_probe.py` to 195; the rest was not touched)
- **Effort**: trivial
- **Description**: `python3 scripts/check_loc_ratchet.py` (read-only) reports `+ 37 file(s) shrank; lower the ceiling` while printing `OK`, so the gate stays green. Every shrunken file may regrow to its old ceiling without CI noticing, which defeats the point of "ceilings written at each file's own closed size" (#6268). The previous report's TD9-01..09 split targets are all enrolled now, and none of them is among the 37. `loc-ceilings.json` has 193 entries. The only entries above 300 are `config/limits.py` (300) and `CozyLibraryView.tsx` (335, open #6413).
- **Evidence** (`current < ceiling`; the slack is the difference):
  - Large slack: `auralis-web/backend/routers/fingerprint_status.py` 138 < 208 (70); `auralis/services/artwork_service.py` 102 < 137 (35); `auralis-web/backend/services/library_auto_scanner.py` 251 < 271 (20); `auralis/analysis/loudness_meter.py` 265 < 280 (15); `auralis/analysis/loudness_filters.py` 108 < 116 (8); `auralis/player/queue_controller.py` 257 < 264 (7); `auralis-web/backend/services/playback_service.py` 288 < 293 (5); `auralis-web/backend/routers/artwork.py` 236 < 241 (5).
  - Smaller slack (1-4 lines each): `auralis-web/backend/config/startup/tempfiles.py` 245 < 249; `auralis-web/backend/core/chunk_cache_manager.py` 268 < 269; `auralis-web/backend/core/chunk_streaming.py` 138 < 139; `auralis-web/backend/core/converted_wav_registry.py` 246 < 247; `auralis-web/backend/core/processing_engine.py` 288 < 289; `auralis-web/backend/core/stream_seek.py` 169 < 172; `auralis-web/backend/core/streamlined_processor_disposal.py` 111 < 115; `auralis-web/backend/main.py` 128 < 129; `auralis-web/backend/routers/cache_streamlined.py` 225 < 228; `auralis-web/backend/routers/fingerprint_queue.py` 221 < 222; `auralis-web/backend/routers/library_scan.py` 258 < 259; `auralis-web/backend/routers/system.py` 219 < 222; `auralis-web/backend/security/path_allowlist.py` 114 < 115; `auralis-web/backend/security/path_errors.py` 76 < 78; `auralis-web/backend/services/artwork_providers/musicbrainz.py` 98 < 99; `auralis-web/backend/websocket/connection_manager.py` 271 < 272; `auralis-web/backend/ws_handlers/playback_commands.py` 197 < 199; `auralis-web/backend/ws_handlers/seek_command.py` 128 < 132; `auralis-web/frontend/src/hooks/enhancement/useAudioStreamingCore.ts` 246 < 249; `auralis-web/frontend/src/hooks/enhancement/useStreamMessageHandlers.ts` 193 < 194; `auralis-web/frontend/src/hooks/websocket/useWebSocketConnection.ts` 231 < 232; `auralis/analysis/fingerprint/fingerprint_storage.py` 239 < 242; `auralis/core/hybrid_processor.py` 280 < 281; `auralis/dsp/dynamics/brick_wall_limiter.py` 290 < 291; `auralis/io/loaders/ffmpeg_command.py` 109 < 111; `auralis/library/database_engine.py` 132 < 133; `auralis/library/migration_backup.py` 164 < 166; `auralis/player/enhanced_audio_player.py` 289 < 291; `auralis/player/gapless_playback_engine.py` 273 < 274.
  - `routers/system.py` and `services/playback_service.py` have uncommitted edits in the working tree (other terminals), so their final sizes may move.
- **Impact**: A 138-line file with a 208-line ceiling can regrow 50% before the gate objects. `artwork_service.py` was a #6701 split target (ceiling 137, file 102).
- **Siblings**: TD9-02 (sibling gate gap: nothing makes the shrink report fail).
- **Related**: #6268 (ceilings at each file's own size), #6701 (closed), #6413 (open, the 335 ceiling).
- **Suggested Fix**: Run `python3 scripts/check_loc_ratchet.py --update` once (it only lowers) and commit `loc-ceilings.json`, after the parallel terminals' commits land. Then add a `--strict-shrink` mode that exits 1 when a ceiling exceeds the current size by more than a small allowance (for example 0). Call it from the `gates` job in `backend-tests.yml`, mirroring `--strict-stale` on the pytest and frontend baselines. A PR that shrinks a file then has to lower the ceiling in the same commit, and the slack cannot build up again.

##### TD9-02: `setup_routers` is one 238-line function of 15 copy-pasted create/include/log blocks
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: `auralis-web/backend/config/routes.py:44-281`
- **Status**: NEW (#5166, the router-factory split, is closed; its subject was the `create_*_router` factories, not this registration function)
- **Age**: ca1660983 2026-11-21 (the file has uncommitted edits in the working tree)
- **Effort**: small
- **Description**: A single function does everything: unpack `deps`, then 15 repetitions of `x_router = create_x_router(get_repository_factory=get_component('repository_factory'), ...)`, `app.include_router(x_router)` and `logger.debug("... router registered")`. Five optional includes (`processing_api`, `cache_streamlined`, `similarity`, `similarity_graph`, `fingerprint_queue`) each wrap the include in their own `try/except Exception` with a near-identical `logger.warning(... exc_info=True)`. The file is 281 lines and has no ceiling (under 300, so the gate allows it). Seven of the log lines still say "(Phase 2 RepositoryFactory enabled)", a phase that is long over.
- **Evidence**: `config/routes.py:44` `def setup_routers(app: FastAPI, deps: dict[str, Any]) -> None:` runs to the end of the file at line 281. Repeats: `get_repository_factory=get_component('repository_factory')` appears in 13 factory calls. 5 `try:` blocks follow the same shape (`from routers.X import create_X_router` then include, with `except Exception as e: logger.warning(...)`).
- **Impact**: Adding a router means editing a 238-line function in the middle. The graceful-degradation policy (#2324, #6601) is copy-pasted five times, so a change to it needs five edits.
- **Siblings**: TD9-03 and TD9-04 (other long single-function registrars and handlers in `auralis-web/backend/`).
- **Related**: #6601 (one try per similarity router).
- **Suggested Fix**: Split by axis into `_include_core_routers(app, ctx)` (health, system, settings, files, enhancement, artwork, playlists, library, tracks, library_scan, fingerprint_status, metadata, albums, artists, player: always on) and `_include_optional_routers(app, ctx)` (processing, streamlined cache, similarity family). Add one helper, `_include_optional(app, label, importer)`, that owns the single `try/except + warning(exc_info=True)` policy. `setup_routers` shrinks to unpack, call the two helpers, log. Drop the "Phase 2 RepositoryFactory enabled" suffixes while there. Acceptance: `setup_routers` under 40 lines, `routes.py` still under 300, and the route table (`app.routes` paths) unchanged: assert it by diffing the route list before and after.

##### TD9-03: `upload_files` is 198 lines: one loop body does validate, spool, probe, store, insert and clean up
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: `auralis-web/backend/routers/files_upload.py:42-239`
- **Status**: NEW (the nesting guard #5839 was fixed for this function in `53ce32a2a`, which flattened it; the length remains)
- **Age**: 8e1ea5024 2026-12-04
- **Effort**: small
- **Description**: The nesting guard passes, but the function still holds the whole per-file pipeline inside a `for file in files: try:` body. 129 of its lines are code. Inside are the extension check and audit log, the capped read, the budget admission, the magic-byte check, a nested `_write_temp` closure, header probing, the storage-quota admission, the move to permanent storage, the track dict, the repository insert with its `track_added` flag, and a `finally` that unlinks both the temp file and the orphaned permanent file.
- **Evidence**: `files_upload.py:42` `async def upload_files(` ends at line 239 (`return {"results": results}` at 239). The cleanup contract is the comment at roughly lines 185-187 (permanent file left behind when the insert failed, #5968): it sits 150 lines away from the code that moves the file.
- **Impact**: This function regressed on nesting once (#5968 took it to depth 5). Its length is why: every new upload rule is one more block in the same loop body.
- **Siblings**: TD9-04, `routers/processing_upload.py::upload_and_process` (107 lines), `routers/metadata_batch.py::batch_update_metadata` (126 lines) in TD9-05.
- **Related**: #5968 (closed), #5839 (closed, the guard).
- **Suggested Fix**: Extract `_validate_and_read(file) -> bytes` (extension, size cap, budget, magic bytes: everything before the temp write), `_ingest_one(file, content, ...) -> UploadResult` (temp write, probe, move, insert) and a small `_UploadCleanup` context manager that owns the temp-file and orphan unlink in its `__exit__`. The loop becomes about 12 lines calling them and appending to `results`. Acceptance: no function over 60 lines in the module, `tests/regression/test_control_flow_nesting_5839.py` still green, upload tests unchanged.

##### TD9-04: `stream_normal_audio` is a 215-line function, and the issue that deferred it is closed
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: `auralis-web/backend/core/stream_normal.py:38-252`
- **Status**: NEW (the original deferral note in #5481, group 2, pointed at #5032, which is now CLOSED, so nothing tracks it)
- **Age**: f41f26642 2026-11-22
- **Effort**: medium
- **Description**: The WebSocket normal-stream entry point runs from permit acquisition to temp-WAV release in a single function: permit and repository checks, track lookup with filepath validation, the FFmpeg-format decode-to-temp-WAV conversion with its hold key, a nested `_get_audio_info` closure, chunk-geometry arithmetic, the resume-position handling, `_send_stream_start`, the call into `stream_normal_chunks`, and a `finally` that releases the permit and the temp-WAV hold. 106 of the lines are code.
- **Evidence**: `stream_normal.py:38` `async def stream_normal_audio(` ends at 252. The `finally` at about lines 199-212 carries three separate releases (permit, conversion hold, look-ahead state). The sibling `stream_enhanced_audio_from_position` in `stream_seek.py:45` is 125 lines of the same setup and teardown shape.
- **Impact**: The two streaming entry points repeat the permit, temp-WAV hold and `finally` choreography, and the playback-critical teardown is easy to change on one path only.
- **Siblings**: `stream_seek.py::stream_enhanced_audio_from_position` (125), `stream_protocol.py::send_pcm_chunk` (149 lines, 76 of them code), TD9-05.
- **Related**: #5032 (closed, split the pumps out), #4713 (PID-tagged temp WAVs).
- **Suggested Fix**: Extract `_resolve_playable_source(controller, track_id) -> _Source` (lookup, validation and the optional temp-WAV conversion, returning the hold key), and `_StreamLease` (an `asynccontextmanager` that acquires the permit and releases permit plus conversion hold, which also serves `stream_seek.py`). What remains in `stream_normal_audio` is start-position maths, `_send_stream_start` and the chunk pump call (about 60 lines). Acceptance: `stream_normal_audio` under 100 lines and both stream paths use the same `_StreamLease`.

##### TD9-05: Python function-length census refresh: 48 functions over 100 physical lines (was 76)
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: see the table (`ast` scan of `auralis/` and `auralis-web/backend/`, nested functions included)
- **Status**: Existing: #5481 (census, group 3; its acceptance asks for a re-run to update the numbers, not a new issue)
- **Age**: census #5481 2026-09-13
- **Effort**: medium (per function: small)
- **Description**: The census is down from 76 to 48. Two of #5481's named worst cases are resolved: `compute_windowed_fingerprint` and `load_with_ffmpeg` are no longer over 100, and `scan_directories` dropped from 292 to 140 lines. `ContinuousMasteringBranch.apply` (219, #5481 names it at 197) and `_render_to_sink` (156, named at 209) are still listed. The docstring-heavy or data-table entries (`get_preset_anchors` is 106 code lines but 3 statements; `adjust_stereo_width_multiband` is 38 code lines; `next_track` 23 code lines; `validate_file_path` 38) are not debt and should be removed from any future count: counting code lines (excluding blanks, comments, docstrings) leaves about 30. Proposed extractions, in order of code lines (physical, code):
  | Function | Physical / code | Extraction axis |
  |---|---|---|
  | `auralis/core/mastering_branches/continuous.py:78` `ContinuousMasteringBranch.apply` | 219 / 130 | A linear chain of 14 stage calls with a `StageRecorder`. Extract three phase methods that each take and return `(processed, recorder)`: `_apply_low_end_stages` (notches, makeup gain, bass, sub-bass, transient, warmth), `_apply_spectral_stages` (exciter, clarity, presence, air) and `_finalize_level` (soft clip, stereo, loudness maximizer, file-level normalize). Move the 40-line normalize block, including the #5559 file-gain choice, into `_normalize_to_file_target(processed, unpacker, recorder, verbose)`. |
  | `auralis/core/mastering_prepare.py:87` `prepare_file` | 155 / 87 | The comments already name the steps: `_fingerprint_step`, `_read_metadata`, `_detect_resonances` (middle 30 s window plus band-context scaling, lines 58-116) and `_scan_song_peak` (the whole-song peak loop, lines 118-150). `prepare_file` becomes the sequence. |
  | `auralis/core/mastering_chunk_loop.py:124` `_render_to_sink` | 156 / 83 | Extract the chunk read/process/write `while read_pos < total_frames` loop into `_stream_chunks(...)` and the `chunks_processed != total_chunks` completeness check into `_verify_chunk_count`. |
  | `auralis/core/simple_mastering.py:143` `_master_file_impl` | 127 / 97 | Split into prepare, render and finalise steps (it shares them with `mastering_prepare`). |
  | `auralis/library/metadata_editor/batch.py:26` `batch_update` | 144 / 95 | Per-file validate, write and rollback into `_update_one`; the loop only aggregates results. |
  | `auralis-web/backend/services/queue_set_mixin.py:93` `_set_queue_impl` | 131 / 85 | Separate validation of the incoming list, the engine mutation and the state-manager sync. |
  | `auralis/library/scanner/scanner.py:118` `scan_directories` | 140 / 84 | Down from 292. Remaining: directory walk, per-batch dispatch and result merge into three helpers. |
  | `auralis-web/backend/routers/metadata_batch.py:28` `batch_update_metadata` | 126 / 80 | Same shape as `upload_files` (TD9-03): `_update_one_track` plus aggregation. |
  | `auralis-web/backend/core/level_transition.py:68` `smooth_transition` | 143 / 79 | Compute the plan (gain steps) apart from applying it. |
  | `auralis/core/stages/bass_enhancement.py:16` `apply` | 121 / 78 | One method per branch (boost vs de-congestion, as the pipeline's own comments describe). |
  | `auralis-web/backend/core/stream_protocol.py:143` `send_pcm_chunk` | 149 / 76 | Frame build, send and backpressure accounting. |
  | `auralis-web/backend/routers/system.py:54` `websocket_endpoint` | 134 / 77 | Handshake, receive loop and cleanup. `system.py` has uncommitted edits. |
  | `auralis-web/backend/core/chunked_processor.py:68` `ChunkedAudioProcessor.__init__` | 114 / 74 | A constructor that long should delegate to `_init_geometry`, `_init_plan_cache` and `_init_locks`. |
  | `auralis-web/backend/ws_handlers/playback_commands.py:54` `handle_play_enhanced` | 114 / 73 | Validate, resolve the track, start the stream. |
  | `auralis-web/backend/core/chunk_segment_extraction.py:27` / `chunk_file_loading.py:33` | 129 / 69, 130 / 60 | Both are mostly docstring plus a clamp-and-slice core; trim the docstrings first. |
  The rest (about 20) have 50-70 code lines: `gapless_playback_engine.advance_with_prebuffer` 155 / 67 (peek-load-commit retry; extract the commit-under-lock step), `playlist_membership_mixin.add_track` 150 / 65, `streamlined_worker._process_chunk` 125 / 66, `routers/library_scan.scan_library` 135 / 60, `config/startup/shutdown._stop_components` 133 / 58, `unified_loader.load_audio` 121 / 57, `job_execution.execute_job` 119 / 55, `job_lifecycle.process_job` 105 / 55, and so on.
- **Evidence**: `python3` `ast` scan (`end_lineno - lineno + 1`) over `auralis/**.py` and `auralis-web/backend/**.py`; 48 results above 100 physical lines; largest are 238 (`setup_routers`, TD9-02), 219, 215 (TD9-04), 198 (TD9-03).
- **Impact**: Informational. Each long function is harder to unit-test at sub-step granularity.
- **Siblings**: TD9-02, TD9-03, TD9-04.
- **Related**: #5481 (open), #5166 (closed, router factories), #5032 (closed).
- **Suggested Fix**: Update #5481's numbers to this table (76 to 48) rather than file anything new. Take the functions opportunistically with their next feature change. If one dedicated pass is justified, `ContinuousMasteringBranch.apply` and `prepare_file` are the best first cuts because their steps are already named in comments. Add `scripts/check_function_length.py`-style counting of code lines (not physical lines) if a gate is ever wanted.

##### TD9-06: Playlist loading with loading/failed state is hand-written in two places inside two menu hooks, and four more hooks hand-roll the same abort/mounted/loading shape
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: `auralis-web/frontend/src/components/library/Items/tracks/useTrackContextMenu.ts:41-65`; `auralis-web/frontend/src/components/library/Controls/AddToPlaylistMenu.tsx:26-57`; also `hooks/fingerprint/useSimilarTracks.ts:122-259`, `components/library/Hooks/useSearchLogic.ts:49-158`, `hooks/library/useLibraryScan.ts:44-179`, `hooks/library/useFingerprintCoverage.ts:79-155`
- **Status**: NEW
- **Age**: 0d05e8c8f 2026-11-18 (`useTrackContextMenu`); 0f7d0598c 2026-10-27 (`AddToPlaylistMenu`)
- **Effort**: small (the playlist hook), medium (the shared abort shape)
- **Description**: `useTrackContextMenu` (173-line hook, 4 `useState`, 7 callbacks, a 70-line inline action list) owns `playlists`, `isLoadingPlaylists`, `playlistsFailed` and `fetchPlaylists`. `AddToPlaylistMenu` owns `playlists`, `loading`, `loadFailed` and `attempt` with an `AbortController` effect around `getPlaylists`. Two implementations of "load playlists, track loading, track failed, retry" with different abort semantics (the menu aborts, the hook does not). `components/playlist/usePlaylistData.ts` is a third consumer of `getPlaylists`. Beyond playlists, `useSimilarTracks` (`findSimilar` 105 lines), `useSearchLogic` (`performSearch` about 90 lines, not memoized), `useLibraryScan` (`handleScanFolder` 110 lines) and `useFingerprintCoverage` each re-implement `AbortController` ref + `mountedRef` + loading/error state. `mountedRef`/`isMountedRef` appears in 7 files. Shared helpers `useSupersedingAbort` and `useLatestRequestGuard` exist but are used in only 5 places.
- **Evidence**: `useTrackContextMenu.ts:45-48` `const [playlists, setPlaylists] = useState<playlistService.Playlist[]>([]); const [isLoadingPlaylists, ...]; const [playlistsFailed, ...]`; `AddToPlaylistMenu.tsx:26-29` `const [playlists, setPlaylists] = useState<Playlist[]>([]); const [loading, ...]; const [loadFailed, ...]; const [attempt, ...]`. `grep -rlE "mountedRef|isMountedRef"` finds `usePlayTrack.ts`, `useFingerprintCoverage.ts`, `useAPIHealthPoll.ts`, `usePlaybackWithDecay.ts`, `useWebSocketConnection.ts`, `usePlaylistData.ts` and `useLibraryScan.ts`.
- **Impact**: A fix to abort or failure handling (the #4614 and #5645 fixes) lands in one copy and not the other. `useTrackContextMenu` carries two jobs (menu position plus action list, and playlist loading) in one function.
- **Siblings**: TD9-07, TD9-08. See #6414 (open) for the larger hooks; none of these six is in it.
- **Related**: Dimension 3 (duplication) of this audit. Same pattern as #4614/#5645/#5650.
- **Suggested Fix**: Extract `usePlaylistChoices(enabled)` returning `{ playlists, loading, failed, retry }` with the `AddToPlaylistMenu` abort semantics, and use it in both. `useTrackContextMenu` then drops about 25 lines and keeps menu position plus actions. Second step: a `useAbortableRequest()` hook that returns `{ run(fn), abortAll }` and owns the controller and mounted bookkeeping, built on the existing `useSupersedingAbort`; migrate `useSimilarTracks`, `useSearchLogic`, `useLibraryScan` and `useFingerprintCoverage` to it. Acceptance: `grep -rlE "mountedRef|isMountedRef" src` shrinks from 7 to 2 or fewer (`useWebSocketConnection` keeps its own).

##### TD9-07: `TrackListViewContent` mixes a virtualizer, roving-tabindex keyboard handling and infinite scroll in one 235-line component
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: `auralis-web/frontend/src/components/library/Views/TrackListViewContent.tsx:40-276`
- **Status**: NEW
- **Age**: 19f8ddc0d 2026-12-04
- **Effort**: small
- **Description**: The component is a 276-line file (under 300, no ceiling) with 1 `useState`, 3 `useEffect`, 2 mirrored refs, a `handleListboxKeyDown` (about 40 lines) and `handleListboxFocus`, plus the virtualized render. It does three jobs: virtualization, WAI-ARIA listbox roving tabindex (#5011, #6069) and the near-end `onLoadMore` trigger.
- **Evidence**: `TrackListViewContent.tsx:56-76` roving-tabindex state (`activeIndex`, `tabStopIndex`), `:111` and `:128` the two effects (load-more and focus), `:156` `handleListboxKeyDown`, `:199` `handleListboxFocus`.
- **Impact**: Each of the three concerns has had its own fixes and each fix edits this one function. The file is within 24 lines of the ratchet limit and unlisted.
- **Siblings**: `useQueueKeyboardReorder` (114 lines, same keyboard-reorder family), `QueuePanelExpanded` (199 lines).
- **Related**: #5011, #6069.
- **Suggested Fix**: Extract `useRovingListbox({ count, scrollToIndex, firstVisible, lastVisible })` returning `{ activeIndex, tabStopIndex, onKeyDown, onFocus }`, and `useLoadMoreNearEnd(lastItem, count, hasMore, isLoadingMore, onLoadMore)`. The component keeps the virtualizer and the render (about 120 lines). Add a one-line ceiling entry for the new hook file and the shrunk component.

##### TD9-08: `ConnectionDetailsPanel` is a 236-line JSX component built from two identical inline-styled status blocks
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: `auralis-web/frontend/src/components/shared/ConnectionDetailsPanel.tsx:25-261`
- **Status**: NEW
- **Age**: 0f7d0598c 2026-10-27
- **Effort**: trivial
- **Description**: No hooks, 100% inline `style={{...}}` objects. The "WebSocket" (line 82) and "API Connection" (line 127) blocks are the same label, dot and text row with different props. The status header block repeats the same dot style a third time.
- **Evidence**: `ConnectionDetailsPanel.tsx:82` `{/* WebSocket Status */}`; `:127` `{/* API Status */}`; both open with `marginBottom: tokens.spacing.md, paddingBottom: tokens.spacing.md, borderBottom: ...` and a `width: '8px', height: '8px', borderRadius: '50%'` dot.
- **Impact**: A tweak to the status row has to be made three times. This is the shape of the "declarative render tree, left alone" decision in the previous report, except that here the repetition is literal.
- **Siblings**: TD9-07; the other 20 components of 150-240 lines in the list below are single render trees without repetition and are left alone.
- **Related**: Dimension 4 (design tokens): the inline dot sizes `'8px'` and `'12px'` are hardcoded.
- **Suggested Fix**: Extract `StatusDot({ color, size, pulsing })` and `StatusRow({ label, connected, detail })` in the same folder (they will live in 40 lines); the panel drops to about 110 lines.

##### TD9-09: About 40 shipped frontend hooks and components over 100 lines that no issue covers (the open #6414 names only 10)
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: see Evidence (AST scan of `src/`, excluding tests, mocks and `.d.ts`)
- **Status**: NEW (the remainder of the census; #6702 and #6703 are closed and did their four named items, #6414 is open for ten hooks)
- **Age**: various
- **Effort**: medium
- **Description**: 79 function hits over 100 lines (about 72 distinct). Mostly declarative JSX components (left alone, as decided last time: `createComponents` 275, `createCrudService` 132, `useAppShortcuts` 151 (a data table), `StyledButton`, `StyledSlider`, `MediaCard`, `AlbumCharacterPane`, `ScanStatusCard`, `CacheStatsDashboard`, `VolumeControl`, `TrackRow`). The ones with real logic that no issue names:
  - `hooks/api/useRestAPI.ts:70` `useRestAPI` 208 lines in a 277-line file: its `request` `useCallback` (lines 102-200) is about 100 lines of timeout, abort, sequence bookkeeping and error mapping. Extract `request` into `executeRequest(...)` in `restRequest.ts` as a plain function, leaving `useRestAPI` as wiring around it.
  - `hooks/library/useLibraryQueryFetchers.ts:49` 156 lines: three paths sharing request bookkeeping by design (documented). Leave.
  - `hooks/fingerprint/useSimilarTracks.ts:121` (`findSimilar` 105 lines): see TD9-06.
  - `components/library/Hooks/useSearchLogic.ts:46` 145 lines: see TD9-06; `performSearch` is also not a `useCallback`.
  - `components/library/useBatchOperations.ts:49` 142 lines: four near-identical bulk handlers over `runExclusive`; extract a `bulkOperation({ run, successMessage, failMessage })` factory.
  - `hooks/library/useLibraryScan.ts:39` 141 lines: see TD9-06.
  - `hooks/enhancement/useEnhancedPlayCommand.ts:100` 135 lines, `useStreamChunkHandler.ts:23` 132, `usePlayEnhanced.ts:121` 124, `useEnhancedSeek.ts:62` 110, `useTrackSelection.ts:46` 128, `useProgressBarDrag.ts:30` 119, `useQueueKeyboardReorder.ts:31` 114, `useQueueEditMutations.ts:23` 105: each has one function or callback of 100-135 lines (`useEnhancedPlayCommand` 3 callbacks, `useStreamChunkHandler` 2, `useEnhancedSeek` 4; `useProgressBarDrag` and `useQueueEditMutations` have 8-9 small ones, so check before splitting). Extract the pure computation of each (selection range maths in `useTrackSelection`, drag maths in `useProgressBarDrag`, reorder maths in `useQueueKeyboardReorder`) into plain functions that can be unit-tested without `renderHook`.
  - Components with state and logic: `Player.tsx:45` 204 lines, `QueuePanelExpanded.tsx:41` 199, `ComfortableApp.tsx:38` 192, `AlbumDetailView.tsx:41` 174, `PlaylistDetailView.tsx:37` 172, `PlaylistList.tsx:63` 129. `AlbumDetailView` and `PlaylistDetailView` share a detail-view structure (header, list, actions): check for a shared `useDetailViewActions` before splitting each.
- **Evidence**: node + TypeScript compiler scan (script kept in the scratchpad only), measured by `getStart()`-`getEnd()` line span; 79 hits over 100. Hook and effect census: only five functions have more than 6 combined `useState`/`useReducer`/`useEffect` calls: `useLibraryQuery` 9 (8 state, 1 effect, 79 lines), `useFingerprintCoverage` 8 (5+3, 84 lines), `useLibraryPagination` 8 (7+1, 200 lines), `useMetadataForm` 7 (5+2, 152 lines), `useSettingsDialog` 7 (6+1, 210 lines). The last three are Existing #6414. The first two are cohesive (see Checked clean).
- **Impact**: Maintenance only. The long callbacks are hard to test below the hook level.
- **Siblings**: TD9-06, TD9-07, TD9-08.
- **Related**: #6414 (open), #6702/#6703 (closed, did their named items), #5628 (33 orphaned components, a separate topic).
- **Suggested Fix**: Treat as a ceiling-tracked backlog like #6414 says: do `useRestAPI.request` and `useBatchOperations` first (mechanical), then the three pure-maths extractions. Do not file one ticket per hook.

##### TD9-10: 76 frontend test and mock files exceed 300 lines (42,643 lines); 9 exceed 800
- **Severity**: LOW
- **Dimension**: File / Function / Module Complexity
- **Location**: `auralis-web/frontend/src/**/__tests__/*.test.ts(x)`, `src/test/mocks/handlers.ts`
- **Status**: NEW (aggregate; no open issue covers test-file size, only #6420 on one fixture file)
- **Age**: various
- **Effort**: large (not worth doing as one change)
- **Description**: Aggregate finding as the brief asks. 76 of the 77 TS/TSX files over 300 lines are tests or mocks (baseline 75 total; +2 since baseline). The rule in CLAUDE.md is stated for modules and components, so this is informational. The worst five:
  1. `hooks/enhancement/__tests__/usePlayEnhanced.test.ts` 1678
  2. `hooks/library/__tests__/useLibraryQuery.test.ts` 1586
  3. `hooks/player/__tests__/usePlayerStateSync.test.ts` 1451
  4. `test/mocks/handlers.ts` 1265 (the one non-test file in the set, a shared MSW handler table)
  5. `hooks/api/__tests__/useRestAPI.test.ts` 1229
- **Evidence**: `find auralis-web/frontend/src \( -name '*.ts' -o -name '*.tsx' \) -exec wc -l {} + | awk '$1>300'`: 77 results; 33 are over 500 and 9 over 800. Python tests are not counted (the Python rule applies to `auralis/` and `auralis-web/backend/`).
- **Impact**: A 1,678-line test file for one hook usually means the hook is doing too much (`usePlayEnhanced` is also on the function list above, 124 lines). These files are slow to navigate.
- **Siblings**: TD9-09 (the same hooks).
- **Related**: #6420 (open, one 417-line fixture file).
- **Suggested Fix**: Do not split tests on their own. When a hook from TD9-09 or #6414 is extracted, split its spec along the same boundary (one spec file per extracted unit). `test/mocks/handlers.ts` can be split by API domain (library, player, enhancement, system) into `test/mocks/handlers/*.ts` with an `index.ts` aggregate. No ceiling; leave the gate as it is (tests are excluded from the ratchet by design).

#### Dimension 10: Audit-Finding Rot

##### TD10-01: `.agents/commands/audit-engine.md` mirror is stale (schema v34 vs v35)
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.agents/commands/audit-engine.md:33` (mirror of `.claude/commands/audit-engine.md:33`)
- **Status**: NEW
- **Age**: 5ef8582e4 2026-12-04 (changed the source and not the mirror)
- **Effort**: trivial
- **Description**: `scripts/sync_agent_commands.sh --check` exits 1 and names two stale files: `.agents/commands/audit-engine.md` and `.agents/commands/fix-issue.md`. The `fix-issue.md` one is the other session's uncommitted work and is expected. The `audit-engine.md` one is a real finding. Commit `5ef8582e4` (#6411) added "v35 added `user_settings.single_key_shortcuts`, #6411" to the Library row of the source, and the mirror still says "schema v34 ... v34 dropped the unconsumed ... columns, #6683" with no v35 clause.
- **Evidence**: `diff .claude/commands/audit-engine.md .agents/commands/audit-engine.md` differs on line 33 only (`schema v35; ... v35 added user_settings.single_key_shortcuts, #6411` against `schema v34`). `scripts/check_doc_counts.py` reports DB schema version 35.
- **Impact**: A ZCode user running `/audit-engine` gets a Library premise one migration behind. Nothing in CI runs `--check`; only `/audit-sync` Phase 4 does (`.claude/commands/audit-sync.md:71`), so the mirror drifts between syncs.
- **Siblings**: None. All other `.agents/commands/*.md` files and the four `source-command-audit-*` wrappers pass `--check`.
- **Related**: TD10-12 (the sync lag).
- **Suggested Fix**: Run `scripts/sync_agent_commands.sh` once the other session has committed `fix-issue.md`. Otherwise copy only `audit-engine.md`. Optionally add `scripts/sync_agent_commands.sh --check` to the `backend-tests.yml` `gates` job so a commit that touches `.claude/commands/` cannot leave the mirror stale.

##### TD10-02: `_audit-common.md` Sibling Detection still lists the deleted `AVAILABLE_PRESETS` as a live mirror
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/_audit-common.md:221`
- **Status**: NEW
- **Age**: 15dcf4c23 2026-09-13 (text written); the symbol was deleted in #6240 (~2026-10-24, `proactive_buffer.py` history)
- **Effort**: trivial
- **Description**: The "Enhancement preset list mirrored instead of imported" row says `auralis-web/backend/core/proactive_buffer.py` (`BUFFER_PRESET` / `AVAILABLE_PRESETS`, a deliberate local mirror). `AVAILABLE_PRESETS` has no definition and no reference anywhere in `auralis/`, `auralis-web/` or `tests/`. `proactive_buffer.py:25` defines only `BUFFER_PRESET = "adaptive"`. `audit-backend.md:118` already says "the test-only `AVAILABLE_PRESETS` was deleted in #6240", so two skills contradict each other.
- **Evidence**: `grep -rn AVAILABLE_PRESETS --include='*.py' --include='*.ts' --include='*.tsx' auralis auralis-web tests` returns 0 hits. `auralis-web/backend/core/proactive_buffer.py:25: BUFFER_PRESET = "adaptive"`.
- **Impact**: An auditor following the row greps for a mirror that is gone, or reports its absence. The row is also the cited authority for Dim 3's "mirrored constant lists" check.
- **Siblings**: `audit-tech-debt.md` Dim 3 (line 232) names `core/proactive_buffer.py` correctly and does not cite the symbol.
- **Related**: None.
- **Suggested Fix**: Edit line 221 to "`core/proactive_buffer.py` (`BUFFER_PRESET`, a deliberate local literal; the test-only `AVAILABLE_PRESETS` list was deleted in #6240)". Then re-mirror.

##### TD10-03: `audit-engine.md` places `_smooth_unit` in `continuous_space.py`, but it is now `smooth_unit` in `core/utils/smooth_curves.py`
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/audit-engine.md:25` and `:83`
- **Status**: NEW
- **Age**: 836abeef2 2026-10-25 (text); the rename was 17882dbfb 2026-11-21 (#6596)
- **Effort**: trivial
- **Description**: Line 25 anchors `_smooth_unit` to `continuous_space.py` (`ProcessingSpaceMapper`, `_smooth_unit`). Line 83 (Dim 2 "Coordinate derivation") says "`_smooth_unit()` uses `tanh` ...". #6596 consolidated it into one guarded public `smooth_unit(value, center, scale)` in `auralis/core/utils/smooth_curves.py:27`, which `continuous_space.py:14` imports. The `_smooth_unit` name has no definition anywhere in `auralis/`. The gate cannot see a `file::symbol` anchor that is written in prose.
- **Evidence**: `grep -rnw _smooth_unit auralis auralis-web/backend --include='*.py'` returns 0 hits. `auralis/core/processing/continuous_space.py:14: from ..utils.smooth_curves import CREST_CENTER_DB, CREST_SCALE_DB, smooth_unit`.
- **Impact**: The Dim 2 checklist item points an auditor at a function that does not exist. The real bounded-mapping guard lives in `smooth_curves.py`, and `continuous_space.py` only calls it.
- **Siblings**: `.agents/commands/audit-engine.md` (re-mirror).
- **Related**: None.
- **Suggested Fix**: Line 25: drop `_smooth_unit` from the `continuous_space.py` entry and add `core/utils/smooth_curves.py` (`smooth_unit`, the one guarded S-curve, #6596). Line 83: "`smooth_unit()` (`core/utils/smooth_curves.py`) uses `tanh` ...".

##### TD10-04: `backend-specialist.md` puts `ConnectionManager.connect()` in `config/globals.py`, but #6696 moved it
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/agents/backend-specialist.md:31`
- **Status**: NEW
- **Age**: d7d29213f 2026-11-07 (text); the move was 8656b45e6 2026-11-22 (#6696)
- **Effort**: trivial
- **Description**: "The connect-time Origin check is `ConnectionManager.connect()` in `config/globals.py`, not the rate limiter or validator." `ConnectionManager` and the origin allowlist now live in `auralis-web/backend/websocket/connection_manager.py` (`async def connect` at line 122, `build_ws_origins` at line 39). `config/globals.py:6` itself says "The WebSocket `ConnectionManager` lives in `websocket/connection_manager.py`."
- **Evidence**: `grep -n "class ConnectionManager" auralis-web/backend/config/globals.py` returns nothing. `auralis-web/backend/ws_handlers/connection.py:118` still says "Origin check is delegated entirely to ConnectionManager.connect".
- **Impact**: A backend specialist sent to the Origin check opens `config/globals.py` and finds a re-export stub.
- **Siblings**: `.claude/commands/audit-security.md:34,118` and `audit-concurrency.md:96` already use the `websocket/connection_manager.py` path. `_audit-common.md:31` lists `globals.py` in the config package, which is still correct.
- **Related**: None.
- **Suggested Fix**: Change "`ConnectionManager.connect()` in `config/globals.py`" to "`ConnectionManager.connect()` in `websocket/connection_manager.py`".

##### TD10-05: `audit-frontend.md` says `useArtworkUpdates` and `useScanProgress` "still hand-roll a subscribe effect"
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/audit-frontend.md:80`
- **Status**: NEW
- **Age**: 7029fa50a 2026-11-17 (text); the fix was 82e5df2b0 2026-11-22 (#6633, CLOSED)
- **Effort**: trivial
- **Description**: Dim 3 "Subscription lifecycle" says the two hooks "still hand-roll a subscribe effect". #6633 ("Two hooks hand-roll the same module-level refcounted WebSocket subscription", CLOSED) moved both onto `createSharedSubscription(...)` in `useWebSocketMessages.ts`. `useArtworkUpdates.ts:24` imports it. `useScanProgress.ts` keeps one `useEffect` at line 251 that calls the shared helper, not a hand-rolled subscribe.
- **Evidence**: `git show 82e5df2b0` message: "createSharedSubscription(types, handler, onLastRelease) in useWebSocketMessages.ts now owns that". The skill sentence names these two hooks as the known exceptions.
- **Impact**: An audit run now lists the two hooks as a known exception and either skips them or re-files #6633.
- **Siblings**: `frontend-specialist.md` has no equivalent claim.
- **Related**: None.
- **Suggested Fix**: Replace the clause with "`useArtworkUpdates` and `useScanProgress` share one refcounted subscription through `createSharedSubscription` in the same file (#6633)".

##### TD10-06: `audit-tech-debt.md` Phase 1 dumps the `tech-debt` label with `--limit 500`, but 745 such issues exist
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/audit-tech-debt.md:62-64`
- **Status**: NEW
- **Age**: 1b7b51352 2026-05-30
- **Effort**: trivial
- **Description**: Line 64 is `gh issue list --limit 500 --state all --label tech-debt ...`. There are now 745 `tech-debt` issues (`issues.json` carries 745 labelled; the run's `issues_tech_debt.json` has 745), so the command as written silently drops 245 of them. The comment on line 62 says the block follows the canonical dump with "--limit 100000 + truncation assertion", but the block holds no assertion. `_audit-common.md:190` defines it with a `highest.json` check, and line 63 does not run it.
- **Evidence**: `python3 -c` over `issues.json`: 6463 issues, 745 with label `tech-debt`. The prior-report dedup step relies on this file.
- **Impact**: A run that follows the skill literally dedups against 500 of 745 tech-debt issues, so closed or open matches are missed and findings are re-reported as NEW. This audit's own file reaches 745 only because the orchestrator deviated from the skill text.
- **Siblings**: None. `audit-search.md:87` uses `--limit 1000 --state open`, and 110 issues are open, so it is safe.
- **Related**: None.
- **Suggested Fix**: Use `--limit 100000` on line 64 and add the `highest.json` truncation assertion from `_audit-common.md` after line 63. Better, derive `issues_tech_debt.json` with `jq` from `issues.json` and drop the second `gh` call.

##### TD10-07: The `skipped tests (py)` metric counts string literals and 17 conditional environment skips as "skipped tests"
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/audit-tech-debt.md:138` (grep) and the metric-notes table (no note for this metric)
- **Status**: NEW
- **Age**: 1b7b51352 2026-05-30
- **Effort**: trivial
- **Description**: The regex `@pytest\.mark\.(skip|skipif|xfail)` over `tests` reads 19 in `baseline.txt`. Two hits are not skips: `tests/regression/test_check_weak_assertions_zero_5807.py:66,68` hold `"@pytest.mark.skip(reason='x')\n"` and `"@pytest.mark.xfail\n"` inside a string literal that is the fixture for the weak-assertion checker. The other 17 are all `skipif` on tool or platform availability (`shutil.which("ffmpeg") is None`, `os.name != "posix"`, `sys.platform == "win32"`, `geteuid() == 0`, and so on). There is no unconditional `skip` and no `xfail` in the tree. The number reads as 19 skipped tests and Dim 6 treats it as the rot census, while the real count of unconditional skips or xfails is 0.
- **Evidence**: `grep -RInE '@pytest\.mark\.(skip|skipif|xfail)' tests` yields 19 lines. 17 are `skipif(<environment predicate>)`.
- **Impact**: The report's Baseline Snapshot overstates test-skip debt by 19, and the Dim 6 agent starts from a list in which nothing is debt.
- **Siblings**: `skipped tests (ts)` was already anchored in #6279 for the same prose-match reason.
- **Related**: None.
- **Suggested Fix**: Anchor the grep to a decorator line (`^\s*@pytest\.mark\.(skip|xfail)\b`) and report `skipif` on its own line labelled "conditional (environment) skips". Add a row to the metric-notes table: "`skipped tests (py)` — unconditional skip/xfail only; `skipif` on ffmpeg or POSIX is availability, not debt". Today that reads 0.

##### TD10-08: The `prose deferrals` note says deferred work "lives" here, but 0 of its 9-10 hits are deferrals
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/audit-tech-debt.md:128` (grep) and the `prose deferrals` row of the metric-notes table (line 165)
- **Status**: NEW
- **Age**: 0930c998f 2026-08-12 (regex); #4564 era (note)
- **Effort**: trivial
- **Description**: The note reads "This repo writes deferrals as prose ... so this is where its deferred work lives." That was true before CLAUDE.md principle 5 and the `TODO(#NNNN)` sweep (#6599/#6600 turned the last prose deferrals into markers). `baseline.txt` reads 10 (a live re-run reads 9; the tree shifted). Reading the 9 live hits: 4 are HTTP 503 wording (`routers/errors.py:29,30,151`, `similarity_common.py:118`, "temporarily unavailable"), 1 is `queryRetry.ts:40` ("501 Not Implemented"), 2 are "never revisits"/"never revisited" in prose about state (`fingerprint_storage.py:207`, `similarity_graph_repository.py:105`), 1 is `atomic_write.py:135` ("temporarily changing the umask"), and 1 is the already-counted `TODO(#5484)` in `security_headers.py:124` (4+1+2+1+1 = 9). No hit is an untracked deferral.
- **Evidence**: The `grep -RIniE 'for now|temporarily|workaround|revisit|not implemented'` output, non-test, 9 lines live (10 in `baseline.txt`), as above.
- **Impact**: Reports quote ~10 as a "recall-only" proxy for hidden deferred work. The real untracked deferral count is 0, and the one genuine hit is already a counted marker.
- **Siblings**: TD10-07 and TD10-09 are the same class: a metric whose regex drifted from its meaning.
- **Related**: `/audit-tech-debt` Dim 1 owns the marker census (Existing marker work is not re-argued here).
- **Suggested Fix**: Narrow the regex to `\b(for now|workaround|revisit (later|once|when)|until (we|someone|the))\b` and drop bare `temporarily`/`not implemented` (HTTP wording). Rewrite the note to "now expected near 0; a hit is a candidate to convert into `TODO(#NNNN)`, not an indicator that deferred work lives here".

##### TD10-09: The `@ts-ignore/@ts-expect-error` metric reads 42 although non-test code has 0 and 12 hits are prose
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/audit-tech-debt.md:131`
- **Status**: NEW
- **Age**: 1b7b51352 2026-05-30
- **Effort**: trivial
- **Description**: `grep -RInE '@ts-(ignore|expect-error)' auralis-web/frontend/src | wc -l` reads 42 (a repo-wide figure in `baseline.txt`). 30 are real directives, all in `test`/`__tests__` paths: they are `@ts-expect-error` type-contract assertions in the specs. 12 are prose, mostly JSDoc in those same specs ("each `@ts-expect-error` fails the build if ..."), and `src/test/setup.ts:8` is one `@ts-ignore`. No non-test file carries any. This is the same prose/test dilution that #4564 and #5451 removed from the `'any'` metric (non-test and comment-filtered), and this metric was not given it.
- **Evidence**: `grep -RInE '@ts-(ignore|expect-error)' auralis-web/frontend/src | grep -vE 'test|__tests__|\.spec\.|/mocks/'` returns 0 lines.
- **Impact**: A reader sees 42 suppressions and may propose a type-safety push, while shipped code has none and the in-test ones are intentional contracts.
- **Siblings**: The `'any' non-test` line carries the correct filters.
- **Related**: None.
- **Suggested Fix**: Report `@ts-ignore/@ts-expect-error (non-test)` using `grep -vE "$NON_TEST" | grep -vE "$TS_COMMENT_LINE"`, and keep the raw count as "incl. tests" for continuity. Add a metric-notes row.

##### TD10-10: `_audit-common.md` stage-sibling row names `hf_budget.py` as the only shared helper; `deficit_boost.py` is a second
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/_audit-common.md:209`; also `.claude/commands/_audit-common.md:15`, `audit-engine.md:24`, `verify-dsp.md:25`, `.claude/agents/dsp-specialist.md:17` (all name `hf_budget.py` only)
- **Status**: NEW
- **Age**: 362f997ef 2026-10-23 (text); `deficit_boost.py` added in bacb99d44 2026-11-20 (#6619)
- **Effort**: trivial
- **Description**: The "Named mastering stage inconsistency" row says "All 12 stage modules under `auralis/core/stages/` (air_enhancement ... transient_shaper; `hf_budget.py` is a shared helper, not a stage)". `auralis/core/stages/` has 14 modules: 12 named stages plus two helpers, `hf_budget.py` and `deficit_boost.py` (the "shared skeleton of the deficit-driven bandpass boost stages", #6619, imported by `presence_enhancement.py` and `mid_warmth.py`). The 12 count is right. The helper note is incomplete, so a sweep of "every file in the dir must honour the copy/sample-count/dtype contract" would treat `deficit_boost.py` as a 13th stage or miss that it carries the stage contract on behalf of two stages.
- **Evidence**: `ls auralis/core/stages/` shows 14 non-`__init__` modules. `grep -n deficit_boost .claude/commands/*.md .claude/agents/*.md` returns 0 hits.
- **Impact**: Minor: the contract check on the shared boost skeleton is not named, so it is the module most likely to be skipped. It is also the single place where a dropped `.copy()` would affect two stages at once.
- **Siblings**: The five files listed under Location. `grep -c hf_budget` hits the same five places.
- **Related**: `/audit-engine` Dim 1 (sample integrity) owns the contract check itself.
- **Suggested Fix**: In `_audit-common.md:209`, say "`hf_budget.py` and `deficit_boost.py` are shared helpers, not stages; `deficit_boost.py` carries the copy/sample-count contract for presence and mid_warmth, so check it as a stage". Add `deficit_boost.py` wherever `hf_budget.py` is listed.

##### TD10-11: Test-count claim "~8,600 test functions (1,095 files)" is stale in `_audit-common.md` and `CLAUDE.md`
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/_audit-common.md:57`; `CLAUDE.md:177`
- **Status**: NEW (Dim 7 owns `CLAUDE.md`; reported here for the skill copy and handed over)
- **Age**: not blamed (counts move per commit)
- **Effort**: trivial
- **Description**: `python3 scripts/check_doc_counts.py` recomputes 1114 test files and 8723 test functions. Both docs say 1,095 files and ~8,600 functions. The validator only warns on a stale test count (it fails on router, analysis-file, tests-subdir and repository counts), so the gate stays green. Router (20), analysis files (76), library repositories (12), docs topic dirs (13) and schema version (35) all match.
- **Evidence**: `check_doc_counts.py` output: "Test files 1114 / Test functions 8723". `CLAUDE.md:177`: "~8,600 test functions (1,095 files)".
- **Impact**: Cosmetic. The structural counts that gate audits are right.
- **Siblings**: The two copies are the pair `CLAUDE.md` instructs to update together.
- **Related**: Dim 7.
- **Suggested Fix**: Update both lines together to ~8,700 / 1,114 (or reword to "~8,700 test functions across ~1,100 files" so it does not drift per commit).

##### TD10-12: `/audit-sync` BASELINE is 419 commits behind HEAD, the root cause of TD10-03 to TD10-05
- **Severity**: LOW
- **Dimension**: Audit-Finding Rot
- **Location**: `.claude/commands/audit-sync/BASELINE` (`b2a74181e`, 2026-11-17)
- **Status**: NEW
- **Age**: 7029fa50a 2026-11-17
- **Effort**: small
- **Description**: The claim-level counterpart to the path gate was last run against `b2a74181e`; `git log b2a74181e..HEAD` has 419 commits. Three of the findings above (smooth_unit rename #6596, hand-roll fix #6633, ConnectionManager move #6696) and the mirror drift (TD10-01) all landed after that baseline. TD10-02 predates the baseline (deleted ~2026-10-24), so the last sync also missed an item inside its own window.
- **Evidence**: `cat .claude/commands/audit-sync/BASELINE` is `b2a74181e 2026-11-17`; `git log --oneline b2a74181e..HEAD | wc -l` is 419.
- **Impact**: Skill claims about closed work age at roughly 30 commits a day. Every full audit run reads premises up to 18 days stale.
- **Siblings**: None.
- **Related**: None.
- **Suggested Fix**: Run `/audit-sync` (fixes TD10-01 to TD10-05 and TD10-10 as a batch), then update `BASELINE`. Consider running it as the last step of `/audit-tech-debt` Phase 4 so the lag cannot exceed one audit cycle.

## Deferred

- **TD2-13, TD2-14**: ship-or-delete product decisions, the same shape as #4861. Do not delete mechanically.
- **TD3-04** (`api/responseGuards.ts`, `services/api/cacheShapeGuards.ts`) and **TD9-07** (`TrackListViewContent.tsx`): these files had uncommitted edits from parallel sessions during the run (response-guard work, roving-tabindex work). Re-verify after those land.
- **TD9-01**: two of the 37 slack ceilings (`routers/system.py`, `services/playback_service.py`) had uncommitted edits. Lower the other 35 now and those two after their work commits. `--update` lowers every shrunk entry, so do not run it over someone else's WIP.
- **TD2-12**: no CI workflow runs mypy. Of the 9 local errors, 2 are in `services/playback_service.py`, which had uncommitted edits. Only the two implicit re-exports are Dim 2 debt. Route the rest to `/audit-backend`.
- **TD9-05**: Existing #5481 (function-length census). The refreshed count is 48 Python functions over 100 lines (the census said 76).

## Appendix: per-dimension skipped (existing issues) and checked-clean notes

Observation, not a finding: a live git worktree sits at `.claude/worktrees/adaptive-stereo-width` (74 MB). Stale skill copies inside it show up in repo-wide greps.

### Dimension 1: Stale Markers

#### Findings

#### Skipped (existing issues)
- `auralis-web/backend/core/job_config.py:64` `TODO(#5098)`: OPEN, accurate. Listed as a marker only.
- `auralis/core/processing/parameter_generator_eq.py:84` `TODO(#6721)`: OPEN, accurate.
- `auralis-web/backend/config/middleware/security_headers.py:124` `TODO(#5484)`: OPEN, accurate.
- `auralis/io/loaders/ffmpeg_probe.py:25-33`: a prose deferral ("Bundling a pinned FFmpeg build was considered (tracked alongside SEC-M2) but deferred ... the interim mitigation until (or instead of) bundling"). It is tracked by OPEN **#6180** ("FFmpeg version floor is 4.0 (2018) and only warns; no FFmpeg is bundled"). The comment cites the audit label `SEC-M2` and not an issue number, so a marker sweep cannot see it. Fold "cite #6180 as `TODO(#6180)`" into #6180's fix. It is not re-argued here. Blame `0d2efc303f` 2026-10-22.
- `auralis-web/frontend/src/hooks/shared/useConnectionRedux.ts:19`: "ConnectionStatusIndicator, an unmounted component tracked in #5628". #5628 is OPEN (orphaned components), and `ConnectionStatusIndicator` is still not mounted by any non-test file. This is an accurate reference.

#### Checked clean
- `markers, genuine (src)` = 3 and `markers, genuine (tests/)` = 0. CLAUDE.md principle 5's figures (3 in shipped code, 0 in tests, each citing an OPEN issue) hold exactly, with no Dim 1 mismatch.
- A wider sweep of `desktop/`, `scripts/`, `.github/`, `vendor/auralis-dsp` (all files) and the root `*.py` / `*.toml` files finds no `TODO`/`FIXME`/`HACK`/`XXX` markers beyond those three.
- There are no `FIXME`, `HACK` or bare `XXX` markers in any shipped source tree.
- No marker is older than 6 months. The oldest is 79 days (`TODO(#5484)`).
- No marker cites a CLOSED issue.
- No `TODO: implement` stubs exist in `auralis-web/backend/routers/` or `auralis/player/`.
- No `HACK`/`XXX` exists near DSP math in `auralis/dsp/` or `auralis/core/`, so nothing needs routing to `/audit-engine`.
- Prose deferrals (10 lines, non-test): all read, none is an untracked deferral.
- A wider prose sweep over `auralis`, `auralis-web/backend`, `auralis-web/frontend/src`, `vendor/auralis-dsp/src` and `tests` for "tracked in/by/separately", "follow-up", "until #N", "once #N lands", "future fix", "deferred", "interim", "stopgap" and similar phrases found about 96 lines with issue numbers. 81 cite closed issues, and almost all of those are provenance ("fixed in #N", "until #N fixed it", "#4861 follow-up", "#4250 follow-up"). Only the two items in TD1-01 and TD1-02 describe a deferral that is already done. `tests/auralis/library/test_escape_like_consistency_5406.py:7` ("future LIKE-escaping fix ... deferred follow-up") is itself the resolved follow-up, and `tests/backend/test_playlist_integration.py:33` ("once #5171 landed") is provenance.
- `tests/` prose deferrals citing closed issues: none outstanding other than TD1-02.

### Dimension 2: Dead Code & Unused Surface

#### Skipped (existing issues)
- `CachePlaybackMixin.update_position` (`auralis-web/backend/cache/playback_mixin.py:94`) has no production caller (only tests), which is why `StreamlinedCacheWorker` never has `current_track_id`: Existing #5959 (open).
- `SimilarityGraphRepository.add_edges` is test-only: Existing #5922 (open).
- Orphaned component files (`LibrarySearchControls`, `LibraryHeader`, `LibraryEmptyState`, `SearchBar`, `navigation/SearchBar*`, `SearchInputAdornments`, `library/Search/*`, `useSearchLogic`, `ConnectionStatusIndicator`, `ConnectionDetailsPanel`, `ProcessingToast`, `ProcessingStatsChips`, `TrackCardInfo`, `TrackCardOverlay`, `useTrackCardState`, `AlbumGridContent`, `InfiniteScrollTrigger`): Existing #5628 (open). Sub-dependencies the reachability walk found that #5628 does not list: `hooks/shared/useAPIHealthPoll.ts`, `hooks/shared/useAutoHide.ts`, `components/library/Styles/SearchStyles.styles.ts`, `components/navigation/SearchBar.styles.ts` (reachable only from those orphans). Note the working tree currently has uncommitted edits to `library/SearchBar.tsx` and `SearchStyles.styles.ts`, so #5628 may be in progress in another terminal.
- `selectFormattedRemainingTime` and two other queue selectors with no production consumer: Existing #6419 (open).
- `isCacheHealthShape` with no production caller: Existing #6454 (open).
- Orphaned `tools/alembic.ini` and `MANIFEST.in`: Existing #6352 (open).
- Unused `concurrently` / `shell-quote` in root `package.json`: Existing #6351 (open).
- Dead realtime-chain state `compression_ratio` / `performance_mode`: Existing #6381 (open).

#### Checked clean
- `ruff check --select F401,F811,F841` on `auralis auralis-web/backend`: 0 findings (gate holds). `--select F821`: 0.
- `ruff --ignore-noqa --select F401`: only 4 hits, all deliberate (`auralis/__init__.py:15` version, `rust_fingerprint.py:130` availability probe, `utils/logging.py:252` = TD2-12). Every `# noqa: F401` block in `routers/{settings,system,fingerprint_queue,artists,library,processing_api}.py`, `dsp/utils/stereo.py:31` and `core/config/unified_config.py:30` is body-used, so there is no re-export left for tests (the comments are cosmetic only; `processing_api.ProcessingSettings` is a documented deliberate re-export used by `routers/files.py:88`). #6684's cleanup held.
- `# type: ignore` (51, baseline 51): `mypy` with `warn_unused_ignores = true` (set in `pyproject.toml`) reports zero unused ignores; all carry error codes.
- `@ts-expect-error` is checked by `tsc` itself; `type-check` is a CI gate, so a stale one cannot exist on a green build (not re-run here).
- Python dead-name scan: no module-level function or class in `auralis/` with zero non-test references beyond TD2-01/02/03/04/05 and decorator-registered handlers (FastAPI exception handlers, Pydantic validators, SQLAlchemy `event.listens_for`, Starlette `dispatch`, watchdog `on_*`). vulture `unused variable` hits on `BROADCAST`, `PING`, `PAUSE`, `HEARTBEAT` etc. are wire-vocabulary enum members, not dead.
- Documented keeps verified as still documented: `executors.get_*_executor` (#5206), `scanner.scan_folder` (#4973), `gapless_prebuffer.has/get_prebuffered_track`, `PlaybackController.is_paused`, `queue_navigation.snapshot_index`, `integration_reporting.get_playback_info` (#6611, each docstring says "no production caller"), `RecordingTypeDetector` / `SimpleMasteringPipeline` (offline scripts, kept on purpose per CLAUDE.md), `FingerprintCatalog` (used by `scripts/fingerprint.py`), `reference_profile.profile_audio` / `near_identity_violations` (used by `scripts/reference_bench.py`), `UnsupportedAudioContainer.error_string` (overrides `LibsndfileError`).
- Rust `vendor/auralis-dsp/src`: `cargo check --offline` emits no warnings; `allow(dead_code)` = 0; `lib.rs` has no re-export block; every `pub fn` has a production caller except the two in TD2-08.
- Frontend: reachability walk from `src/index.tsx` leaves only the #5628 orphans and their sub-dependencies; no dead hook or component outside them (the exported-but-unused names are types or file-internal helpers, cosmetic). `frontend/dist` and `test-results*` are untracked build output, not counted.
- Frontend unused exports with runtime meaning that a test or one other module uses (`transformArtist` is called by `transformArtists`, `similarityCache.clearSimilarityCache`, `config/api.wsBaseFromApiBase`, `isApiError`, `transformPlayerState`): over-exported, not dead, not reported.
- Backend barrels `schemas/__init__.py`, `config/middleware/__init__.py`, `config/startup/__init__.py`: names are body-used or test-imported on purpose (#6614 rule: a test importer counts).

### Dimension 3: Logic Duplication

#### Findings

#### Skipped (existing issues)

- #6403 (OPEN): the 22 redundant `except Exception: session.rollback(); raise` handlers in `auralis/library/repositories/` and the per-item `session.expunge(...)` loops beside `_first_detached` / `_all_detached`. This is the previous TD3-09 and the loop half of TD3-10. I re-counted: 23 hand-rolled rollback handlers and 35 `session.expunge(` calls remain. Not re-argued. (The nested-Track eager-load half of TD3-10 was fixed by #6623, `3ab116828`, and held.)
- #6393 (OPEN): duplicated header-duration probes in the fingerprint loaders. TD3-02 is a different pair (the two ffprobe JSON parsers).

#### Checked clean

- **TD3-01 / #6596 (smooth curve)**: held. One `smooth_unit` plus corpus constants in `core/utils/smooth_curves.py:21-46`; no inline `0.5 + 0.5 * tanh(...)` remains. Remaining `tanh` sites are signed saturators.
- **TD3-02 / #6597 (peak/RMS/crest)**: held. `level_stats()` / `crest_db()` in `dsp/utils/conversion.py`; only `dsp/basic.py:20` computes `sqrt(mean(x**2))`; the sibling sweep #6712 is closed. No inline `20 * np.log10` in `auralis/core/` mastering paths except `compression_expansion.py:226` (a soft-knee expression, not a level conversion) and `harmonic_exciter.py:56`.
- **#6617 (FFT-EQ)**: `auralis/dsp/eq/` has one implementation (`filters.py`); `parallel_eq_processor/` is gone.
- **#6618 (mode tails)**: all three modes call `finish_mode_output` (`mode_dispatch.py:67,81`, `hybrid_stage_dispatch.py:165`); the sample-count guard exists once at `hybrid_stage_dispatch.py:142`.
- **#6619 (stages)**: `presence_enhancement` and `mid_warmth` call `deficit_bandpass_boost`; every stage returns `audio.copy()` / `no_op()` on bypass; `safety_limiter.py:36` copies. Stage copy/sample-count parity: no divergent copy found, so no HIGH.
- **#6620 (three safety limiters)**: closed as intentional (different gate unit, threshold and return contract); the copy-on-bypass contract is pinned by `tests/auralis/core/test_bypass_copy_contract_5107.py`. Not re-reported.
- **#6621 (to_mono)**: no inline `np.mean(..., axis=...)` downmix remains; `dsp/utils/audio_info.py::to_mono` is the only one.
- **#6622 (Rust)**: no duplicated helper names across `vendor/auralis-dsp/src/*.rs` except the two `estimate_tempo` functions, which are different algorithms by design (`fingerprint_compute.rs:264` spectral-flux autocorrelation for the `tempo_bpm` dimension; `rhythm.rs:314` librosa-parity tempogram for beat tracking). Merging them would change stored fingerprints, so not proposed.
- **#6624 (router deps)**: `RepositoryFactoryDeps` (`routers/repo_deps.py`) and `provide_connection_manager` / `unavailable` / `require_service` in `routers/dependencies.py` carry the plumbing; the `*_deps.py` files are 10-125 lines.
- **#6625-#6627 (streams)**: `attach_stream`, the shared permit and `run_chunk_pump` are in place (`stream_normal_chunks.py:200-210`); only trivial log-line overlaps between `stream_enhanced.py` / `stream_seek.py` remain.
- **#6628 (queue re-basing), #6629 (LRU pruner / age sweeper), #6631 (`useAppScrollElement`), #6633 (refcounted WS subscription)**: fixes present.
- **#6630 (`useAbortableResource`)**: the three detail hooks use it. `useLibraryStats` and `AddToPlaylistMenu` were deliberately left as variants (different state shapes, per the closing comment), so not re-reported.
- **#6632 (default preset)**: no bare `'adaptive'` in non-test frontend source; backend preset mirrors are the documented ones (`schemas/enhancement.py:30-38`, `proactive_buffer.py:25`, `preset_profiles.py:55`).
- **Routers**: error shaping goes through `routers/errors.py` (`NotFoundError`, `ServiceUnavailableError`, `handle_query_error`, `TRANSIENT_DB_ERRORS`); only one `status_code=404` and one `503` literal in `routers/`; no duplicate Pydantic class names across `routers/*_models.py`, `schemas/`, `websocket/outbound/`. `playlists_crud.py` vs `playlists_tracks.py` overlap is docstring text only.
- **WebSocket handlers**: `parse_play_request` / `resolve_enhancement_params` in `ws_handlers/enhancement_params.py` serve `play_enhanced`, `play_normal` and `seek`; no per-handler validation copies.
- **Backend caches / single-flight**: `fingerprint_single_flight.py` reuses `ChunkSingleFlight`; `thumbnail_sweep.py` reuses `ChunkDiskPruneMixin`; `_get_cache_key` x3 are for three different caches and derive via shared helpers.
- **Repositories**: `correlated_sum` is shared by albums and playlists; `_get_or_create` in `track_repository_lifecycle.py` serves artists and genres; no other duplicated query scaffolding beyond #6403.
- **Engine DSP (`auralis/dsp`, `auralis/core`)**: a 5-line-window clone scan found no cross-file clone other than the intentional stage skeletons. `adaptive_mode.py` vs `continuous_dsp_ops.py` same-named `_apply_*` methods differ in behaviour by design (comments cite #2897, #5561, #5701, #6717).
- **Artwork**: `auralis/services/artwork_sources/` (CLI) and `auralis-web/backend/services/artwork_providers/` (web) are documented as separate stacks and do different jobs (artist images vs release cover art); they share `auralis/utils/artwork_security.py`.
- **Frontend hooks**: the WebSocket subscribe/unsubscribe scaffolds share `createSharedSubscription` in `hooks/websocket/useWebSocketMessages.ts` (#6633); `useSupersedingAbort` and `useAbortableResource` cover the abort patterns; no new `useEffect` cleanup copies found beyond the two accepted variants.
- **Mirrored constants**: backend `RepeatMode` / `REPEAT_MODES` and `EnhancementPresetLiteral` / `VALID_PRESETS` are derived once; frontend `EnhancementPreset` / `ENHANCEMENT_PRESETS` / `isEnhancementPreset` derive correctly (the frontend repeat-mode copy is TD3-05); chunk geometry constants are mirrored with a parity guard (#6634).

### Dimension 4: Magic Numbers & Hardcoded Constants

#### Skipped (existing issues)
- TD4-13 (previous report): `limit: 50` in `CozyArtistList.tsx:63` / `CozyAlbumGrid.tsx:88`, the `250` ms search debounce at `CozyLibraryView.tsx:84`, and `PLAYLISTS_PAGE_LIMIT = 200`. All three sites are still present. Existing: #6457 (`limit: 50` pagination and timeout literals) and #6415 (the second 250 ms debounce beside `SEARCH_DEBOUNCE_MS`).
- TD4-16 (previous report): engine EQ band edges and content thresholds inline in `eq_processor.py:87-99,188-194`, `stereo.py:188-216` and `continuous_guards.py:99`. Existing: #6648 (OPEN, still present as described).
- Fingerprint air band limited to 11 kHz at the 22.05 kHz analysis rate (`FINGERPRINT_SAMPLE_RATE`). Existing: #6721.
- Similarity UI `limit=20` exceeds the default graph `k=10` (`SimilarTracksModal.tsx`, `knn_graph.py`). Existing: #5922 (OPEN).
- Closed and verified NOT regressed (the fix is in place; none is reported): #6634 (`BACKEND_STREAM_TIMING` plus the `test_frontend_stream_mirror_6634.py` parity test), #6635 (`OUTPUT_PEAK_CEILING_DB` / `LIMITER_*` in `loudness_targets.py`; the missed sibling is TD4-01), #6636, #6637 (`normal_chunk_count`), #6638 (`CHUNK_INTERVAL = CHUNK_DURATION - OVERLAP_DURATION`), #6639 (`silence_fallback`), #6640 (`PCM_FRAME_TARGET_BYTES`, `FLOAT32_BYTES`), #6641 (`fingerprint_queue_scaling` named bounds), #6642 (`_POLL_INTERVAL_S` etc.), #6643 (`config/retention.py`), #6644 (artwork limits imported once), #6645 (ports pinned by `test_backend_port_defaults_6645.py`), #6646 (`withOpacity` token derivation, `tokenDerivation.6646.test.ts`), #6647 (loudness anchors), #6649 (`CHUNK_DURATION_SEC` docstring names the difference).

#### Checked clean
- Bare `44100` / `48000` as a default or fallback in `auralis/` and `auralis-web/backend/`: none. Every remaining hit is a docstring, a `>>>` example, a comment, or the documented enum list `routers/files.py:101`. The `UserSettings.sample_rate` column default is intentionally a literal (the library layer takes no dsp import) and is pinned equal by `tests/regression/test_default_sample_rate_6636.py`. The 16 `sample_rate: int = DEFAULT_SAMPLE_RATE` helpers were not counted, per the brief.
- `or 44100` / `.get('sample_rate', 44100)`: no occurrence in code.
- Chunk geometry: no literal 15 / 10 / 5 chunk seconds, no `ceil(duration / CHUNK_*)`, and no `CHUNK_*` redefinition outside `chunk_boundaries.py` in `auralis-web/backend`. `cache/playback_mixin.py` and `chunk_metadata.py` route through `content_chunk_count`. The engine's `CHUNK_DURATION_SEC = 30` is the offline file-master loop's own constant and is documented as distinct (#6649). The frontend mirrors (`chunkIntervalSeconds` and others) are test-guarded.
- Backend timeouts, TTLs, poll intervals and queue sizes: every `sleep(`, `wait_for(timeout=`, `maxsize=`, `ttl` and `*_TIMEOUT` is a named constant or comes from `config/limits.py` / `get_int_env`. The only inline defaults are `FingerprintQueue.stop(timeout=30.0)`, `ArtworkService(timeout=10)` and `migration_lock(timeout=30.0)`. They are caller-overridable API defaults, not tunables worth a finding.
- Port 8765: the copies in `launch-auralis-web.py`, `vite.config.mts`, `config/api.ts`, `desktop/preload.js` and `desktop/url-safety.js` are pinned by tests and commented as mirrors.
- Frontend colors outside `design-system/`: no hex/rgb literals in non-test code except the documented dev-only redux-logger palette (`store/middleware/loggerMiddleware.ts`, #6234) and data-driven `hsla(${hue}, ...)` in `AlbumCharacterPane` (the hue comes from the fingerprint). The token-layer duplication (previous TD4-14) is fixed (`115, 102, 240` and `rgba(21, 29, 47` no longer appear in `tokens/`).
- Frontend timings and limits: `config/timing.ts` and `config/api.ts` own the shared values. Residue is covered by open #6457 / #6415 and a few caller-overridable hook defaults (`useAutoHide` 2000 ms, `useAPIHealthPoll` 5000 ms, `Toast` 4000 ms).
- Spec and protocol constants not flagged: PCM 16/24-bit, `FLOAT32_BYTES`, WAV header handling, `1013` / `1008` close codes, HTTP codes, `AudioSettingsPanel` sample-rate option list.
- Config homes: `UnifiedConfig.fft_size` and `internal_sample_rate` read `dsp/constants`. `env_config.get_int_env` is used for all backend env integers; its only duplicates are the engine parsers in TD4-02. No value is defined in both `limits.py` and `env_config.py`.
- Loudness targets and the final peak ceiling: all engine readers import `loudness_targets` (TD4-01 is the only miss). The `-14.5` literals in `mastering_presets.py`, `mastering_profiles_builtin.py` and the `fingerprint_unpacker.py` docstring are separate data and an example, not a shared target.
- Library engine PRAGMAs and busy timeouts: `SQLITE_BUSY_TIMEOUT_MS` and `SQLITE_CONNECT_TIMEOUT_S` are shared by all three engines (`create_engine` in `database_engine.py`, `migration_engine.py`, `fingerprint_service.py`). `pool_size=5` / `max_overflow=5` is single-sited and documented.
- Rust `vendor/auralis-dsp`: constants are named and commented (`MIN_BPM`, `FLATNESS_*`, `N_MELS`). `FLATNESS_HIGH_HZ` is clamped at 0.95 x Nyquist in code (TD4-10 notes the one wrong comment).

### Dimension 5: Stub & Placeholder Implementations

#### Skipped (existing issues)
- #5098 (OPEN): wire `eq` / `dynamics` / `level_matching` / `genre_override` into the offline pipeline. The previous TD5-01 (`ProcessingSettings` fields accepted and ignored, `job_config.py:62-103`) is now carried by this issue plus a `TODO(#5098)` marker. Not re-argued. Only the stale `#3490` log string is raised (TD5-02).
- #6721 (OPEN): `TODO(#6721)` in `auralis/core/processing/parameter_generator_eq.py:84` (`'high_shelf_gain': 0.0`, air band stops at 11 kHz). Deliberate, marker cites an open issue.
- #5484 (OPEN): `TODO(#5484)` in `auralis-web/backend/config/middleware/security_headers.py:124` (CSP). A deferral, not a stub.
- #5628 (OPEN): orphaned frontend components. `GlobalSearch.tsx` still exists with no production importer, and `SearchKeyboardHint.tsx` is gone. Not re-reported.
- #6371 (OPEN): legacy `AdaptiveMode`. Relevant to whether `target_preset_overrides` and the `AdaptiveTargetGenerator` chain are worth keeping (they feed only that path), so left to that issue.

#### Checked clean
- `NotImplementedError`, `todo!()`, `unimplemented!()` and `unreachable!()` across `auralis/`, `auralis-web/backend/`, `vendor/auralis-dsp/src` (`.py`, `.pyi`, `.rs`): 0.
- Mixin host-hook idiom: an `ast` pass over all 721 bare class-level annotations and `TYPE_CHECKING` stubs found no hook without a provider by name. A stricter pass (the hook must be defined in the MRO of every class that inherits the mixin) flagged only mixin-to-mixin chains, all resolved by the final host: `ContinuousMode` (`config`, `last_fingerprint`, `_quality_gate_call_count`), `CacheManager` (`tier1_cache`, `tier2_cache`, `current_track_id`), `ChunkedAudioProcessor` (`processor_config`, `mastering_targets`, set by tuple-unpack at `chunked_processor.py:123-130`) and `HybridProcessor` (components set by `hybrid_setup.build_hybrid_components`). No `AttributeError`-at-runtime stubs.
- AST scan of `auralis/` and `auralis-web/backend/` for `pass`-only, docstring-only, `...`-only and constant-return function bodies: 72 hits, all legitimate. 53 are `Protocol` or `@overload` bodies (`queue_protocols`, `playback_protocols`, `outbound_messages`, `cache_cleanup.ClearableChunkCache`, `reference_seeder._FingerprintRepoLike`, `level_transition.calculate_rms` as a `TYPE_CHECKING` hook). The rest are `ChunkPumpFlavour` abstract methods (both concrete flavours implement all of them; `should_stop` default `False` is overridden by `_EnhancedFlavour`), `BaseAssessor` abstracts (see TD5-04), `routers/dependencies.unavailable` (the shared null getter, #6624), and `artwork_sources/_common.redirect_request` (urllib handler returning `None` to block redirects). The multi-statement constant-return scan found nothing else.
- Comment-keyword sweep (`stub`, `placeholder`, `for now`, `not yet`, `dummy`, `fake`, `no-op`, `coming soon`) in production Python: remaining hits are the fingerprint claim-placeholder row mechanism (`PLACEHOLDER_LUFS_SENTINEL`, deliberate), tempfile or SQL-bind wording, past-tense bug notes, and `job_store: JobStore = JobStore()  # ... no-op until wired` (`processing_engine.py:70`), which is wired at startup (`config/startup/workers.py:118`).
- Request and API fields accepted but never applied: every Pydantic `*Request` / `*Settings` / `*Update` / `*Body` model field in `auralis-web/backend` has at least one non-definition reader, except the `ProcessingSettings` fields tracked by #5098. A second AST pass found no router or `ws_handlers` function with an unused parameter. `GET /api/processing/parameters` returns only measured values or an explicit `is_default: True` set (#3779).
- Routes returning hardcoded or mock data: none. The only literal-dict returns are status, message and count payloads. `config/fallback_routes.py` landing pages are intentional.
- Frontend (non-test `.ts` / `.tsx`): no "Coming soon", "TODO", "mock data" or "lorem" content wired into a shipped route; `AddToPlaylistMenu.tsx:6` mentions "Coming soon!" only in past tense. No `() => {}` passed as a real action prop. The empty arrows are internal defaults (`AudioPlaybackEngine`, `PlaybackPositionTracker` callbacks, `useAudioStreamingCore` refs) and the `usePlayerStateSync` `noopSubscribe`. `useContextMenuActions.ts:105` `onClose: () => {}` is the closed-modal state for a null artist, which is legitimate. The `console.log` hits are logging or debug facilities (`loggerMiddleware`, WS manager, worklet init), not log-only action handlers.
- Rust `vendor/auralis-dsp/src` (3,426 lines): no stub, placeholder, TODO, `#[allow(dead_code)]`, `#[allow(unused)]` or constant-returning functions.
- Prior TD5-02 (`ProcessingParameters` reporting-only fields) is fixed: `REPORTING_ONLY_FIELDS`, `generate_expansion`, `generate_limiter` and `calculate_dynamics_blend` are gone, and `/parameters` reports only fields a stage reads.

### Dimension 6: Test Hygiene

#### Census and verification of the brief's starting points

**`skipped tests (py)` = 19 (baseline regex `@pytest\.mark\.(skip|skipif|xfail)`)**. Real decorators: 17, every one `skipif`. The other 2 are string literals in `tests/regression/test_check_weak_assertions_zero_5807.py:66,68` (fixture source for the checker).

| Kind | Count | Notes |
|---|---|---|
| `@pytest.mark.skipif` decorators | 17 | all environmental: ffmpeg/ffprobe (9), POSIX/non-root (6), `setpriv`/`/proc`/win32 (2). None cite an issue; none guards a closed CRITICAL/HIGH regression behind an unconditional switch |
| `@pytest.mark.skip` unconditional | 0 | the `#4691` ratchet (`tests/backend/test_no_unaccountable_skips_4691.py`) holds; I re-grepped all of `tests/` and found none (it only scans `tests/backend`) |
| `@pytest.mark.xfail` | 0 | the two #5191 strict-xfails are gone (#6495 closed) |
| `pytestmark = ...skipif(...)` | 17 modules | ffmpeg (11), POSIX (4), `/proc` (1), vite+node (1). CI installs FFmpeg since #6709 and builds the Rust module since #6657, so these run there |
| `pytestmark = pytest.mark.local_library` | 5 modules | skipped unless `AURALIS_LOCAL_LIBRARY_TESTS=1` (`tests/conftest.py:499-516`, #6242 closed) |
| `pytest.importorskip` | 3 | all `auralis_dsp` (`test_pyo3_channel_axis_guards_4502.py:13`, `vendor/test_fingerprint_tempo_5742.py:14`, `analysis/fingerprint/test_long_input_precision_6362.py:21`); run in CI now |
| `pytest.skip(` calls | ~60 | mostly platform/permission/symlink/ffmpeg-codec guards. The ones that are not environmental are TD6-01 and TD6-05 |

Skip reasons citing an issue: only `#6242` (closed, a mechanism, not a deferral) and the `#4691` self-test. Zero skips cite a closed CRITICAL/HIGH issue.

**`skipped tests (ts)` = 0 confirmed.** The anchored grep returns 0. A wider sweep (`it|test|describe` with `.skip|.todo|.skipIf|.runIf|.fails`, `xit`, `xdescribe`) over `auralis-web/frontend/src` finds only two prose mentions: `src/tests/integration-tests-exercise-production-code.test.ts:104` (an error message) and `src/__tests__/checkTestBaselineStrictStale.test.ts:15`.

**Previous TD6-01 (MEDIUM)** is issue **#6598 (CLOSED)**, fixed by `0654fc209` (2026-11-21). `tests/regression/test_frontend_hook_patterns.py` is deleted and `pytest-baseline.json` has no entry for it. Replacement behavioural coverage is named in the commit: `useQueueFetch.fetchOnce.2373.test.tsx` and `PlaybackSessionContext.transport.test.tsx`. Verdict: resolved, no regression.

**Other 2026-11-17 TD6 items, current state (all verified fixed):** #6651 (`tests/test_fix_2166_double_windowing.py` now chunks through `apply_eq_chunked`, 216 lines, passes against the new signature), #6652/#6653/#6654 (raw-SQL allow-list, version-compat, real-DB opens), #6495 (xfails), #6655 (the `conftest.py:48` soundfile import is direct, `MUTAGEN_AVAILABLE`/`HAS_SOUNDFILE` are gone), #6656 (`test_mastering_regression.py:30` has `local_library`), #6658 (zero `except Exception` -> `pytest.skip` remain; the three `except (…)` skip sites left are narrowed to `UnicodeEncodeError`/`OSError`, `MemoryError`/`OverflowError`, `AttributeError`/`OSError`), #6659 (check-weak-tests gained a `conditional` rule), #6660 (`test_fingerprint_integration.py` has no `return True`), #6661 (`MEMORY_TEST_SUMMARY.txt`, `TEMPLATE.example.tsx` and the `jest` alias are gone).

**Gate baseline sizes and direction**
- `pytest-baseline.json`: `failures: []` (empty).
- `weak-assertions-baseline.json`: 28, down from 32 at 2026-11-17 (`2bcf42344`).
- `zero-assertions-baseline.json`: 30, flat vs 30 at `5f1406d1d`. 3 of the 30 are phantoms (TD6-04).
- `auralis-web/frontend/weak-tests-baseline.json`: `zero: 0`, `weak: 0`, `conditional: 5` (new rule from #6659, which fixed 2 of the 7 reported sites and baselined 5: `TrackRow.test.tsx` hover, `QueuePanel.test.tsx` remove, `SettingsDialog.test.tsx` close, `TrackCard.test.tsx` hover, `library-management.test.tsx` bulk remove).
- `pytest-slow-baseline.json`: 0 failures.

---

#### Skipped (existing issues)
- None of this dimension's findings match an OPEN issue. The only OPEN issue near the dimension is #6648 (engine EQ band edges), which is out of scope.
- Previous-report items TD6-01 to TD6-13: all fixed and their issues CLOSED (#6598, #6651, #6652, #6653, #6654, #6495, #6655, #6656, #6657, #6658, #6659, #6660, #6661). Only the skip-count half of #6657 regressed (TD6-07).

#### Checked clean
- Every `@pytest.mark.skip`/`skipif`/`xfail` decorator and `pytestmark` skip in `tests/`: no unconditional skip, no xfail, no skip citing a closed CRITICAL/HIGH issue; the `#4691` ratchet holds.
- Frontend skip census: 0 `it.skip`/`describe.skip`/`it.todo`/`skipIf`/`runIf`/`xit`/`xdescribe`.
- `tests/regression/test_frontend_hook_patterns.py` deletion (#6598) is real; replaced by behavioural vitest specs.
- Vacuous patch targets: every `mock.patch('...')` string target in `tests/` (590 call sites, including all 430 files touched since 2026-11-17) resolves to an existing module and defined name; the only unresolved string is a URL path (`/api/player/queue`). A second pass on `Class.method` targets found 0 missing methods.
- Frontend `vi.mock('...')` targets: 243 sites, all resolve except the deliberate fixtures in `src/tests/vi-mock-targets-exist.test.ts` and `src/__tests__/relativeImports.guard.test.ts`; a guard test for this already exists.
- Over-mocking against `src/test/setup.ts`: the only global auto-mock left is `WebSocketContext` (the EnhancementContext mock is gone); 8 specs `vi.unmock` the real module for context-level tests; no spec mocks the module it is named for (`apiRequest.test.ts` mentions the mock only in a "does NOT mock" comment).
- "Must not regress" cross-references: all 180 `tests/...` and `src/...` paths named in `.claude/commands/audit-*.md` and `_audit-*.md` exist, and every named `::symbol` exists. The only skip conditions among them are ffmpeg/POSIX/setpriv guards that run in CI. `tests/regression/test_control_flow_nesting_5839.py` exists, has its test, and is not skipped.
- Commented-out assertions: 0 `// expect(`/`// assert*(` lines in any frontend spec; 0 commented `assert` statements in `tests/` (the two grep hits are prose).
- `console.log` in specs: 0 outside spies and comments. Python tests with 5+ `print()` and at most one assert: 8, of which the 4 `tests/stress/stress_test_suite.py` methods are an uncollected manual entry point (`python_files = test_*.py`) and the three `test_phase6_*` ones are `local_library`-gated and finish through `_assert_measurements_sane`.
- Frontend weak/zero rules: `weak: 0`, `zero: 0`; the lone `expect(true).toBe(true)` in `websocketSubscribeTyping.test.ts:71` follows an `assertType<Equal<...>>()` type-level check (intentional, to satisfy the zero-assertion rule).
- Early-return-as-pass in tests (`if x: return`): 5 hits, 4 are legitimate async-callback guards; the fifth is in TD6-06.

### Dimension 7: Stale Documentation & Comments

#### Skipped (existing issues)
- Open #6721 (air band stops at 11 kHz): the "8000-20000 Hz" `air` comment in `vendor/auralis-dsp/src/frequency_analysis.rs:55` and `fingerprint_compute.rs:24` is the same ceiling; not re-argued (see TD7-03 Siblings).
- Open #6419 (three queue selectors with no consumer): overlaps the comment cleanup in TD7-07; listed there as Related only.
- Open #6391 (no handshake between the Rust engine and `FINGERPRINT_ALGORITHM_VERSION`): runtime issue, unrelated to the doc numbers in TD7-11.
- Open TODO markers #5484, #5098, #6721 match CLAUDE.md's "3" and each cites an OPEN issue.

#### Checked clean
- Path gate re-run at HEAD `1c872ceb3` (schema 35): strict 0 stale, ratchet 0 vs baseline 0; "DB schema-version references are all current".
- Version drift: `auralis/version.py` 1.5.1 = root/desktop/frontend `package.json` = `pyproject.toml`; `Cargo.toml` is the crate's own 0.1.0 (not the app version); README/docs quote only released tags (`v1.2.1-beta.1`, `v1.2.0-beta.2`), which match `git tag`.
- CLAUDE.md counts: 20 routers, 12 repositories + base + factory, 76 analysis files, "Four thread pools" all match; "~8,600 tests (1,095 files)" vs 8,723 / 1,114 is inside the gate's 10 % tolerance; "3 genuine markers" matches `git grep 'TODO(#'`.
- `backend-api.md`: "95 HTTP routes" matches `app.openapi()` (95 operations over 86 paths); every OpenAPI path appears in the router table.
- All 177 backticked `path::Symbol` references in living docs resolve to a definition; no italic "deleted" name or directory in `.claude/`, `.agents/` or `docs/` still exists.
- `.agents/` mirrors `.claude/commands` through `scripts/sync_agent_commands.sh`; the two differing files (`audit-engine.md`, `fix-issue.md`) are uncommitted edits in the working tree.
- `WEBSOCKET_API.md`: connection lifecycle, limits (`WS_MAX_CONNECTIONS` 16, 10/s, 5 pings/s, 30 s/10 s heartbeat, 30 s flow gate), error codes, `audio_stream_*` shapes, `repeat_mode_changed` / `RepeatMode` after #6483, `track_ids` rename (#6485) and the 33-member type union are consistent with code; `album_id` and `fingerprint_progress` are the exceptions (TD7-09, TD7-10).
- `CONFIG.md` (pinned by #6489), `ARCHITECTURE.md` examples (constructor signatures and accessors verified), `auralis-web/README.md`, `design-system/README.md`, `shared/ui/README.md`, `FIRST_TIME_SETUP.md` launch flags (`--dev`, `--no-browser`, `--electron`, `--port` exist in `launch-auralis-web.py`).
- `file.py:LINE` anchors in source comments: none left. Comments that cite `config/startup.py`, `config/middleware.py`, `schemas.py`, `models/core.py` are "split from" provenance notes and read correctly.
- Docs for #6486/#6487 (log hygiene), #6490 (pool 503), #6466, #6464 (`WSDeps`/`broadcast_manager`, `active_track_ids`) and #6468 (`get_wav_chunk_path`): no stale doc text found.
- Related, not Dim 7: `SetQueueRequest.track_ids` still accepts `tracks` "as a deprecated alias for one release" (`011e3d023`); Auralis has no external API consumers, so that alias is Dim 8 material. Root `package.json` `"test": "python -m pytest tests/"` runs the whole suite, which CLAUDE.md warns against; route to Dim 8/10.

### Dimension 8: Backwards-Compat Cruft & No-Variants

#### Skipped (existing issues)
- Dead `TD8-*` items from the previous report whose OPEN issue matches: none. All twelve published TD8 issues (#6680-#6691) are CLOSED and are re-evaluated above (TD8-10 and TD8-09 are the regrowth cases).
- OPEN #6350 (residual legacy `typing.Callable` / `socket.timeout` / `IOError` aliases, 15 sites): same class as this dimension's alias check. Not re-argued.
- OPEN #6371 (Legacy `AdaptiveMode` derives EQ/dynamics with hard-threshold steps), #6381 (dead state in the realtime chain), #6352 (orphaned `tools/alembic.ini` / `MANIFEST.in`), #6393 (duplicated header-duration probes and a dead parameter in the fingerprint loaders): each is closer to Dim 2 than to this dimension and is left to those.

#### Checked clean
- Variant-named modules, classes and components. Every `*Enhanced*`, `*Simple*`, `*Basic*`, `*Extended*` and `*Advanced*` name is a domain term with no coexisting base: `enhanced_audio_player.py`, `stream_enhanced*` and `EnhancedStream` (the enhanced path, not a copy of the normal path), the `useEnhanced*` hooks split from `usePlayEnhanced`, `AdvancedSettingsPanel`, `MetadataBasicFields`/`MetadataExtendedFields`, `dsp/basic.py`, and `SimpleMasteringPipeline`/`SimpleMasteringConfig` (offline CLI path, kept per #4873). `Streamlined*`, `UnifiedConfig` and `unified_loader` are skipped per Principle 3.
- Duplicate basenames. Python (`harmonic_exciter.py`, `transient_shaper.py`, `audio_validation.py`, `filters.py`, `fingerprint_queue.py`, `musicbrainz.py`, `base.py`, `errors.py`) are layered wrappers or different functions, not copies. The only same-named frontend component pair is the two `SearchBar` files (TD8-02). The CLI `ArtworkService` and the backend `ArtworkDownloader` are two live artwork stacks for different jobs (artist art versus album art); consolidation is Dim 3.
- `ruff --select ARG` over `auralis/` and `auralis-web/backend/`: 11 hits, all protocol or framework signatures: FastAPI exception handlers, `lifespan(app)`, SQLAlchemy event `connection_record`, an `lru_cache` key parameter (`seekable_probe._ffprobe_duration(signature)`), the urllib handler hooks in `artwork_sources/_common.py:45`, and `_PumpFlavour.take_lookahead(chunk_idx)`, a strategy-interface parameter. The four dead parameters from the previous TD8-05 are gone. `GenreRepository.create(**kwargs)` uses its kwargs through `setattr`.
- Frontend `_`-renamed props and params. `tsconfig` has `noUnusedParameters: true`. The remaining `_`-prefixed names are callback signature fillers (`fallback={(_error, retry) => ...}`, `onChange={(_e, v) => ...}`) and discard-rest destructuring (`fetchAbortRef: _fetchAbortRef` in `useLibraryWithStats.ts:61-63`). The previous TD8-04 sites (`isLoadingPlaylists` now rendered at `PlaylistSection.tsx:86`, `_ThemeProvider`, `SearchKeyboardHint`, `theme: _theme`) are fixed.
- `@deprecated` / `DeprecationWarning` / `warnings.warn`: zero in shipped code. The only `deprecated` mentions are the `tracks` alias (TD8-01), W3C notes (`Navigator.platform`, `clip`), the deliberately kept `ScriptProcessorNode` fallback (#4623) and a test setup mock.
- `__getattr__` shims: only `fingerprint_unpacker.py:110`, a typed accessor, not a compat shim. No `OldName = NewName` CamelCase aliases in Python (regex over `auralis/` and `auralis-web/backend`).
- Router coordinator re-exports (`routers/{library,system,settings,artists,fingerprint_queue}.py`, `# noqa: F401`): every re-exported name is also used in the module body (response models, `Depends` providers), so they are live imports. Only `processing_api.py::ProcessingSettings` is import-only, and it belongs to the `/api/processing` island (Dim 2).
- #6684 re-export set (`unified_loader`, `scan_events`, `chunk_cache_manager`, `migration_manager`, `chunk_fingerprint_registry`): all fixed. `migration_manager.__all__` is now `MigrationError`, `MigrationManager`, `check_and_migrate_database`, and its docstring points at the sibling modules.
- #6683 playback settings with no consumer: `crossfade_*`, `gapless_enabled`, `replay_gain*`, `crossfadeEnabled` and `gaplessEnabled` no longer appear anywhere in `auralis/`, `auralis-web/backend/` or `frontend/src`. Fixed.
- #6686 `auralis-web/backend/version.py`, #6688 `useStandardizedAPI.ts` and the design-system `ProgressBar` primitive (previous TD8-03): deleted. #6690 `ServiceError` now derives from `Exception`. #6685 lookahead code in `AdaptiveCompressor`: no references left. #6687 nested-fingerprint tolerance: no producer or reader of the nested layout remains.
- #6485 (`track_ids`, `processing_track_id`) and #6483 (repeat mode): no frontend fallback reads an old name. `grep` for `.processing`, `.repeat` and `?? data.<old>` finds nothing; `RepeatMode` is declared once in `types/domain.ts`, and the `tracks` alias is backend-only (TD8-01).
- DB compat for schema versions migrated past (schema 35): no production code references the dropped `queue_state`, `queue_history`, `library_stats`, `playlists.mastering_profile` or `tracks.fingerprint_*` objects. `file_mtime` NULL handling and the `default_preset`/`enhancement_intensity` guards are data-defence for hand-edited or pre-normalisation rows, not shims. Exceptions: TD8-05 and TD8-11.
- Retired-architecture surfaces: no live code accepts or emits `gentle`/`warm`/`bright`/`punchy`/`live` presets (word matches are prose or DSP adjectives), and there is no categorical branch, `LibraryManager` or `chunk_crossfade` left.
- Rust `vendor/auralis-dsp/src` and `desktop/`: no compat or legacy surface beyond the one history comment in `rhythm.rs:23` (TD8-10). `backend-env.js` deliberately pins `AURALIS_DEV_MODE` and `AURALIS_PORT`, so no old-name alias exists.
- `localStorage`: two keys only (`auralis-theme`, the recently-touched store) with no old-key migration reads.
- `python scripts/check_breadcrumbs.py` exits 0 ("Breadcrumbs: none found"). The previous TD8-01 sites (`gone (#6264)`, `retired (#4693)`, `went with #6260`, `now-deleted, #5231`) were rewritten after #6680; what is left is TD8-10.

### Dimension 9: File / Function / Module Complexity

#### Findings

#### Skipped (existing issues)
- #6413 (OPEN): `CozyLibraryView.tsx` is 335 lines, the only shipped TS/TSX file over 300 (`wc -l` 335, component body a 263-line `memo`; ceiling still 335 in `loc-ceilings.json`). Not re-argued; the proposed split (a `useLibrarySearch` hook plus a `LibraryDialogs` child) stands. It is the only entry above 300 other than `config/limits.py` (exactly 300).
- #6414 (OPEN): hooks still holding 130-210-line functions (`useEnhancedStreamStart` 220, `useSettingsDialog` 210, `useLibraryPagination` 200, `useEnhancementCommands` 173, `useAudioStreamingCore` 169, `useWebSocketConnection` 168, `PlaybackSessionProvider` 156, `useMetadataForm` 152, `usePlayerStateSync` 133, `useStreamMessageHandlers` 128). All still at or near the sizes the issue reports; none has been split yet.
- #5481 (OPEN): Python function-length census. TD9-05 is the refresh of its numbers; `ContinuousMasteringBranch.apply` and `_render_to_sink` named there are still over 150 lines.
- #6420 (OPEN, only for test fixtures): `store/__tests__/testFixtures.ts`.

#### Checked clean
- Python files over 300 LOC in `auralis/` and `auralis-web/backend/`: 0 (`find ... | awk '$1>300'` prints nothing). Previous TD9-01..09 (#6692-#6700) are closed and the files are under 300: `seekable_source.py` 112, `fingerprint_storage.py` 239, `websocket_security.py` split into `websocket/rate_limiter.py` 171 and `message_validation.py` 175, `streamlined_processor_cache.py` 223, `globals.py` 49, `executors.py` 280, `analysis/fingerprint_queue.py` 237, `wav_encoder.py` (now `core/encoding/wav_encoder.py`) 241, `mastering_presets.py` 294.
- `loc-ceilings.json` membership: all of TD9-11's closed split targets (`playback_service`, `recording_type_detector`, `similarity`, `stream_protocol`, `audio_processing_pipeline`, `artwork_downloader`, `chunk_boundaries`, `target_generator`, `artwork_service`, `stream_enhanced_chunks`, `fingerprint_queue`, `seek_command`, `job_worker`, `limits`) plus the nine TD9 files are listed, and `check_loc_ratchet.py` exits OK ("193 file(s) listed, 0 over their ceiling"). The script now also fails an unlisted shipped file over 300 (#6701), so the "missing from ratchet" failure mode is closed. Shipped files at 270-300 with no ceiling (`quality_metrics.py` 300, `queue_edit_mixin.py` 300, `track_repository_lifecycle.py` 299, `fingerprint_scheduler_repository.py` 299, `continuous_dsp_ops.py` 299, `path_security.py` 298, ...) are within the rule; the next added line trips the unlisted-file gate, so they cannot regrow silently.
- Nesting depth: `tests/regression/test_control_flow_nesting_5839.py` (`-q`, `HOME` redirected to the scratchpad): 1 passed. Frontend AST scan (if/for/while/do/try/switch, `else if` not counted as a level): 0 functions deeper than 4; three at exactly 4 (`useDropZone.ts:69`, `AudioPlaybackEngine.ts:94`, `deinterleaveToOutput.ts:19`; `apiRequest.ts:116` also at 4).
- `__init__.py` / `index.ts` re-exports: `auralis-web/backend/schemas/__init__.py` has 38 re-exports and an `__all__`, but it is the deliberate flat facade of a domain package split (#5479, documented in its docstring), single-job. `auralis-web/backend/config/startup/__init__.py` has 23 imported names, but they are the lifespan's own steps, imported so patching `config.startup.<step>` keeps working, and the docstring says so. Frontend `design-system/index.ts` has 30 export names (tokens plus primitives), single-job; `design-system/primitives/index.ts` 20; `hooks/library/index.ts` 14. None combines two jobs.
- Hook-count census (more than 6 combined `useState`/`useReducer`/`useEffect`): `useLibraryQuery` (8 state, 1 effect) is a deliberate state holder whose fetchers were already split out in #6275, and passing its 8 setters through `LibraryQueryStateView` is documented. A `useReducer` would be a style change, not a fix. `useFingerprintCoverage` (5 state, 3 effects, 164-line file) is one cohesive polled-resource hook. The other three over the line are #6414.
- Components over 300 lines: only `CozyLibraryView.tsx` (existing). Shipped TS files in the 270-300 range with no ceiling (`playlistService.ts` 280, `useSimilarTracks.ts` 279, `semanticTheme.ts` 278, `useRestAPI.ts` 277, `TrackListViewContent.tsx` 276) are under the rule.
- Not dimension-9 debt, noted for the merge: the `.claude/worktrees/adaptive-stereo-width` directory is still on disk (it contains a copy of `wav_encoder.py` and others), which the project memory says to avoid; it is outside the git-tracked tree that the ratchet scans.

### Dimension 10: Audit-Finding Rot

#### Findings

#### Skipped (existing issues)
- None. No finding matched an OPEN issue (title search over `issues.json` for the symbols, files and skills involved returned no OPEN match).

#### Checked clean
- Path-reference gate: strict 0, ratchet 0 (`validate.txt`, 3696 refs across 71 files, 669 links). Only the two backtick-less example anchors (`some_module.py::function_name`, `tests/path.py::test_name`) fail resolution, and both are documentation examples, not claims.
- `file.py::Symbol` anchors: only 10 distinct `::` anchors exist across `.claude/commands`, `.claude/agents` and `CLAUDE.md` (8 resolve; 2 are the examples above). To get beyond 30 I also checked 870 distinct backticked symbol-like tokens, and 342 `file`/`symbol` pairs written as `` `file.py` (`sym`) ``, `` `sym` in `file.py` `` or `` `file.py:sym` ``. 72 symbols had no definition; all but three are generic third-party deprecation names or documented deletions in italic. The real misses are TD10-02, TD10-03 and TD10-04. Symbols named as deleted (`ProgressNotifier`, `CacheMonitor`, `FingerprintCache`, `require_audio_player`, `apply_crossfade_between_chunks`, `calculate_target_lufs`, `sanitize_non_finite`, `FingerprintQueueManager`, `process_all_chunks_async`) really are gone.
- Pairs verified present: `discard_lease`/`release_lease` (`processor_lease.py`), `PROCESSOR_INIT_TIMEOUT` (read via `audio_stream_controller.py` in `stream_enhanced_lifecycle.py`), `_extract_bounded` (`fingerprint_worker.py`), `LENGTH_AGREEMENT_TOLERANCE_S`/`_FRACTION` (`seekable_probe.py`), `LevelManager` (via `chunk_processor_init.py`), `master_file`, `setup_connection`.
- `#NNNN` references: all 510 distinct numbers in `.claude/commands/*.md`, `.claude/agents/*.md` and `CLAUDE.md` exist in `issues.json` (500 CLOSED, 10 OPEN). Of the ~74 CLOSED hits with pending-style wording nearby, every one is provenance ("fixed in", "deleted in", "pinned by"). Every "still open" claim names an OPEN issue: #5708, #6171, #6187, #5655, #5615, #5960, #5484, #5098, #6721. No CLOSED number is described as pending, except TD10-05 (which cites the closed #6633 without naming it).
- CLAUDE.md principle 5: `TODO(#5484)` (`security_headers.py:124`), `TODO(#5098)` (`job_config.py:64`) and `TODO(#6721)` (`parameter_generator_eq.py:84`) are the three shipped markers, all OPEN, matching `markers, genuine (src): 3`. `tests/` holds 0 (matches), and #6715 and #5295 are CLOSED and cited only as provenance.
- `docs/audits/` reports older than 90 days (before 2026-09-05): 36 files, ~116 severity-tagged CRITICAL/HIGH blocks. All map to a GitHub issue by title match (20 of 21 low-confidence ones re-checked by hand: #4557, #4730, #5249, #4528, #4531, #4878, #4856, #4860, #4870, #4426, #4537, #5118, #4407, #4408, #4553, #4796, #5241, #5240, #4858 and others). The residual eight reports without a ledger (CONCURRENCY C3-1/C3-2/C1-1, INTEGRATION INT-02/03/04, SECURITY SEC-01, RECOVERY REC-01/03) were already traced to closed issues in #6705 (closed 2026-11-22), and the Recovery and Integration reports now carry a triage ledger. No untriaged CRITICAL/HIGH finding remains.
- Dimension counts: `audit-tech-debt.md` "all 10" matches its 10 `### Dimension` headings. `audit-suite.md` preset sizes (comprehensive 8, tech-debt-deep 2, streaming-deep 3, pre-release 3, post-sprint 2, security-deep 3, audio-deep 3) match their listed steps. Every `--focus`/`--flows` argument in the presets points at the right dimension (frontend 3 and 6, integration 1/3/5/8, concurrency 1/2/3, backend 2/3/10/11). `audit-integration.md` "9 flows" matches 9, `verify-dsp.md` "6 Invariants" matches 6 `INV-` headings.
- `.agents/commands/` mirror: only `audit-engine.md` (TD10-01) and `fix-issue.md` (expected, other session) are stale. The four `source-command-audit-*` wrappers pass.
- Commit hashes in the skills: 273 distinct hashes in `.claude/commands/*.md` and `.claude/agents/*.md`, all resolve with `git cat-file` (the one exception, `abc1234` in `gen-test.md`, is a placeholder example).
- Metric notes verified against `baseline.txt`: `markers genuine` 3 and `tests/` 0 match CLAUDE.md. `NotImplementedError` reads 0, as the note expects. The `sample_rate default (44.1k)` note (already fixed in 36b7586fb) reads 16, consistent. `'any' non-test` reads 0 and `py files >300 LOC` reads 0, with no stale expectation in the text. `allow(dead_code)` reads 0, matching Dim 2's check. `type: ignore (py)` reads 51, and all are real comments.
- Dim 2 re-export claim: `routers/settings.py`, `artists.py` and `library.py` still carry `noqa: F401` blocks, and `cache/manager.py`, `routers/enhancement.py` and `chunked_processor.py` no longer do (as the skill says).
- Skill file-existence claims for deleted modules written in italic: none of the italic names exists (the two matches, `factory.py` and `routers/files.py`, resolve to differently-scoped live files and the sentences are still true).
- Not flagged (per brief): `.claude/issues/<N>/ISSUE.md` state drift; the `fix-issue.md` mirror; the `sample_rate=44100` metric fixed in 36b7586fb.
- Observation, not a finding: `.claude/worktrees/adaptive-stereo-width` is a live git worktree (branch `feature/adaptive-stereo-width`, 1 commit ahead of master, 74 MB, excluded via `.git/info/exclude`). It is outside every audit script's scope (they use `ls .claude/commands` and `git ls-files`), but a bare `grep -r .claude` finds stale copies of every skill there. The memory notes say this user dislikes worktrees, so it is the user's call.

## Triage ledger (added 2026-12-05)

| Finding | Severity | Resolved by |
|---|---|---|
| TD3-01 | MEDIUM | #6729 (new) |
| TD2-01 | LOW | #6730 (new) |
| TD2-02 | LOW | #6731 (new) |
| TD2-03 | LOW | #6732 (new) |
| TD2-04 | LOW | DUPLICATE of #3481 |
| TD2-05 | LOW | #6733 (new) |
| TD2-06 | LOW | #6734 (new) |
| TD2-07 | LOW | #6735 (new) |
| TD2-08 | LOW | #6736 (new) |
| TD2-09 | LOW | #6737 (new) |
| TD2-10 | LOW | #6738 (new) |
| TD2-11 | LOW | #6739 (new) |
| TD2-12 | LOW | #6740 (new) |
| TD2-13 | LOW | #6741 (new) |
| TD2-14 | LOW | #6742 (new) |
| TD3-02 | LOW | #6743 (new) |
| TD3-03 | LOW | #6744 (new) |
| TD3-04 | LOW | #6745 (new) |
| TD3-05 | LOW | #6746 (new) |
| TD3-06 | LOW | #6747 (new) |
| TD3-07 | LOW | #6748 (new) |
| TD3-08 | LOW | #6749 (new) |
| TD3-09 | LOW | #6750 (new) |
| TD3-10 | LOW | #6751 (new) |
| TD3-11 | LOW | #6752 (new) |
| TD3-12 | LOW | #6753 (new) |
| TD3-13 | LOW | #6754 (new) |
| TD4-01 | LOW | #6755 (new) |
| TD4-02 | LOW | #6756 (new) |
| TD4-03 | LOW | #6757 (new) |
| TD4-04 | LOW | #6758 (new) |
| TD4-05 | LOW | #6759 (new) |
| TD4-07 | LOW | #6760 (new) |
| TD4-08 | LOW | #6761 (new) |
| TD4-11 | LOW | #6762 (new) |
| TD5-01 | LOW | #6763 (new) |
| TD5-02 | LOW | #6764 (new) |
| TD5-04 | LOW | #6765 (new) |
| TD5-05 | LOW | #6766 (new) |
| TD6-03 | LOW | #6767 (new) |
| TD6-04 | LOW | #6768 (new) |
| TD6-05 | LOW | #6769 (new) |
| TD6-06 | LOW | #6770 (new) |
| TD6-07 | LOW | #6771 (new) |
| TD6-08 | LOW | #6772 (new) |
| TD6-09 | LOW | #6773 (new) |
| TD7-01 | LOW | #6774 (new) |
| TD7-02 | LOW | #6775 (new) |
| TD7-03 | LOW | #6776 (new) |
| TD7-05 | LOW | #6777 (new) |
| TD7-06 | LOW | #6778 (new) |
| TD7-07 | LOW | #6779 (new) |
| TD7-08 | LOW | #6780 (new) |
| TD7-09 | LOW | #6781 (new) |
| TD7-10 | LOW | #6782 (new) |
| TD7-11 | LOW | #6783 (new) |
| TD7-12 | LOW | #6784 (new) |
| TD7-13 | LOW | #6785 (new) |
| TD7-14 | LOW | #6786 (new) |
| TD7-15 | LOW | #6787 (new) |
| TD7-16 | LOW | #6788 (new) |
| TD7-17 | LOW | #6789 (new) |
| TD7-18 | LOW | #6790 (new) |
| TD7-20 | LOW | #6791 (new) |
| TD8-01 | LOW | #6792 (new) |
| TD8-02 | LOW | DUPLICATE of #5628 |
| TD8-03 | LOW | #6793 (new) |
| TD8-04 | LOW | #6794 (new) |
| TD8-05 | LOW | #6795 (new) |
| TD8-06 | LOW | #6796 (new) |
| TD8-07 | LOW | #6797 (new) |
| TD8-08 | LOW | #6798 (new) |
| TD8-09 | LOW | #6799 (new) |
| TD8-10 | LOW | #6800 (new) |
| TD8-11 | LOW | #6801 (new) |
| TD9-01 | LOW | #6802 (new) |
| TD9-02 | LOW | DUPLICATE of #5481 |
| TD9-03 | LOW | DUPLICATE of #5481 |
| TD9-04 | LOW | DUPLICATE of #5481 |
| TD9-05 | LOW | DUPLICATE of #5481 |
| TD9-06 | LOW | #6803 (new) |
| TD9-07 | LOW | DUPLICATE of #6417 |
| TD9-08 | LOW | DUPLICATE of #5628 |
| TD9-09 | LOW | #6804 (new) |
| TD9-10 | LOW | #6805 (new) |
| TD10-01 | LOW | STALE: fixed by c21f66111 before publishing |
| TD10-02 | LOW | STALE: fixed by c21f66111 before publishing |
| TD10-03 | LOW | #6806 (new) |
| TD10-04 | LOW | STALE: fixed by c21f66111 before publishing |
| TD10-05 | LOW | STALE: fixed by c21f66111 before publishing |
| TD10-06 | LOW | STALE: fixed by c21f66111 before publishing |
| TD10-07 | LOW | STALE: fixed by c21f66111 before publishing |
| TD10-08 | LOW | STALE: fixed by c21f66111 before publishing |
| TD10-09 | LOW | #6807 (new) |
| TD10-10 | LOW | #6808 (new) |
| TD10-11 | LOW | #6809 (new) |
| TD10-12 | LOW | STALE: fixed by c21f66111 before publishing |
