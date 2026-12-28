# Deprecation Audit — 2026-12-05

**Scope**: Python stdlib and language, NumPy/SciPy/audio libraries, FastAPI/Pydantic/SQLAlchemy, React/Redux/MUI, Node/npm/Electron, Rust/PyO3/Cargo, internal deprecations, config/CI.

**Tree audited**: `1f68b9b52`. Another session had uncommitted edits during the run (fingerprint single-flight work); the findings below were checked against committed code.

**Previous audit**: `docs/audits/AUDIT_DEPRECATION_2026-11-17.md`, 395 commits earlier. The issue dump used for dedup reached the highest issue number at the time (#6809).

## 1. Executive Summary

| Severity | Count |
|----------|-------|
| CRITICAL | 0 |
| HIGH | 0 |
| MEDIUM | 0 |
| LOW | 4 |
| **Total new or regressed** | **4** (2 new, 2 regressions) |

No deprecated API is in use that blocks an upgrade or is due to be removed under the pinned versions. The one deprecation warning seen at run time is already tracked (#6349).

- **DEP-1**: the Electron 43 to 45 upgrade raised the minimum macOS to 13, and no user-facing document says so.
- **DEP-2** and **DEP-3**: two earlier cleanups have regressed (#5411, #5416).
- **DEP-4**: the pinned ruff predates stable Python 3.14 support.

**Upgrade blockers**: none found. **Suggested order**: DEP-1 before the 1.5.1 binaries ship, then DEP-4, DEP-2, DEP-3.

### Still open from earlier audits (re-verified, not re-reported)

| Issue | State on this tree |
|---|---|
| #6347 `numpy<2.5` ceiling | Unchanged: the cap and its "revisit" note are still in `pyproject.toml`; `requirements.txt` pins 2.4.6 |
| #6348 unpinned pytest plugins in CI | Unchanged in `backend-tests.yml` and `slow-tests.yml` |
| #6349 anyio `PytestRemovedIn10Warning` | Still emitted; the only warning from 347 tests |
| #6350 legacy `typing.Callable` and exception aliases | 14 sites flagged by ruff UP024/UP035/UP041; all are in the files the issue names |
| #6351 unused root `concurrently` / `shell-quote` | Both still declared in `package.json` |
| #6352 orphaned `tools/alembic.ini`, `MANIFEST.in` | Both still present |

## 2. Findings

### DEP-1: Electron 45 requires macOS 13 or later, and nothing user-facing says so
- **Severity**: LOW
- **Dimension**: Node/npm/Build
- **Location**: `desktop/package.json` (`electron: ^45.4.1`); missing from `README.md`, `docs/getting-started/USER_GUIDE.md` and `docs/releases/RELEASE_NOTES_1_5_1.md`
- **Status**: NEW
- **Deprecated API**: macOS 12 support, removed in Electron 44.0 ("Breaking API Changes" in Electron's `breaking-changes.md`)
- **Deprecated Since**: Electron 44.0.0
- **Removal Version**: Electron 44.0.0; the app moved from 43.8.12 straight to 45.4.1 (`96445f9d9`)
- **Replacement**: State the platform floor where users choose a download.
- **Affected Files**: 3 documents
- **Evidence**: A search of the tracked Markdown outside `docs/archive/` and `docs/audits/` for a macOS version number finds only a test record in `docs/releases/RELEASE_CHECKLIST_1_5_1.md` (macOS 15.8.2). The README download table lists "macOS" with no version. `build.mac` in `desktop/package.json` builds arm64 only and sets no `minimumSystemVersion` of its own.
- **Migration Path**: Add "macOS 13 (Ventura) or later, Apple Silicon" to the 1.5.1 release notes, the README download section and the user guide. The README table currently describes the older v1.2.0-beta.2 binaries, so label the floor as applying to 1.5.1.
- **Risk**: An Apple Silicon user on macOS 12 downloads a build that cannot start, with no prior notice.

### DEP-2: `from __future__ import annotations` is back in two production modules
- **Severity**: LOW
- **Dimension**: Python Stdlib
- **Location**: `auralis/analysis/ml/feature_extractor_mfcc.py:12`; `auralis-web/backend/core/fingerprint_single_flight.py:19`
- **Status**: Regression of #5411 (closed 2026-10-20)
- **Deprecated API**: PEP 563 stringified annotations
- **Deprecated Since**: PEP 749 says the future import will be deprecated and later removed; Python 3.14 emits no warning
- **Removal Version**: Not scheduled; no earlier than Python 3.13 end of life
- **Replacement**: Delete the import. Python 3.14 already defers annotation evaluation (PEP 649).
- **Affected Files**: 2 of 679 production modules
- **Evidence**: Added by `8b3f82fe0` (2026-10-24) and `299431854` (2026-11-23), both after the sweep closed. Neither module reads `__annotations__` or calls `get_type_hints`.
- **Migration Path**: Delete both lines. Consider a ruff or script check so it cannot return. `fingerprint_single_flight.py` had uncommitted edits from another session during this audit, so coordinate with that work.
- **Risk**: Nothing breaks today. It mixes two annotation models again.
- **Note**: Test, script and root files (106) also carry the import. They are left out, as in the 2026-11-17 audit.

### DEP-3: `np.hanning` is back at three production sites
- **Severity**: LOW
- **Dimension**: NumPy/SciPy
- **Location**: `auralis/analysis/quality_assessors/utilities/estimation_ops.py:76,175`; `auralis/core/processing/stage_snapshot.py:76`
- **Status**: Regression of #5416 (closed 2026-10-20), itself a regression of #3482
- **Deprecated API**: None. NumPy 2.4.6 does not deprecate `np.hanning`, as #5416 recorded. This is drift from the project's window convention.
- **Deprecated Since**: n/a
- **Removal Version**: n/a
- **Replacement**: `scipy.signal.windows.hann(n)`, which is symmetric by default and returns the same coefficients
- **Affected Files**: 2
- **Evidence**: `magnitude = np.abs(np.fft.rfft(audio_segment * np.hanning(len(audio_segment))))`. Both lines in `estimation_ops.py` come from `2bcf42344` and the one in `stage_snapshot.py` from `273955323`, all 2026-10-26.
- **Migration Path**: Replace the three calls and compare outputs. This is the third time the pattern has returned, so either add a check that rejects `np.hanning`, `np.hamming` and `np.blackman` in production code, or drop the convention and close the class.
- **Risk**: None at run time.

### DEP-4: The pinned ruff 0.12.12 treats Python 3.14 as preview
- **Severity**: LOW
- **Dimension**: Config/CI
- **Location**: `.github/workflows/backend-tests.yml:267`; `.pre-commit-config.yaml` (`rev: v0.12.12`)
- **Status**: NEW
- **Deprecated API**: A stale tool pin
- **Deprecated Since**: n/a
- **Removal Version**: n/a
- **Replacement**: Ruff 0.14.0 or later
- **Affected Files**: 2
- **Evidence**: `uvx ruff@0.12.12 check --select F401,F811,F841 auralis auralis-web/backend scripts tools` prints `warning: Support for Python 3.14 is in preview and may undergo breaking changes.` With 0.14.0 and 0.17.6 the same command passes with no warning.
- **Migration Path**: Move both pins together. The same three rules pass on 0.14.0 and 0.17.6, so no code change is needed.
- **Risk**: The CI lint gate parses 3.14 syntax with preview-grade support.

## 3. Dependency Upgrade Roadmap

| Order | Item | Breaks anything? |
|---|---|---|
| 1 | ruff 0.12.12 to a current release (DEP-4) | No; the gated rules already pass |
| 2 | numpy 2.5 with a newer numba (#6347) | Needs a scratch-environment run of the DSP, analysis and fingerprint tests |
| 3 | pytest 10, once released | anyio must stop importing `CallSpec2` first (#6349) |
| Later | Electron 46 | Removes sync `safeStorage` and, for web pages, `unload` handlers; the app uses neither |
| Later | React 19 | Not assessed here |

## 4. Migration Effort Estimate

| Finding | Size | Call sites |
|---|---|---|
| DEP-1 | Small | 3 documents |
| DEP-2 | Small | 2 |
| DEP-3 | Small | 3 |
| DEP-4 | Small | 2 pins |

## 5. Dimension Coverage Notes

What was run, so the clean results can be judged.

| Dimension | Checks | Result |
|---|---|---|
| 1. Python | ruff 0.12.12 deprecation rules (UP, DTZ, NPY); targeted greps; compile of 1,862 files with warnings recorded; import of 664 modules under `-X dev` | No compile or import warnings. UP017 (`datetime.UTC`) hits are style: `timezone.utc` is not deprecated |
| 2. NumPy/SciPy/audio | Removed-alias greps; every `librosa.load` call traced to its format gate | Clean apart from DEP-3 |
| 3. FastAPI/Pydantic/SQLAlchemy | V1 idioms, `on_event`, `Query`, deprecated parameter and status names | Clean |
| 4. React/Redux/MUI | TypeScript language service listing every use of an `@deprecated` symbol across 930 files; greps for legacy React and MUI patterns | 10 uses, all in the deliberately kept `ScriptProcessorNode` fallback (#4623) and `navigator.platform` fallback (#4556) |
| 5. Node/Electron | Compiler deprecation check over 21 JS files with Node types, and over the Electron sources with Electron 45.4.1 types; Electron 44-46 breaking-change list against the code; desktop tests with `--pending-deprecation` (60 pass); lockfile `deprecated:` entries | No deprecated use. The 5 deprecated transitive packages in the desktop lockfile are the upstream-blocked set from #5429 |
| 6. Rust/PyO3 | `cargo check --all-targets`; removed PyO3 names; pins; tracked `Cargo.lock` | No warnings |
| 7. Internal | Deprecation and compatibility markers in tracked sources; `mypy --enable-error-code deprecated` over 679 files | No deprecated-API use. The `tracks` alias on `SetQueueRequest` is tracked by the tech-debt issues filed 2026-12-05. mypy's 9 other errors are type errors, outside this audit |
| 8. Config/CI | Node runtime of each pinned GitHub Action; version agreement; Python versions in workflows; pnpm setup inputs | All JavaScript actions run on node24; versions agree at 1.5.1 |
| Registry state | 106 locked PyPI releases and 34 locked crates checked for yanks | None yanked |
| Run-time warnings | 13 test files across DSP, analysis, I/O, Rust binding, API and migrations (347 passed) | Only #6349. This is a sample, not the whole suite |

### Regression checks on earlier fixes

Still fixed: #5407, #5408, #5410, #5415, #5430, #5431 (vitest family aligned), #5433, #5435, #5440, #5689, #4946, #4954, #4955. Regressed: #5411 (DEP-2), #5416 (DEP-3).

### Not findings

- One `mimetypes.guess_type(filename)` call in `tests/security/test_api_security.py` predates #5412, which covered production only.
- The local `desktop/node_modules` still holds Electron 43.8.12 while the lockfile resolves 45.4.1. That is this machine's install, not the repository; `pnpm --dir desktop install --frozen-lockfile` refreshes it. The desktop tests above ran under plain Node, so this audit did not launch the app on Electron 45.

## Triage ledger (added 2026-12-06)

| Finding | Severity | Resolved by |
|---|---|---|
| DEP-1 | LOW | #6813 (new) |
| DEP-2 | LOW | #6814 (new). At publish time four modules carried the import, not two: `analysis_flight.py` and `single_flight.py` arrived in `1cb5718b5` |
| DEP-3 | LOW | #6815 (new) |
| DEP-4 | LOW | #6816 (new) |

Cross-reference comments were added on #5411, #5416 and #3482.
