---
description: "Audit only code changed in a recent commit range; write a report of new findings for /audit-publish"
argument-hint: "[--commits <N>] [--since <date>]"
---

# Incremental / Delta Audit

Audit only the code that has changed in a recent commit range and write a report of any new findings. Issues are created afterwards by `/audit-publish`, not by this command.

**Shared protocol**: Read `.claude/commands/_audit-common.md` first for project layout, severity framework, methodology, deduplication rules, and GitHub issue template.

## Arguments

This command accepts an optional commit range argument: `$ARGUMENTS`

- If provided, use it as the git range (e.g., `v1.1.0..HEAD`, `HEAD~20..HEAD`, `abc123..def456`)
- `--commits <N>` (what `/audit-suite` passes) means `HEAD~<N>..HEAD`; `--since <date>` means the range starting at the first commit after that date (`git log --since=<date> --format=%H | tail -1`, then `<that>~1..HEAD`). Translate either to a range before Step 1 — a raw flag in `RANGE` breaks `git log`
- If empty or not provided, default to `HEAD~10..HEAD`

## Severity Examples

| Severity | Delta-Specific Examples |
|----------|------------------------|
| **CRITICAL** | The change introduces audio corruption, data loss, or exploitable vulnerability |
| **HIGH** | The change breaks existing behavior or introduces a race condition |
| **MEDIUM** | The change is correct but incomplete or inconsistent with existing patterns |
| **LOW** | Style, naming, or minor quality issues in the changed code |

## Step 1: Gather Changed Files

```bash
cd /mnt/data/src/matchering
RANGE="${ARGUMENTS:-HEAD~10..HEAD}"
git log --oneline $RANGE
git diff $RANGE --name-only
```

## Step 2: Categorize Changes

Group changed files by risk domain:

| Domain | Patterns | Risk |
|--------|----------|------|
| **Audio Core** | `auralis/core/*`, `auralis/dsp/*` | HIGH |
| **Player** | `auralis/player/*` | HIGH |
| **Audio I/O** | `auralis/io/*` | HIGH |
| **Backend Streaming** | `auralis-web/backend/core/audio_stream*`, `auralis-web/backend/core/chunked_processor*`, `auralis-web/backend/core/chunk_*`, `auralis-web/backend/core/stream_*` | HIGH |
| **Backend WebSocket** | `auralis-web/backend/ws_handlers/*`, `auralis-web/backend/websocket/*` | HIGH |
| **Backend Routes** | `auralis-web/backend/routers/*` (coordinators + `*_deps.py` / `*_models.py` / per-concern siblings) | HIGH |
| **Backend Schemas** | `auralis-web/backend/schemas/*` | HIGH |
| **Backend Cache** | `auralis-web/backend/cache/*` | MEDIUM |
| **Backend App Wiring** | `auralis-web/backend/config/*` (middleware, CORS, router registration, lifespan), `auralis-web/backend/main.py` | HIGH |
| **Backend Security** | `auralis-web/backend/security/*` | HIGH |
| **Library/Database** | `auralis/library/*` | HIGH |
| **Analysis** | `auralis/analysis/*` | MEDIUM |
| **Engine Services** | `auralis/services/*` | MEDIUM |
| **Engine Support** | `auralis/utils/*`, `auralis/learning/*`, `auralis/cli/*`, `auralis/__version__.py` | MEDIUM (HIGH for `auralis/utils/artwork_security.py` and `auralis/utils/atomic_write.py`) |
| **Optimization** | `auralis/optimization/*` — live DSP, applied by `hybrid_processor.py` at import (#5142) | HIGH |
| **Backend Processing** | `auralis-web/backend/core/processing_engine.py`, `auralis-web/backend/core/job_*`, `auralis-web/backend/core/processor_*`, `auralis-web/backend/core/executors.py` | HIGH |
| **Backend Services** | `auralis-web/backend/services/*`, `auralis-web/backend/analysis/*` | MEDIUM |
| **Rust DSP** | `vendor/auralis-dsp/*` | HIGH |
| **Desktop shell** | `desktop/*` (Electron main / preload / backend spawn and shutdown, port cleanup, URL / IPC-sender gating) | MEDIUM |
| **Frontend Components** | `auralis-web/frontend/src/components/*` | LOW-MEDIUM |
| **Frontend Hooks** | `auralis-web/frontend/src/hooks/*` | MEDIUM |
| **Frontend Contexts** | `auralis-web/frontend/src/contexts/*` | MEDIUM |
| **Frontend Store** | `auralis-web/frontend/src/store/*` | MEDIUM |
| **Frontend API & Types** | `auralis-web/frontend/src/services/*`, `auralis-web/frontend/src/api/*`, `auralis-web/frontend/src/utils/*`, `auralis-web/frontend/src/types/*` | MEDIUM |
| **Frontend Design & Theme** | `auralis-web/frontend/src/design-system/*`, `auralis-web/frontend/src/theme/*`, `auralis-web/frontend/src/styles/*`, `auralis-web/frontend/src/config/*`, `auralis-web/frontend/src/a11y/*` | LOW-MEDIUM |
| **Tests** | `tests/*` | LOW |
| **Config/CI & tooling** | `.github/*`, `scripts/*`, `*.toml`, `*.ini`, `*.cfg`, `requirements*.txt`, `uv.lock`, `pnpm-lock.yaml`, `package.json`, `pytest-baseline.json`, `auralis-web/frontend/test-baseline.json`, `auralis-web/frontend/weak-tests-baseline.json`, `loc-ceilings.json` | MEDIUM |

## Step 3: Audit Each Changed File

For each changed file, read the diff and surrounding context. Check:

- [ ] **Audio invariants**: Is `len(output) == len(input)` still maintained? Is `audio.copy()` used before modification? Are dtypes preserved?
- [ ] **New bugs**: Logic errors, off-by-ones, null dereferences, unhandled exceptions?
- [ ] **Security**: File path validation weakened? New unvalidated inputs? CORS changes?
- [ ] **Concurrency**: Shared state without locks? Changed lock scope? RLock still protecting all state?
- [ ] **Contract breaks**: API endpoint changed — did the frontend update? Schema changed — did callers update?
- [ ] **Tests**: Corresponding test updates for new/changed code paths?
- [ ] **DSP correctness**: Phase coherence maintained? Spectral leakage introduced? Do backend chunk segments still tile with no crossfade (#4642)?

## Step 4: Cross-Layer Impact

For each changed file that crosses a layer boundary:

1. **Audio engine changed**: Does the backend still call it correctly? Does the chunked processor still work?
2. **Backend route changed**: Does the frontend API client match the new contract?
3. **Backend schema changed**: Does the frontend consume the new format correctly?
4. **WebSocket message format changed**: Are both sides in sync?
5. **Database schema changed**: Is there a forward-only `migration_vNNN_to_vNNN+1.sql` step in `auralis/library/migrations/`, with `__db_schema_version__` in `auralis/__version__.py` bumped to match? Do the ORM models, `to_dict()` and every repository/API field that read a dropped column (#5755) agree with the new schema? The reverse also bites: an ORM column added without a migration is never created on an existing library, because `create_all()` does not alter tables (#5718, fixed by `migration_v028_to_v029.sql`).
6. **Rust DSP changed**: Is the Python binding still correct? Do callers handle the new behavior?
7. **Coordinator or sibling changed** (`chunked_processor.py` / `chunk_*`, `processing_engine.py` / `job_*`, `processor_factory.py` / `processor_*`, `enhanced_audio_player.py` / `player_*_mixin.py`, a router module / its `*_deps.py` + per-concern siblings, a mixin-composed class such as `queue_service.py`, `playback_service.py` or `cache/manager.py`, `state_manager.py` + `position_ticker.py`, `level_manager.py` + `level_transition.py`, `playback_commands.py` + `seek_command.py` / `enhancement_params.py`, `path_security.py` + `path_allowlist.py` / `path_errors.py`, `seekable_source.py` + `seekable_probe.py` / `converted_wav_registry.py`, `streamlined_processor_cache.py` + `streamlined_processor_disposal.py`, `fingerprint_queue.py` + `fingerprint_queue_state.py`, `fingerprint_storage.py` + `fingerprint_store_maintenance.py`, the normal and enhanced stream entry points + `stream_permit.py` / `stream_pump.py`; the #6269-#6273 god-file splits made most of these, #6273's analysis / io / player / library / services splits (`playback_notifier.py`, `fingerprint_track_runner.py`, `track_audio_change.py`, `track_missing_files.py`, the artwork providers) added more, and #6692-#6698 and #6626 / #6627 added the rest): siblings share the coordinator's instance state — re-check the other side of the split.
8. **Shared by two callers** (`routers/library_scan.py` and `services/library_auto_scanner.py` through `services/scan_events.py` / `services/scan_fingerprint_enqueue.py`, #5912, and the terminal frames in `services/scan_complete_broadcast.py`, #6574): a change to one caller's payload or ordering must still match the other.
9. **Fingerprint dimension changed** (`auralis/analysis/fingerprint/*`, `vendor/auralis-dsp/src/*`): is `FINGERPRINT_ALGORITHM_VERSION` in `auralis/__version__.py` bumped with a history note so stored fingerprints are recomputed (v13-v17 each did), and do the sibling dimensions that read the same frames or window still agree (#6341)? A fingerprint engine failure must raise `FingerprintUnavailable` and fail the master, not return `{}` (#6107).
10. **Enhancement preset list changed**: do `auralis-web/backend/schemas/enhancement.py`, `auralis-web/backend/core/proactive_buffer.py` and `auralis-web/frontend/src/types/domain.ts` still agree?

## Phase 1: Audit

Write your report to: **`docs/audits/AUDIT_INCREMENTAL_<TODAY>.md`** (use today's date).

### Report Structure
1. **Change Summary** — Files changed, commit range, key themes
2. **High-Risk Changes** — Files in audio core/player/streaming/library domains
3. **Findings** — New bugs, regressions, or gaps from the changes
4. **Cross-Layer Impact** — Contract breaks between engine/backend/frontend
5. **Missing Tests** — Changed code paths without test updates

### Per-Finding Format

```
### <ID>: <Short Title>
- **Severity**: CRITICAL | HIGH | MEDIUM | LOW
- **Changed File**: `<file-path>` (commit: <hash>)
- **Status**: NEW | Existing: #NNN
- **Description**: What the change introduced or broke
- **Evidence**: Diff snippet showing the problematic change
- **Impact**: What breaks or could break
- **Suggested Fix**: What needs to change
```

## Phase 2: Report Finalization

1. Save the report to `docs/audits/AUDIT_INCREMENTAL_<TODAY>.md`
2. Do NOT create GitHub issues directly
3. Inform the user the report is ready and suggest:
   ```
   /audit-publish docs/audits/AUDIT_INCREMENTAL_<TODAY>.md
   ```

## Labels

Use labels when publishing: severity label + domain labels (`audio-integrity`, `dsp`, `player`, `backend`, `frontend`, `library`, `concurrency`, `websocket`, `streaming`) + `bug`
