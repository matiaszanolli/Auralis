# Deprecation Audit — 2026-12-29

**Scope**: Python stdlib and language, NumPy/SciPy/audio libraries, FastAPI/Pydantic/SQLAlchemy, React/Redux/MUI, Node/npm/Electron/Vite, Rust/PyO3/Cargo, internal deprecations, config/CI.

**Tree audited**: `8f23db2f1`. Code changes since the previous audit are in `1f68b9b52..c7412b5ee`; `8f23db2f1` only migrates Claude command wrappers to `.agents/skills`.

**Previous audit**: `docs/audits/AUDIT_DEPRECATION_2026-12-05.md`, 65 commits earlier. The issue dump used for dedup reached #6856 (6588 issues; the highest-number probe matched #6856).

## 1. Executive Summary

| Severity | Count |
|----------|-------|
| CRITICAL | 0 |
| HIGH | 0 |
| MEDIUM | 0 |
| LOW | 2 |
| **Total new** | **2** |

No deprecated API blocks an upgrade under the current pin set. Two LOW findings surfaced from the dependency range that moved since 2026-12-05:

- **DEP-1**: one test calls `QueryClient.fetchQuery()`, now marked `@deprecated` in `@tanstack/query-core` 5.109.0; replacement is `QueryClient.query()`.
- **DEP-2**: Vite 8.4.6 warns that both Vite/Vitest configs use patterns unsupported by the future-default `configLoader: 'native'`: `__dirname`, extensionless imports, and ESM `.ts` files loaded as CommonJS.

The four 2026-12-05 findings (#6813–#6816) are fixed and remain fixed. Six earlier deprecation items (#6347–#6352) remain open and are re-verified below without re-reporting them.

**Upgrade blockers**: none on the current pins. **Suggested order**: DEP-1 (one-line test fix), then DEP-2 (config-only cleanup before the next Vite major).

### Still open from earlier audits (re-verified, not re-reported)

| Issue | State on this tree |
|---|---|
| #6347 `numpy<2.5` ceiling | Unchanged: `pyproject.toml` still pins `numpy>=2.4,<2.5`; `requirements.txt` pins `numpy==2.4.6`; `uv.lock` still resolves `numba` 0.66.0 |
| #6348 unpinned pytest plugins in CI | Unchanged: `.github/workflows/backend-tests.yml:154` and `.github/workflows/slow-tests.yml:47` still install `'pytest==9.0.1' pytest-asyncio pytest-timeout httpx2` unpinned |
| #6349 anyio `PytestRemovedIn10Warning` | Unchanged: `uv.lock` and `requirements-lock.txt` hold anyio 4.14.2; a 28-test local sample still emits only this warning |
| #6350 legacy `typing.Callable` and exception aliases | Still present in the files the issue names (`auralis/player/audio_file_manager.py`, `scripts/analyze_feedback.py`, `scripts/update_profile.py`, and the test files); no new sites |
| #6351 unused root `concurrently` / `shell-quote` | Both still declared in `package.json`; `shell-quote` is now pinned at 1.12.1 and remains unused |
| #6352 orphaned `tools/alembic.ini`, `MANIFEST.in` | Both still present and unreferenced |

## 2. Findings

### DEP-1: `QueryClient.fetchQuery()` is deprecated in the installed TanStack Query 5.109.0

- **Severity**: LOW
- **Dimension**: React/Redux/MUI (TanStack Query)
- **Location**: `auralis-web/frontend/src/utils/__tests__/errorHandling.shouldRetryQuery.test.ts:26`
- **Status**: NEW
- **Deprecated API**: `QueryClient.fetchQuery(options)`
- **Deprecated Since**: Present in the installed `@tanstack/query-core` 5.109.0; the project moved its `@tanstack/react-query` range from `^5.90.12` to `^5.109.0` since the last audit
- **Removal Version**: Next major version of TanStack Query (`This method will be removed in the next major version.`)
- **Replacement**: `QueryClient.query(options)` — the same call shape, with `queryKey` and `queryFn`
- **Affected Files**: 1 (test-only); no production call site uses `fetchQuery`
- **Evidence**:
  - `auralis-web/frontend/src/utils/__tests__/errorHandling.shouldRetryQuery.test.ts:26`:
    ```ts
    await client.fetchQuery({ queryKey: ['probe'], queryFn }).catch(() => undefined);
    ```
  - The installed `@tanstack/query-core` 5.109.0 `QueryClient` declaration marks the method:
    `@deprecated Use queryClient.query(options) instead. This method will be removed in the next major version.`
  - TypeScript's language service reports this call as suggestion diagnostic 6387 (`fetchQuery` overload is deprecated) across the 928-file source tree; it is the only deprecated TanStack call in the tree.
  - The file currently passes: `vitest run src/utils/__tests__/errorHandling.shouldRetryQuery.test.ts` → 4/4 passed.
- **Migration Path**: Change the one call to `client.query({ queryKey: ['probe'], queryFn })`, then rerun the four tests. No production behavior changes.
- **Risk**: No runtime risk today. When the next TanStack Query major removes `fetchQuery`, the test fails to type-check/run; the rest of the frontend is unaffected.

### DEP-2: Vite/Vitest configs use patterns unsupported by the future-default native config loader

- **Severity**: LOW
- **Dimension**: Node/npm/Build
- **Location**: `auralis-web/frontend/vite.config.mts:5-6,98`; `auralis-web/frontend/vitest.config.ts:1`; `auralis-web/frontend/vite.manualChunks.ts:42`; `auralis-web/frontend/vite.appVersion.ts:1`
- **Status**: NEW
- **Deprecated API**: The legacy bundled config-loading path (`configLoader: 'bundle'`, currently the default) and config patterns Vite's `configLoader: 'native'` rejects: `__dirname`, extensionless imports, and ESM syntax in `.ts` files treated as CommonJS
- **Deprecated Since**: Vite 8.4.6 emits this warning; `configLoader: 'native'` is planned to become the default in a future major version
- **Removal Version**: Future Vite major that makes native config loading the default
- **Replacement**: Make the configs natively loadable — set `"type": "module"` in `auralis-web/frontend/package.json` (or rename the `.ts` config/helper files to `.mts`/`.mjs`), replace `__dirname` with `import.meta.dirname`, and give `./vite.manualChunks` / `./vite.appVersion` explicit file extensions
- **Affected Files**: 4 config/helper files (plus `package.json` if using `"type": "module"`, and `tsconfig.node.json` if renaming files)
- **Evidence**:
  - Running `pnpm exec vitest run src/utils/__tests__/errorHandling.shouldRetryQuery.test.ts` prints:
    ```
    (!) Your Vite config uses features that are unsupported by `configLoader: 'native'`, which is planned to become the default in a future major version of Vite:
      - ESM syntax in a file loaded as CommonJS (vitest.config.ts:1:1). Use a `.mjs` extension or set `"type": "module"` in the closest package.json
    Set `VITE_CONFIG_NATIVE_IGNORE_WARNING=true` to suppress this warning.
    ```
  - Loading `vite.config.mts` directly through Vite's `loadConfigFromFile()` reports the same warning for five more items:
    ```
    - `__dirname` (vite.config.mts:98:27). Use `import.meta.dirname` instead
    - import "./vite.manualChunks" without a file extension (vite.config.mts:5:29). Add the file extension
    - import "./vite.appVersion" without a file extension (vite.config.mts:6:39). Add the file extension
    - ESM syntax in a file loaded as CommonJS (vite.manualChunks.ts:42:1). Use a `.mjs` extension or set `"type": "module"` in the closest package.json
    - ESM syntax in a file loaded as CommonJS (vite.appVersion.ts:1:1). Use a `.mjs` extension or set `"type": "module"` in the closest package.json
    ```
  - `auralis-web/frontend/package.json` has no `"type"` field, so Vite treats `.ts` config/helper files as CommonJS even though they use `import`/`export`; `vite.config.mts` already uses `.mts`, while `vitest.config.ts` and the two helper modules are `.ts`.
  - Vite 8.4.6's `node_modules/vite/dist/node/chunks/node.js` defines the planned-default warning (`formatNativeConfigIncompatWarning`).
- **Migration Path**: Either (a) add `"type": "module"` to `auralis-web/frontend/package.json`, then fix the two extensionless imports and replace `__dirname`; or (b) rename `vitest.config.ts`, `vite.manualChunks.ts` and `vite.appVersion.ts` to `.mts`/`.mjs` equivalents and update the imports plus `tsconfig.node.json` include list. Re-run `pnpm run type-check`, the frontend tests, and `vite build`; confirm the warning is gone.
- **Risk**: Current builds and tests pass; the warning is console-only. The next Vite major with native config loading as default will fail to load the configs unless one of the fixes lands. The warning also adds noise to every Vitest run.

## 3. Dependency Upgrade Roadmap

| Order | Item | Breaks anything? |
|---|---|---|
| 1 | Replace the test's `QueryClient.fetchQuery()` with `query()` before the next TanStack Query major (DEP-1) | No; 4/4 tests already pass and the call shape is identical |
| 2 | Make Vite/Vitest configs native-loader compatible before the next Vite major (DEP-2) | No runtime change; config/import-only migration |
| 3 | numpy 2.5 with numba 0.68.x (#6347, still open) | Needs a scratch-environment DSP/analysis/fingerprint run |
| 4 | anyio newer than 4.14.2 to clear the pytest 10 warning (#6349, still open) | Low risk; pairs with starlette/httpx |
| Later | pytest plugin pins (#6348), legacy aliases (#6350), root unused deps (#6351), orphan configs (#6352) | Existing issues, unchanged |

## 4. Migration Effort Estimate

| Finding | Size | Call sites |
|---|---|---|
| DEP-1 | Small | 1 test call site in 1 file |
| DEP-2 | Small | 6 warning items across 4 config/helper files (plus manifest/tsconfig reference updates) |

## 5. Dimension Coverage Notes

| Dimension | Checks | Result |
|---|---|---|
| 1. Python stdlib/language | Ruff 0.14.0 `--select UP,DTZ,NPY` over `auralis/`, `auralis-web/backend/`, `scripts/`, `tools/`; targeted greps for removed stdlib/typing/ssl/locale/threading patterns; import sweep of 395 `auralis` modules with `-W error::DeprecationWarning -W error::PendingDeprecationWarning`; backend `main` + key modules imported under the same flags; selected tests (28 passed) | No new deprecations. Ruff's 207 diagnostics are style/modernization except UP024/UP035 sites already covered by #6350. Import sweep and backend import clean; only #6349 warning in the sample run |
| 2. NumPy/SciPy/audio | `scripts/check_deprecated_idioms.py` (passes); removed NumPy alias/`numpy.core`/`fftpack` greps; `librosa.load` call sites traced to `FFMPEG_FORMATS` guards; `requirements.txt`/lock pins checked | Clean. No removed aliases or audio libraries in tracked production code. `desktop/resources/auralis` still contains an old `np.hanning`/future-import copy but is gitignored build output regenerated by release CI (see Not findings) |
| 3. FastAPI/Pydantic/SQLAlchemy | Greps for `class Config`, `@validator`, `@root_validator`, `schema_extra`, `orm_mode`, `parse_obj`, `from_orm`, `@app.on_event`, `session.query`, legacy `Column`, `engine.execute`; `mypy --enable-error-code deprecated` over 671 files | Clean; mypy reports `Success: no issues found in 671 source files`. Remaining `.json()` hits are HTTP `Response.json()`/`request.json()`, not Pydantic v1 calls |
| 4. React/Redux/MUI | TypeScript language service `@deprecated` suggestion diagnostics over 928 source files (installed React 18.3.1, MUI 9.6.0, Redux Toolkit 2.17, TanStack Query 5.109.0); legacy React/MUI pattern greps | 11 diagnostics: 10 known kept `ScriptProcessorNode`/`navigator.platform` fallback uses (#4623/#4556), plus **DEP-1** (`fetchQuery` in one test). No deprecated MUI/React production usage |
| 5. Node/npm/Electron/Vite | Desktop `node --pending-deprecation --test` (60 pass); desktop/frontend source greps for deprecated Node and browser APIs; lockfile `deprecated:` entries; Vite config load through `loadConfigFromFile` and Vitest test run | **DEP-2** surfaced. No deprecated Node APIs in `desktop/` or frontend scripts. Root/frontend lockfiles have zero deprecated entries; desktop has the same 5 upstream-blocked transitives (`boolean`, `glob@7.2.3`, `inflight`, `lodash.isequal`, `rimraf@2.6.3`) recorded in closed #5429 |
| 6. Rust/PyO3 | `cargo check --offline --locked --all-targets` in `vendor/auralis-dsp/`; removed PyO3/Python-API greps; Cargo manifest/lock checked | Clean; zero warnings. No `allow_threads`/`with_gil`/`PyObject`/`PYO3_USE_ABI3_FORWARD_COMPATIBILITY`; `Cargo.lock` tracked |
| 7. Internal | Greps for `warnings.warn`, `DeprecationWarning`, `@deprecated`, compatibility comments; mypy deprecated code check | No first-party `@deprecated` decoration or `DeprecationWarning` emission. The existing `SetQueueRequest.tracks` compatibility alias remains tracked by #6792; tracked production tree passes `scripts/check_deprecated_idioms.py` |
| 8. Config/CI | All `uses:` entries in `.github/workflows/` + `.github/actions/`; all Python/Node versions; `pnpm/action-setup` inputs; baseline gate invocations; version consistency; pre-commit revs; workflow/tooling greps | All 64 `uses:` entries are 40-char SHA-pinned or local (`./.github/actions/...`); all Python jobs 3.14 and Node jobs 24; no `pnpm/action-setup` `version:` inputs; baseline gates still invoked with `--strict-stale`; version 1.5.1 agrees in `auralis/version.py` and manifests; ruff pinned 0.14.0 in workflow, pre-commit and docs; `check_deprecated_idioms.py` wired into the `gates` job |

### Regression checks on earlier findings

- **#6813** (Electron 45 macOS floor): still fixed — `desktop/package.json` sets `build.mac.minimumSystemVersion` to `13.0`, and `README.md`, `docs/getting-started/USER_GUIDE.md` and `docs/releases/RELEASE_NOTES_1_5_1.md` state macOS 13 (Ventura) or later.
- **#6814** (`from __future__ import annotations` in production): still fixed — `python scripts/check_deprecated_idioms.py` exits 0 on the live tree; the gate is in `.github/workflows/backend-tests.yml` (`gates` job) and its regression test passes.
- **#6815** (`np.hanning` in production): still fixed — same gate exits 0 and the gate test passes.
- **#6816** (ruff 0.12.12 on Python 3.14): still fixed — `.github/workflows/backend-tests.yml`, `.pre-commit-config.yaml` and `docs/development/DEVELOPMENT_SETUP_BACKEND.md` pin 0.14.0; `uvx ruff@0.14.0` runs without the Python 3.14 preview warning.

### Not findings

- **Ignored build copy**: `desktop/resources/auralis/` contains stale `np.hanning`, future-import and older API copies, but `git ls-files desktop/resources` is empty; it is a gitignored staging directory that `.github/workflows/build-release.yml` overwrites with `rsync`/`Copy-Item` from `auralis/` before packaging. It is not tracked production code and was excluded from all counts.
- **Root/dev scripts outside the production gate**: `launch-auralis-web.py` and `.github/scripts/*.py` still contain `from __future__ import annotations`; prior audits (#5411/#6814) explicitly scoped the production rule to `auralis/`, `auralis-web/backend/` and `vendor/`, leaving tests/scripts/root files out. No new shipped-package site exists.
- **Deliberately kept browser fallback APIs**: `ScriptProcessorNode`/`AudioProcessingEvent` in `auralis-web/frontend/src/services/audio/BufferScheduler.ts` (#4623) and the `navigator.platform` fallback in `auralis-web/frontend/src/services/keyboardShortcutsService.ts` (#4556) remain the only DOM deprecated-symbol uses; both are documented in-code as intentional with modern paths ahead of them.
- **Tests**: `np.hanning` remains in test-only call sites (`tests/auralis/dsp/test_analysis_window_constants_6228.py`) and `from __future__ import annotations` remains in tests/scripts; production gate scope is intentional.
- **Runtime warning noise**: the only warning observed in the sampled pytest run is existing #6349 from anyio 4.14.2; no new first-party or third-party deprecation warning appeared.

## Triage ledger (added 2026-12-29)

| Finding | Severity | Resolved by |
|---|---|---|
| DEP-1 | LOW | #6869 (new) |
| DEP-2 | LOW | #6870 (new) |
