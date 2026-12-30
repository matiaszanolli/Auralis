---
description: "Run the full pre-release checklist and emit a READY / NOT READY verdict"
argument-hint: "[<target-version>]"
---

# Pre-Release Verification Gate

Run complete pre-release checklist. Produces READY / NOT READY verdict.

**Input**: `$ARGUMENTS` = optional target version (default: read from `auralis/version.py`)

## Step 1: Determine Version

```bash
# Read current version
grep -E "^__version__" auralis/version.py
# If $ARGUMENTS provided, use that as target version
```

## Step 2: Run All 13 Gates

Execute each gate and record PASS / FAIL / WARN:

### Gate 1: Version Consistency

Check that version strings match across all sources (`auralis/version.py` is the source of truth; `sync_version.py` propagates it):
```bash
python scripts/validate_release_metadata.py            # add --expected <target-version> when $ARGUMENTS names one
```
This is the same stdlib-only check the `build-release.yml` preflight runs.

**Verdict**: FAIL if versions don't match.

### Gate 2: Python Type Checks

```bash
mypy auralis/ auralis-web/backend/ --ignore-missing-imports 2>&1 | tail -20
```

**Verdict**: FAIL on any type error. WARN on notes/hints.

### Gate 3: Frontend Type Checks

```bash
cd auralis-web/frontend && pnpm run type-check:prod 2>&1 | tail -20   # production sources
pnpm run type-check 2>&1 | tail -20        # all sources, spec files included (#5640)
```

Both are blocking steps in `.github/workflows/frontend-typecheck.yml`.

**Verdict**: FAIL on any type error from either command. WARN if the command is not available.

### Gate 4: Python Tests

```bash
python -m pytest -q -m "not slow" -p no:randomly \
  --ignore=tests/backend/test_system_api.py \
  --ignore=tests/concurrency/test_thread_safety.py \
  --junitxml=pytest-results.xml 2>&1 | tail -5
python scripts/check_pytest_baseline.py pytest-results.xml --strict-stale
# static gates backend-tests.yml runs in its own `gates` job
python scripts/check_weak_assertions.py && python scripts/check_weak_assertions.py --zero
python scripts/check_loc_ratchet.py
python scripts/check_breadcrumbs.py
python scripts/check_deprecated_idioms.py   # retired __future__ annotations and np.hanning (#6814, #6815)
pipx run ruff==0.14.0 check --no-cache --select F401,F811,F841 auralis auralis-web/backend scripts tools   # same pin and rules as the gates job (#6607)
```

This is the one place the whole backend suite runs: it takes tens of minutes, and the two ignored files hang when run whole. The suite is a ratchet against `pytest-baseline.json`, so a raw failure is not a finding (see the Test Baselines section of `_audit-common.md`).

**Verdict**: FAIL on any failure not listed in `pytest-baseline.json`, or on a baseline entry that ran and passed (`--strict-stale`), or if the report is missing or collected 0 tests, or if any of the six static-gate commands exits non-zero. Report count: passed/failed/skipped.

### Gate 5: Frontend Tests

```bash
cd auralis-web/frontend
pnpm run test:ci || export VITEST_EXIT_CODE=$?   # CI does the same: the gate is told vitest's exit code (#5679)
pnpm run test:baseline -- --strict-stale
pnpm run test:weak:selftest && pnpm run test:weak   # weak-spec ratchet, a step in frontend-test.yml (#5682)
```

**Verdict**: FAIL on any failure not listed in `auralis-web/frontend/test-baseline.json` (empty since #6076, so any failure counts), on a spec added to the weak-spec baseline (`auralis-web/frontend/weak-tests-baseline.json`), on a stale baseline entry, on a missing report, on a run that collected under 90 % of the tests the baseline was generated from, or when vitest exited non-zero with no failing test in the report (a crashed worker, not a baselined failure). WARN if no tests found.

### Gate 6: DSP Invariants

Invoke the `/verify-dsp` checklist mentally (read all DSP files and verify the 6 invariants). Report any CRITICAL violations.

**Verdict**: FAIL on any CRITICAL violation. WARN on non-critical.

### Gate 7: Open Blockers

```bash
gh issue list --label "critical" --state open --json number,title
gh issue list --label "high" --state open --json number,title
```

**Verdict**: FAIL if any critical issues open. WARN if high issues open. Report counts.

### Gate 8: Audit Freshness

Check `docs/audits/` for the most recent audit of each type:
```bash
ls -la docs/audits/AUDIT_*.md
```

**Verdict**: WARN if any audit type is older than 14 days. Report dates.

### Gate 9: Regression Seeds

Check that regression test markers exist and pass:
```bash
python -m pytest -q -m "regression" \
  --ignore=tests/backend/test_system_api.py \
  --ignore=tests/concurrency/test_thread_safety.py 2>&1 | tail -20
```

**Verdict**: FAIL if regression tests fail. WARN if no regression tests found.

### Gate 10: Dependencies

The same checks CI runs: `dependency-audit.yml` (#6178) and the three pin guards in `requirements-pin-guard.yml` (`check_pyproject_deps.py`, `check_lock_matches_manifest.py`, and `check_build_tools_locked.py`, #6151):
```bash
# Python: the hash-locked runtime set must be advisory-free and the build tooling hash-locked
python -m pip install pip-audit && pip-audit -r requirements-lock.txt --no-deps --disable-pip
# uv.lock builds the developer and CI environments, so it is audited too (#6530)
mkdir -p /tmp/audit/auralis && uv export --frozen --no-hashes --no-emit-project > /tmp/audit/auralis/uv-lock.txt && pip-audit -r /tmp/audit/auralis/uv-lock.txt --no-deps --disable-pip
python .github/scripts/check_build_tools_locked.py
python .github/scripts/check_lock_matches_manifest.py
python .github/scripts/check_pyproject_deps.py

# JS: production trees of the root, desktop and frontend packages (high/critical block)
for d in . desktop auralis-web/frontend; do (cd "$d" && pnpm audit --prod --audit-level high); done

# Rust (also rust-audit.yml)
cargo audit --file vendor/auralis-dsp/Cargo.lock

# Outdated, informational
cd auralis-web/frontend && pnpm outdated 2>&1 | head -20
```

**Verdict**: FAIL on any advisory against `requirements-lock.txt`, `uv.lock` or `Cargo.lock`, a high/critical advisory in a production npm tree, or a failing lock/pin script. WARN on a dev/build-tree advisory (`pnpm audit --audit-level high` without `--prod` is a non-blocking CI step; #6181 refreshed those locks, closed, `13c30e237`, leaving only a LOW esbuild advisory that needs a vite major) or when `pip-audit` / `cargo audit` is not installed. INFO on outdated.

### Gate 11: Rust DSP Build

```bash
cd vendor/auralis-dsp && maturin develop --uv --release 2>&1 | tail -10   # --uv: a uv venv has no pip
```

**Verdict**: FAIL if build fails. PASS if succeeds or Rust not required.

### Gate 12: Frontend Build

```bash
cd auralis-web/frontend && pnpm run build 2>&1 | tail -20
```

**Verdict**: FAIL if build fails.

### Gate 13: Audit-Skill Sync Age

The audit skills describe the code, and nothing but `/audit-sync` re-checks their claims (the path gate only catches deleted paths). Report how far they have drifted:
```bash
BASE=$(cut -d' ' -f1 .claude/commands/audit-sync/BASELINE)
git rev-list --count "$BASE"..HEAD
```

**Verdict**: WARN if more than 100 commits have landed since the sync baseline (recommend `/audit-sync`). Never FAIL.

## Step 3: Generate Verdict

### Report Format

```
# Pre-Release Verification: v<VERSION>
Date: <TODAY>

## Gate Results

| # | Gate | Status | Details |
|---|------|--------|---------|
| 1 | Version Consistency | PASS/FAIL | |
| 2 | Python Type Checks | PASS/FAIL | N errors |
| 3 | Frontend Type Checks | PASS/FAIL/WARN | |
| 4 | Python Tests | PASS/FAIL | X passed, Y failed |
| 5 | Frontend Tests | PASS/FAIL | X passed, Y failed |
| 6 | DSP Invariants | PASS/FAIL/WARN | N violations |
| 7 | Open Blockers | PASS/FAIL/WARN | N critical, M high |
| 8 | Audit Freshness | PASS/WARN | Oldest: N days |
| 9 | Regression Seeds | PASS/FAIL/WARN | N tests |
| 10 | Dependencies | PASS/WARN | |
| 11 | Rust DSP Build | PASS/FAIL | |
| 12 | Frontend Build | PASS/FAIL | |
| 13 | Audit-Skill Sync Age | PASS/WARN | N commits since sync |

## Verdict: READY / NOT READY

### Blockers (if NOT READY)
- <list of FAIL gates with details>

### Warnings
- <list of WARN gates with details>

### Recommendations
- <actions needed before release>
```

## Rules

- **FAIL on any gate failure**: A single FAIL makes the overall verdict NOT READY
- **WARN is non-blocking**: Warnings should be reviewed but don't block release
- **Critical open issues are automatic blockers**; open high issues are a WARN (Gate 7)
- **Run gates sequentially**: Some gates depend on earlier ones (e.g., tests need builds)
- **Be honest**: Don't skip gates or mark them PASS without actually checking
