# Deprecation audit · 30 December 2026

## Executive summary

The review of `c3bc74239` found **one new low-severity finding**. No new critical, high or medium finding was confirmed. Replace one Pillow method in an artwork test before lifting the dependency to version 14. The current runtime and supported dependency floor already include the replacement.

This review used source and manifest scans, local compiler checks, targeted tests and npm package metadata across eight dimensions. Deduplication covered 6,642 issue titles through #6922 and relevant local issue snapshots. Existing reports were excluded. No project source was modified.

## Findings

### DEP-01 — Artwork regression tests still read pixels through Pillow’s deprecated getdata

- **Severity** LOW
- **Dimension** Python imaging dependencies
- **Status** NEW
- **Location** `tests/backend/test_artwork_palette_downscale_6587.py:31-33`
- **Deprecated API** The grayscale mean helper calls `sum(lum.getdata())`.
- **Deprecated since** Pillow 12.1.0, documented in [Pillow’s deprecation notes](https://pillow.readthedocs.io/en/stable/deprecations.html#image-getdata).
- **Removal version** Pillow 14.0.0. The installed Pillow 13.0.0 warning schedules removal for 2027-10-15.
- **Replacement** Use `sum(lum.get_flattened_data())` with the same divisor. The replacement returns a tuple, which supports the sum used here. The project floor of Pillow 12.3 in `pyproject.toml:83` is above the [12.1.0 introduction](https://pillow.readthedocs.io/en/stable/releasenotes/12.1.0.html#image-get-flattened-data). `requirements.txt:61` and `requirements-lock.txt:1208` both pin 13.0.0.
- **Affected files** One test module, one call site. The repository-wide tracked Python search found no other calls.
- **Evidence** Under Python 3.14.0 and Pillow 13.0.0, the focused test file passed five tests and emitted the warning six times with `-W always::DeprecationWarning`. The [GitHub Actions run](https://github.com/matiaszanolli/Auralis/actions/runs/52797922077/job/163427679267) also logged it. Rebinding only this method in a disposable Python process to the replacement preserved all five tests with deprecations treated as errors.
- **Migration path** Change the method inside the test helper, keep the grayscale conversion and tolerances, then rerun that module with `-W error::DeprecationWarning`.
- **Risk** An upgrade to Pillow 14 would break the affected test cases before they could check downscaling quality. This helper does not ship with playback or artwork rendering.
- **Related** #6587 introduced regression coverage for indexed artwork. This finding concerns the test’s pixel reader.

## Coverage and existing work

| Dimension | Evidence and disposition |
|---|---|
| Python standard library | Parsed 1,857 tracked Python files under the engine, backend, scripts, tools and tests. A Ruff UP and NPY scan flagged six legacy typing imports and eight error aliases covered by #6350. No removed standard library import was confirmed in the reviewed patterns. |
| Scientific, audio and imaging libraries | Checked installed NumPy 2.5.5, SciPy 1.18.1, librosa 1.1.0 and SoundFile 0.14.0 against the call sites. The whole-track and windowed fingerprint paths dispatch FFmpeg formats separately before librosa. Legacy NumPy random helpers alone did not establish an API removal. See DEP-01 for Pillow. |
| FastAPI, Pydantic and SQLAlchemy | Inspected migration patterns against FastAPI 0.170.3, Pydantic 2.14.4 and SQLAlchemy 2.1.10. The eight Column declarations are association table columns. The scan did not identify a live V1 model serializer, startup decorator or session.query call. |
| React, Redux and MUI | The project TypeScript 7.1.2 check completed cleanly. An additional TypeScript 5.9.3 suggestion pass on 933 frontend files identified the tracked QueryClient.fetchQuery call (#6869), an intentional audio fallback (#4623) and platform checks (#4556). The old compiler marked Navigator.platform deprecated while the project’s 7.1.2 declarations did not. I excluded this as a new finding. |
| Node, npm and build tools | All 38 installed direct package versions across three manifests returned no deprecation flag from the [npm registry](https://registry.npmjs.org/). The desktop lock still records boolean, glob 7, inflight, lodash.isequal and rimraf 2, already reviewed under #5429 as upstream maintenance. Vite and Vitest config compatibility is tracked in #6870. |
| Rust, PyO3 and Cargo | The tracked Cargo lock resolved PyO3 0.29.2 and ndarray 0.16.1. Offline locked all-targets cargo check passed with Rust 1.96.0 and the Python 3.14 virtual environment. Edition 2024 and minimum Rust 1.85 are explicit. The old ABI flag appears in workflow comments only. |
| Internal conventions | Eleven tests still supply the deprecated gain smoother alpha parameters (#6901). The deprecated fingerprint CRUD placeholder remains tracked under #6900. |
| Configuration and CI | Checked 11 workflows, Python 3.14 setup, pnpm setup without a duplicate version, three strict baseline checks and the five guard workflows. The Python and package manifest application versions agree at 1.5.1. The locked formatter and pre-commit versions differ as tracked by #6899. |

The checks target deprecation signals. They do not establish compatibility with every unreleased dependency, execute full packaged desktop builds or inspect vulnerabilities.

## Dependency upgrade roadmap

1. Change the Pillow test helper on the current pin. No dependency update or compatibility shim is required.
2. Before the next TanStack Query major, resolve #6869 and rerun the retry budget tests. Review #6870 before changing the frontend configuration loader.
3. Align tool pins under #6899 during a separate tooling update. Recheck desktop transitive notices when upgrading their parent packages. No new Rust migration was identified.

## Migration effort

**DEP-01 · Small** — one method call, one test file and five focused test cases. No data conversion or production deployment is needed.

## Triage ledger (added 2026-12-30)

| Finding | Severity | Validation | Deduplication | GitHub issue |
|---|---|---|---|---|
| DEP-01 | LOW | Confirmed | New | [#6947](https://github.com/matiaszanolli/Auralis/issues/6947) |
