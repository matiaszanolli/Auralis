---
description: "Recommend which audit(s) to run based on recent changes and audit history — the starting point, not an audit itself"
argument-hint: "[--since <ref>] [--full]"
---

# Audit Advisor & Orchestrator

Analyze recent changes and audit history to recommend which audit(s) to run, in what order, and with what focus. This is NOT an audit itself — it's the starting point that tells you what to audit.

See `.claude/commands/_audit-common.md` for project layout, methodology, and context management rules.

## Parameters (from $ARGUMENTS)

- `--since <ref>`: Git ref or date to analyze changes from (default: last 2 weeks)
- `--full`: Skip change analysis and recommend the full audit suite

## Step 1: Gather Change Intelligence

```bash
cd /mnt/data/src/matchering
git log --oneline --since="2 weeks ago"
git diff HEAD~20..HEAD --name-only
```

Categorize changed files by risk domain:

| Domain | File Patterns | Maps to Audit |
|--------|--------------|---------------|
| Audio Core/DSP | `auralis/core/*`, `auralis/dsp/*` (every `ProcessingParameters` field must have a ContinuousMode reader, #5576/#6650) | `/audit-engine` |
| Player | `auralis/player/*` | `/audit-engine`, `/audit-concurrency` |
| Audio I/O | `auralis/io/*` (`auralis/io/loaders/ffmpeg_orphan_guard.py` / `ffmpeg_space.py` / `decode_temp.py` manage the FFmpeg child and its intermediate WAV, #5734; `auralis/io/loaders/ffmpeg_decode_bounds.py` bounds a decode by policy, #6511, and `auralis/io/sndfile_guard.py` keeps unused containers away from the bundled libsndfile, #6512) | `/audit-engine`; the child-process and temp-file handling also `/audit-concurrency`; the two guards also `/audit-security` |
| Chunked Mastering | `auralis/core/mastering_*.py` | `/audit-engine`, `/audit-concurrency` |
| Optimization (LIVE) | `auralis/optimization/*` | `/audit-engine`, `/audit-concurrency` — live engine code applied by `hybrid_processor.py` at import (#5142); also run `python3 scripts/check_optimization_importers.py` |
| Caching | `auralis-web/backend/core/chunk_cache*`, `auralis-web/backend/core/chunk_disk_prune.py`, `auralis-web/backend/core/intensity_key.py`, `auralis-web/backend/core/dir_sweep.py` (the shared LRU pruner and age sweeper), `auralis-web/backend/core/thumbnail_cache.py`, `auralis-web/backend/core/thumbnail_sweep.py`, `auralis-web/backend/core/file_signature.py`, `auralis-web/backend/cache/*`, `auralis-web/backend/config/startup/thumbnail_store.py`, `auralis-web/backend/config/startup/owner_marker.py` (the chunk-cache owner marker, #6514: also `/audit-security`) | `/audit-backend` (dim 10) |
| Seek & buffering | `auralis-web/backend/core/stream_seek.py`, `auralis-web/backend/core/seekable_source.py`, `auralis-web/backend/core/seekable_probe.py`, `auralis-web/backend/core/converted_wav_registry.py`, `auralis-web/backend/core/stream_*_chunks.py`, `auralis-web/backend/core/stream_gates.py`, `auralis-web/backend/core/proactive_buffer.py` | `/audit-backend` (dim 11), `/audit-integration` (flow 8) |
| Analysis/Fingerprint | `auralis/analysis/*` (incl. `auralis/analysis/loudness_filter_design.py`, `auralis/analysis/loudness_true_peak.py`, `auralis/analysis/fingerprint/body_window.py`, `auralis/analysis/fingerprint/track_audio.py`, `auralis/analysis/fingerprint/preloaded_fingerprint.py`; `auralis/analysis/fingerprint/analysis_budget.py` is a concurrent gate shared by every analysis worker and the stream-init path) | `/audit-engine`; `analysis_budget.py` also `/audit-concurrency` |
| Engine services | `auralis/services/*` (fingerprint queue/workers/`fingerprint_claim.py`, artwork) | `/audit-engine`, `/audit-concurrency` |
| Engine support | `auralis/utils/*`, `auralis/learning/*` (reference-cloud seeder only, #5763), `auralis/cli/*`, `auralis/__version__.py` (`__db_schema_version__` — a bump needs a matching `auralis/library/migrations/` file) | `/audit-engine`; `auralis/utils/artwork_security.py` also `/audit-security`; `auralis/version.py` / `auralis/__version__.py` also `/verify-release` (Gate 1) |
| Library/Database | `auralis/library/*` (`auralis/library/sidecar_signature.py` decides whether a `.25d` file is trusted, #6522; `auralis/library/sqlite_wal.py` is the WAL switch every engine runs on connect) | `/audit-engine`, `/audit-concurrency`; `sidecar_signature.py` also `/audit-security` |
| Backend Routes | `auralis-web/backend/routers/*` (coordinators + their `*_deps.py` / `*_models.py` / per-concern siblings, #5831/#5832) | `/audit-backend` |
| Backend Schemas | `auralis-web/backend/schemas/*`, `auralis-web/backend/routers/*_models.py` | `/sync-contracts`, `/audit-backend` |
| WebSocket/Streaming | `auralis-web/backend/core/audio_stream*`, `auralis-web/backend/core/chunked_processor*`, `auralis-web/backend/core/stream_*`, `auralis-web/backend/core/chunk_*`, `auralis-web/backend/ws_handlers/*`, `auralis-web/backend/websocket/*` | `/audit-backend`, `/audit-integration` |
| Processing engine & executors | `auralis-web/backend/core/processing_engine.py`, `auralis-web/backend/core/job_*`, `auralis-web/backend/core/processor_*` (incl. `processor_lease.py`, #6091), `auralis-web/backend/core/chunk_processor_lease.py`, `auralis-web/backend/core/executors.py`, `auralis-web/backend/core/task_cancellation.py`, `auralis-web/backend/core/queued_jobs.py`, `auralis-web/backend/core/fingerprint_single_flight.py` | `/audit-backend` (dims 4, 8), `/audit-concurrency` (dim 3) |
| Enhancement presets | `auralis-web/backend/schemas/enhancement.py`, `auralis-web/backend/core/proactive_buffer.py`, `auralis/core/config/preset_profiles.py`, `auralis-web/frontend/src/types/domain.ts`, `auralis-web/frontend/src/hooks/enhancement/*` | `/audit-integration` (flow 3), `/sync-contracts` |
| Backend Services | `auralis-web/backend/services/*` (scan publishing / fingerprint enqueue shared by manual and auto scans, queue and playback sequencers, `loop_bound_lock.py`: also `/audit-concurrency` dim 3), `auralis-web/backend/core/*`, `auralis-web/backend/analysis/*` | `/audit-backend` |
| Backend top-level modules | `auralis-web/backend/helpers.py`, `auralis-web/backend/player_state.py` (the only `.py` files beside `main.py`) | `/audit-backend` |
| Frontend Components | `auralis-web/frontend/src/components/*`, `auralis-web/frontend/src/a11y/*` (focus management) | `/audit-frontend` (dim 8 for a11y) |
| Frontend Hooks | `auralis-web/frontend/src/hooks/*` | `/audit-frontend`, `/audit-integration` |
| Frontend Store | `auralis-web/frontend/src/store/*` | `/audit-frontend` |
| Frontend Contexts | `auralis-web/frontend/src/contexts/*` | `/audit-frontend`, `/audit-integration` |
| Frontend API & types | `auralis-web/frontend/src/services/*`, `auralis-web/frontend/src/api/*`, `auralis-web/frontend/src/utils/*` (`apiRequest.ts`, `httpError.ts`, `queryRetry.ts`, `retryTransient.ts`, `lazyWithRetry.tsx`), `auralis-web/frontend/src/types/*` | `/sync-contracts`, `/audit-frontend` |
| Design system & theme | `auralis-web/frontend/src/design-system/*`, `auralis-web/frontend/src/theme/*`, `auralis-web/frontend/src/styles/*`, `auralis-web/frontend/src/config/*` | `/audit-frontend` (dim 5) |
| Rust DSP | `vendor/auralis-dsp/*` | `/audit-engine`, `/audit-security` |
| Config/Middleware | `auralis-web/backend/config/*` (CORS, rate limit, security headers, routes, lifespan; `auralis-web/backend/config/parent_lifeline.py` ends the packaged backend when its Electron parent dies, #6720: also `/audit-concurrency`), `auralis-web/backend/main.py` | `/audit-security`, `/audit-backend` |
| Security modules | `auralis-web/backend/security/*`, `auralis-web/backend/websocket/connection_manager.py` (the connect-time Origin check), `auralis-web/backend/websocket/rate_limiter.py`, `auralis-web/backend/websocket/message_validation.py` | `/audit-security` |
| Desktop shell | `desktop/*` (Electron) | `/audit-deprecation` (Electron APIs); `/audit-security` reads the packaged spawn env and port pin (`desktop/backend-env.js`) and readiness checks, the build-time digest check on the packaged backend binary (`desktop/backend-integrity.js`, #6527), URL / IPC-sender gating (`desktop/url-safety.js`) and the Electron fuses, permission denial and `handleTrusted` IPC wrapper in `desktop/main.js` (#6174, pinned by `desktop/main-hardening.test.js`); backend shutdown (`desktop/backend-shutdown.js`, SIGTERM then SIGKILL, #5992) is a lifecycle matter for `/audit-concurrency`. Renderer context isolation and the `desktop/preload.js` surface beyond those checks are still not a dedicated audit dimension: flag them rather than assuming they were checked |
| Tests | `tests/*` | `/audit-regression` |
| Dependencies & locks | `pyproject.toml`, `requirements*.txt` (incl. the hash-locked `requirements-lock.txt` and `requirements-build.txt`), `uv.lock`, `pnpm-lock.yaml`, `desktop/pnpm-lock.yaml`, `*/package.json`, `vendor/auralis-dsp/Cargo.toml` | `/audit-deprecation` (dims 1, 5, 6, 8), `/audit-security` (A06); `dependency-audit.yml` is the CI gate for advisories |
| CI & tooling | `.github/*` (incl. the nightly `slow-tests.yml`, #5966, gated on `pytest-slow-baseline.json`, #6502), `scripts/*`, `auralis-web/frontend/scripts/*` (`check-test-baseline.mjs`, `check-weak-tests.mjs`), `pytest-baseline.json`, `pytest-slow-baseline.json`, `auralis-web/frontend/test-baseline.json`, `auralis-web/frontend/weak-tests-baseline.json`, `loc-ceilings.json` | `/audit-deprecation` (workflows, gate scripts, guards), `/audit-tech-debt` (`scripts/check_loc_ratchet.py`, `scripts/check_breadcrumbs.py`, `scripts/check_weak_assertions.py`, `auralis-web/frontend/scripts/check-weak-tests.mjs`, baselines) |
| Docs & contributor guides | `CLAUDE.md`, `AGENTS.md`, `docs/*`, `README.md`, `auralis-web/backend/WEBSOCKET_API.md` | `/audit-tech-debt` (doc rot); `python3 scripts/check_doc_counts.py --check-docs` for the shared counts |
| Audit skills | `.claude/commands/*`, `.claude/agents/*` | `/audit-sync` (re-sync claims; `_audit-validate.sh` for paths) |

## Step 2: Check Audit Coverage History

Read `docs/audits/` to see what's been audited recently:

```bash
ls -lt docs/audits/AUDIT_*.md | head -15
```

For each recent report, note the date, type, and finding count. Build a coverage freshness table:

```
| Audit Type    | Last Run   | Days Ago | Status      |
|---------------|------------|----------|-------------|
| engine        | 2026-03-15 | 4        | FRESH       |
| security      | 2026-03-01 | 18       | STALE       |
| backend       | never      | —        | NEVER RUN   |
| ...           | ...        | ...      | ...         |
```

Freshness rules: FRESH = <5 days, OK = 5-14 days, STALE = 14-30 days, NEVER RUN = no report found.

## Step 3: Cross-Reference Open Issues

```bash
gh issue list --limit 1000 --state open --json labels --jq '.[].labels[].name' | sort | uniq -c | sort -rn
```

Identify which domains have the most open issues — high counts may indicate diminishing returns from re-auditing vs. fixing.

## Step 4: Generate Recommendations

Based on changes, coverage freshness, and open issues, output a concrete audit plan.

### Output Format

```
## Audit Recommendation — <DATE>

### Change Summary
- N commits, M files changed
- Key domains: <list domains with changes>

### Recommended Audit Sequence

| Priority | Command | Reason | Suggested Focus |
|----------|---------|--------|-----------------|
| 1 | `/audit-security` | CORS/middleware changed + 18 days stale | `--focus A01,A05,A07` |
| 2 | `/audit-engine` | DSP pipeline modified, player changes | `--focus 1,2,5` |
| 3 | `/audit-regression` | 10 days since last run, 5 new fixes merged | — |
| SKIP | `/audit-frontend` | Ran 3 days ago, no component changes | — |

### Quick Wins
- `/audit-incremental` — 15 commits since last run, fast to execute

### Coverage Gaps
- `/audit-deprecation` has NEVER been run. Consider after next dependency update.

### Open Issue Hotspots
- `concurrency`: 8 open — consider fixing backlog before re-auditing
- `security`: 3 open — audit may find more
```

## Important Rules

- Do NOT perform any audit yourself. Your job is to ADVISE, not audit.
- Do NOT create GitHub issues. That's for `/audit-publish`.
- Base recommendations on evidence (git log, file diffs, audit history), not assumptions.
- If `--full` is passed, recommend the full suite: `/audit-suite --preset comprehensive`.
- Recommend `/audit-sync` when the audit skills have drifted: `git rev-list --count "$(cut -d' ' -f1 .claude/commands/audit-sync/BASELINE)"..HEAD` above ~100 commits (the `/verify-release` Gate 13 threshold), or when any "Audit skills" row above matched.
- Always recommend `/audit-incremental` as a quick win if there are unaudited commits.
- Recommend `/audit-tech-debt` (or `/audit-suite --preset tech-debt-deep`) when a milestone just closed, after a large refactor, or when `AUDIT_TECH_DEBT_*.md` has never run / is >90 days stale — it targets debt (markers, dead code, duplication, oversized files), not correctness, so it complements rather than overlaps the bug-hunting audits.
- **Note**: Deep audits now use subagent architecture internally — they will not exhaust the context window.
