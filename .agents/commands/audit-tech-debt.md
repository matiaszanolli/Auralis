---
description: "Audit accumulated technical debt — stale markers, dead code, duplication, magic numbers, stub impls, doc rot, oversized files"
argument-hint: "[--focus <dimensions>] [--depth shallow|deep] [--limit <N>]"
---

# Tech-Debt Audit

Audit Auralis for accumulated technical debt: code that runs, passes tests, and ships, but quietly raises the cost of every future change. The goal is **not** to find correctness bugs (`/audit-engine`, `/audit-backend`, `/audit-frontend`, `/audit-concurrency`, `/audit-security` cover those) — it's to surface decay that has crept in since the last cleanup pass, and to enforce the project's own principles (DRY, Modular < 300 lines, No Variants, Repository pattern — see CLAUDE.md).

**Architecture**: This is an orchestrator. Each dimension runs as an Agent-tool subagent (`subagent_type: general-purpose`, `model: sonnet`). Max 3 run concurrently.

See `.claude/commands/_audit-common.md` for project layout, methodology, deduplication, context-management rules, and the base finding format. See `.claude/commands/_audit-severity.md` for the unified severity scale.

## Parameters (from $ARGUMENTS)

- `--focus <dimensions>`: Comma-separated dimension numbers or names (e.g., `1,3,5` or `markers,duplication,complexity`). Default: all 10.
- `--depth shallow|deep`: `shallow` = surface counts and worst offenders; `deep` = file-by-file with concrete fix proposals. Default: `deep`.
- `--limit <N>`: Stop after N findings per dimension (useful for time-boxed audits). Default: unlimited.

## Scope

Tech debt across the whole repo:

- **Python engine**: `auralis/`
- **Python backend**: `auralis-web/backend/`
- **Frontend**: `auralis-web/frontend/src/`
- **Rust DSP**: `vendor/auralis-dsp/`
- **Tests**: `tests/`, `auralis-web/frontend/src/test/` and co-located specs
- **Docs & skills**: `docs/`, `CLAUDE.md`, `README.md`, `auralis-web/backend/WEBSOCKET_API.md`, `.claude/commands/audit-*.md`

Out of scope: correctness/security bugs (route them to the matching audit), and `~/.auralis/` runtime DB/cache.

## Extra Per-Finding Fields

In addition to the base format in `_audit-common.md`, every tech-debt finding adds:

- **Dimension**: Stale Markers | Dead Code | Logic Duplication | Magic Numbers | Stub Implementations | Test Hygiene | Stale Documentation | Backwards-Compat Cruft | File/Function Complexity | Audit-Finding Rot
- **Age** (when applicable): commit hash + date the debt was introduced (`git blame` / `git log -L`)
- **Effort**: trivial (≤30 min) | small (≤2 h) | medium (≤1 day) | large (>1 day — decompose first)

## Severity Guidance for Tech Debt

Tech-debt findings are almost always **LOW** under the standard scale (`_audit-severity.md`). Promote only when there's amplification:

| Promotion Trigger | Floor |
|-------------------|-------|
| Duplicated logic with divergent bug-fix history (one copy fixed, the other still carries the bug) | MEDIUM |
| `raise NotImplementedError` / `pass`-only / `...` stub reachable from a shipped route or the player pipeline | MEDIUM |
| `@pytest.mark.skip` / `it.skip` guarding a regression test for a closed CRITICAL/HIGH issue | MEDIUM |
| Stale doc/audit baseline that has misled an audit in the last 90 days | MEDIUM |
| Duplicated DSP scaffolding where one copy drops `audio.copy()` or a sample-count guard the other has | HIGH (audio integrity — see `_audit-severity.md`) |
| Magic constant that would silently truncate/overflow audio (sample rate, chunk size, buffer length) under documented use | HIGH |

Default every tech-debt finding to LOW unless one of the above fires. Do **not** invent correctness findings here — if you find a real bug, note it as `Related` and point the user at the owning audit.

## Phase 1: Setup

1. Parse `$ARGUMENTS` for `--focus`, `--depth`, `--limit`.
2. `mkdir -p /tmp/audit/auralis/tech-debt` — namespaced by project on purpose: `/tmp/audit/<audit-name>` is shared by every repo on the machine, and a second project's tech-debt run overwrote this one's `dim_*.md` files (#5847). Never write directly under a bare `/tmp/audit/tech-debt`.
3. Fetch dedup baseline (see `_audit-common.md` "Deduplication"):
   ```bash
   # canonical dump defined in _audit-common.md Deduplication step 1 (--limit 100000 + truncation assertion)
   gh issue list --state all --limit 100000 --json number,title,state,labels > /tmp/audit/auralis/tech-debt/issues.json
   gh issue list --state all --limit 1 --json number > /tmp/audit/auralis/tech-debt/highest.json
   # truncation assertion: the two numbers below must be equal (`_audit-common.md` Deduplication step 1)
   jq 'map(.number)|max' /tmp/audit/auralis/tech-debt/issues.json; jq '.[0].number' /tmp/audit/auralis/tech-debt/highest.json
   # derive the label view from the full dump; a second `gh ... --limit N` call silently truncates (700+ tech-debt issues exist)
   jq '[.[] | select(any(.labels[]; .name == "tech-debt")) | {number,title,state}]' /tmp/audit/auralis/tech-debt/issues.json > /tmp/audit/auralis/tech-debt/issues_tech_debt.json
   ```
4. Scan `docs/audits/` for prior tech-debt reports (`AUDIT_TECH_DEBT_*.md`).
5. Run the path-reference gate so Dim 7 / Dim 10 can treat its output as pre-confirmed findings:
   ```bash
   # Exit 0 = clean. Exit 1 = a STRICT-scope stale ref (.claude/** or the
   # authoritative docs) — always a real regression, report it. Exit 2 = a
   # docs/ ref beyond the ratchet baseline — also a real regression.
   # Both are auto-eligible Dim 7/10 findings (effort: trivial).
   # `|| true` only keeps the audit running past a non-zero exit; do not use
   # it to ignore the output (#5144 — that suppression is why the gate caught
   # nothing for a week).
   .claude/commands/_audit-validate.sh; echo "gate exit: $?"
   ```
6. Snapshot current totals as a baseline (so the report can show direction and the next run can diff).

   **Read the metric notes below before quoting any of these numbers in a report** (#4564): three of them are easy to misread, and two used to be computed in forms that systematically overstated debt.

   ```bash
   SRC_INC=(--include='*.py' --include='*.ts' --include='*.tsx' --include='*.js' --include='*.jsx' --include='*.rs' --include='*.mjs')
   SRC_DIRS=(auralis auralis-web/backend auralis-web/frontend/src vendor/auralis-dsp/src)
   # #5143: SRC_DIRS excludes the Python tests/ tree, and for a long time every
   # genuine marker in the repo lived there — so "markers, genuine = 0" was
   # reported as a repo-wide health signal while 9 markers sat unswept, 7 of
   # them citing CLOSED issues. tests/ is counted on its own line below rather
   # than folded into SRC_DIRS, so the shipped-code signal stays readable and
   # the two cannot be confused. (Frontend specs live under
   # auralis-web/frontend/src/**/__tests__ and are already inside SRC_DIRS.)
   #
   # Leaving SRC_DIRS itself untouched is the deliberate call: it also scopes
   # the `prose deferrals` line, which already filters test paths out via
   # NON_TEST, so widening it would have been a no-op there while inflating
   # `markers, raw`. The >300 LOC and 'any' censuses carry their own explicit
   # directory lists and are unaffected either way — all out of scope here.
   PY_TEST_DIRS=(tests)
   NON_TEST='test|__tests__|\.spec\.|/mocks/'
   # #5451: grep -n output lines whose source text starts as a comment (`*`
   # JSDoc body, `//`, `/*`). The 'any' regex matches English prose — "anywhere",
   # "identity: any reorder", "`Promise<any>`" in a doc comment — and those were
   # half the non-test count. A trailing `// …any…` after real code still counts;
   # that is rare and errs toward over-reporting, not hiding debt.
   TS_COMMENT_LINE='^[^:]+:[0-9]+:\s*(\*|//|/\*)'
   # Known non-marker uses of "XXX": design-system size tokens (xxxl/spacingXXXLarge),
   # the migration filename pattern (migration_vXXX_to_vYYY.sql), issue-number
   # placeholders (#3xxx), and "0.xxxx" digit runs in test strings.
   # `x{4,}` (#5143): runs of 4+ X are redaction/temp-name placeholders, never
   # markers — `(ref XXXXXXXX)` correlation ids, `.tmp-XXXX` suffixes. A real
   # XXX marker is exactly three, and `XXX\b` still matches inside a longer run
   # (the boundary falls at the end), so without this the tests/ line reports
   # three phantom hits.
   MARKER_FP='x{3,}l|v?XXX_to|#[0-9]xxx|0\.x{3,}|x{4,}'
   {
     # ONE case-insensitive sweep across every source language, minus known
     # false positives — so the number printed is GENUINE marker debt and a 0 is
     # a meaningful health signal. Previously two case-sensitive .py/.ts-only
     # greps whose every hit was a false positive (#4564).
     echo "markers, genuine (src):      $(grep -RIniE '(TODO|FIXME|HACK|XXX)\b' "${SRC_DIRS[@]}" "${SRC_INC[@]}" 2>/dev/null | grep -viE "$MARKER_FP" | wc -l)"
     echo "markers, raw (pre-filter):   $(grep -RIniE '(TODO|FIXME|HACK|XXX)\b' "${SRC_DIRS[@]}" "${SRC_INC[@]}" 2>/dev/null | wc -l)"
     # #5143: the tests/ half of the same census. Report BOTH lines — never
     # quote the src figure alone as a repo-wide "marker debt" number.
     echo "markers, genuine (tests/):   $(grep -RIniE '(TODO|FIXME|HACK|XXX)\b' "${PY_TEST_DIRS[@]}" --include='*.py' 2>/dev/null | grep -viE "$MARKER_FP" | wc -l)"
     # Prose deferrals — a recall-only probe for deferred work written as prose,
     # which no marker grep sees (#4564). The repo records deferrals as
     # TODO(#NNNN) markers now, so expect hits to be wording, not deferrals.
     echo "prose deferrals (non-test):  $(grep -RIniE 'for now|temporarily|workaround|revisit|not implemented' "${SRC_DIRS[@]}" "${SRC_INC[@]}" 2>/dev/null | grep -vE "$NON_TEST" | wc -l)"
     echo "NotImplementedError:        $(grep -RInE 'NotImplementedError' auralis auralis-web/backend --include='*.py' | wc -l)"
     echo "type: ignore (py):          $(grep -RIn 'type: ignore' auralis auralis-web/backend --include='*.py' | wc -l)"
     # Non-test + comment-filtered, like the 'any' line (TD10-09): the raw count is
     # `@ts-expect-error` type-contract assertions in specs plus JSDoc prose.
     echo "@ts-ignore/@ts-expect-error (non-test): $(grep -RInE '@ts-(ignore|expect-error)' auralis-web/frontend/src | grep -vE "$NON_TEST" | grep -vE "$TS_COMMENT_LINE" | wc -l)"
     echo "@ts-ignore/@ts-expect-error (raw):      $(grep -RInE '@ts-(ignore|expect-error)' auralis-web/frontend/src | wc -l)"
     # Non-test is the number that matters: specs and mocks are ~95% of the raw
     # hits, and quoting raw argues for a type-safety push the shipped code does
     # not need (#4564). Raw is kept only for trend continuity, so it stays
     # unfiltered; non-test also drops comment-prose hits (#5451).
     echo "'any' non-test (ts):         $(grep -RInE ':\s*any\b|as any|<any>' auralis-web/frontend/src --include='*.ts' --include='*.tsx' | grep -vE "$NON_TEST" | grep -vE "$TS_COMMENT_LINE" | wc -l)"
     echo "'any' raw incl. tests (ts):  $(grep -RInE ':\s*any\b|as any|<any>' auralis-web/frontend/src --include='*.ts' --include='*.tsx' | wc -l)"
     # Anchored to a decorator line: two hits of the unanchored grep were a
     # fixture's string literal, and the other 17 were `skipif` on tool/platform
     # availability (ffmpeg, POSIX), which is not debt (TD10-07).
     echo "skipped tests (py):         $(grep -RInE '^\s*@pytest\.mark\.(skip|xfail)\b' tests | wc -l)"
     echo "conditional skips (py):     $(grep -RInE '^\s*@pytest\.mark\.skipif' tests | wc -l)"
     echo "skipped tests (ts):         $(grep -RInE '^\s*(it|test|describe)\.(skip|todo)\(' auralis-web/frontend/src --include='*.ts' --include='*.tsx' | wc -l)"
     echo "py files >300 LOC:          $(find auralis auralis-web/backend -name '*.py' -exec wc -l {} + | awk '$1>300 && $2!="total"' | wc -l)"
     echo "ts/tsx files >300 LOC:      $(find auralis-web/frontend/src \( -name '*.ts' -o -name '*.tsx' \) -exec wc -l {} + | awk '$1>300 && $2!="total"' | wc -l)"
     echo "allow(dead_code) (rust):    $(grep -RInE 'allow\(dead_code\)' vendor/auralis-dsp/src 2>/dev/null | wc -l)"
     # DRIFT INDICATOR, not a pass/fail gate (#4924). Module-level DSP helpers
     # that default sample_rate to 44100 rather than requiring it: harmless
     # while every caller passes one explicitly (re-verified twice), but the
     # shape that silently mis-processes a 48k/96k file the day one doesn't.
     # Report the number and its direction; only investigate sites that are
     # NEW since the previous audit.
     # Matches the literal AND the named constant: #6636 (e6d667576) moved
     # every site to `= DEFAULT_SAMPLE_RATE`, and a literal-only grep then read
     # 4 — all docstring examples — while the 16 real defaults were unchanged.
     # Docstring example lines (`>>>` / `...`) are excluded; they are not defaults.
     echo "sample_rate default (44.1k): $(grep -rIn --include='*.py' -E 'sample_rate\s*:?\s*(int)?\s*=\s*(44100|DEFAULT_SAMPLE_RATE)\b' auralis auralis-web/backend | grep -vE '^[^:]+:[0-9]+:\s*(>>>|\.\.\.)' | wc -l)"
   } > /tmp/audit/auralis/tech-debt/baseline.txt
   ```

   **Metric notes** (#4564) — carry these labels into the report's Baseline Snapshot; do not relabel a filtered count as a raw one:

   | Metric | Read it as |
   |---|---|
   | `markers, genuine (src)` | The real marker debt in shipped code. CLAUDE.md principle 5 allows only `TODO(#NNNN)` markers citing a real issue, so a nonzero count is recorded debt, not by itself a regression — do not hardcode an expected value here (it moves with every deferral filed or fixed). List every hit with its cited issue's state — do not report the count alone. A bare marker, or one citing a **CLOSED** issue, is the finding. **Never quote this alone as the repo-wide figure** (#5143) — pair it with the `tests/` line below. |
   | `sample_rate default (44.1k)` | Module-level DSP helpers that default the rate (literal `44100` or `DEFAULT_SAMPLE_RATE`) instead of requiring it. Renamed from `sample_rate=44100 defaults` on 2026-12-04: after #6636 the literal-only grep read 4 (all docstring examples) while the true count stayed 16, so a pre-2026-12-04 report's figure includes 4 docstring lines — diff against 20 as 16. **A drift indicator, not a debt count** (#4924) — the number is meaningless in isolation, because every one of these is harmless while its callers pass a rate explicitly, and that has now been verified twice (2026-07-25, 2026-07-29). Report the value and its direction, and investigate only sites that are NEW since the previous audit. Do NOT hardcode a diff base in this skill — recompute it with the grep above each run and diff against the **previous audit report's** figure (#5223). The number written here went stale twice (48 on 2026-07-29 -> 43 on 2026-08-16 -> 30 on 2026-08-23) because nothing gates it, and a reader who trusts the prose diffs against the wrong base. What matters is not the total but the direction and its cause: every drop so far came from deleted files (*auralis/core/config.py* #4918, the *realtime_adaptive_eq/* package #4873, the *auralis-web/backend/encoding/* package #5147) with zero new sites, so name the files behind any change you report. |
   | `markers, genuine (tests/)` | The same census over the Python `tests/` tree, which `SRC_DIRS` excludes. Not expected to be 0: a marker here is legitimate when it cites an OPEN issue. What *is* a finding is a marker citing a **CLOSED** issue — that is provenance masquerading as tracking, and it is how 7 markers went unswept until #5143. Check each cited number's state before reporting. |
   | `markers, raw` | Diagnostic only. A gap vs `genuine` just means the false-positive filter fired; it is not debt. Never quote this as marker debt. |
   | `prose deferrals` | Deferrals are `TODO(#NNNN)` markers now (CLAUDE.md principle 5; #6599/#6600 converted the last prose ones), so on 2026-12-04 none of the 9-10 hits was an untracked deferral: they are HTTP 503 "temporarily unavailable" wording, "501 Not Implemented", "never revisits" prose and the already-counted `TODO(#5484)`. Expect near-0 real deferrals; a hit that *is* one is a candidate to convert into a marker (TD10-08). High recall, low precision — **read the hits, don't quote the number** as debt. Several have been filed and fixed before (e.g. #4405 reworded in `db0fc97a`, #4239 deleted in `65cae198`); dedup against closed issues too before filing. |
   | `'any' non-test` | The type-safety debt that ships. Quote this one. Excludes comment lines (#5451) — before that filter, half its hits were prose ("anywhere", "`Promise<any>`" in JSDoc), so a pre-2026-09-14 report's figure is not comparable; diff against it with that in mind. |
   | `skipped tests (ts)` | Anchored to a statement (`it.skip(`) in `.ts`/`.tsx` only (#6279): the unanchored grep matched the prose "mark it describe.skip" in a guard test's error string and a Markdown README, so it read 3 when the true count was 0. |
   | `NotImplementedError` | Was 12 hook declarations in mixin bases before #6235 turned them into class-level annotations (CLAUDE.md "Mixin host hooks"); it should now read 0. A hit with logic in its body, or a hook no class overrides, is a Dim 5 finding; a bare one-line host-hook stub is the old idiom and is itself worth reporting. |
   | `skipped tests (py)` / `conditional skips (py)` | Unconditional `skip`/`xfail` decorators only; it reads 0 today. `skipif` on ffmpeg or POSIX availability is reported on its own line (17 on 2026-12-04) and is environment gating, not rot. The old unanchored `skip\|skipif\|xfail` grep read 19 because it also matched a weak-assertion fixture's string literals (TD10-07), so a pre-2026-12-05 figure is not comparable. |
   | `@ts-ignore/@ts-expect-error (non-test)` | Reads 0. The raw line (42 on 2026-12-04) is `@ts-expect-error` type-contract assertions inside specs plus JSDoc prose about them (TD10-09); filtered like `'any' non-test`. A nonzero non-test figure is a finding. |
   | `'any' raw incl. tests` | Trend continuity only. Specs and mocks dominate it. Deliberately NOT comment-filtered, so its trend line stays continuous. |

   These greps are the definition of the metric — if a future run finds them wrong, fix them **here** rather than correcting the numbers by hand in one report (which is what #4564 was filed for).

## Phase 2: Launch Dimension Agents

Launch one Agent-tool subagent per selected dimension (max 3 concurrent). Each agent writes its output to `/tmp/audit/auralis/tech-debt/dim_<N>.md`.

Every agent prompt MUST include:
- The project root is `/mnt/data/src/matchering`.
- The `--depth` value and the `--limit` value (if set).
- The dedup files: `/tmp/audit/auralis/tech-debt/issues.json` and `/tmp/audit/auralis/tech-debt/issues_tech_debt.json` (apply the dedup protocol from `_audit-common.md`).
- The baseline file `/tmp/audit/auralis/tech-debt/baseline.txt`.
- The context-management rules from `_audit-common.md` (max 1500 lines/Read, grep-before-read, incremental writes).
- The per-finding format below (base format + the three extra fields), and the LOW-by-default severity rule with the promotion table above.
- A reminder: this is a **debt** audit — propose a concrete deletion/consolidation/extraction for every finding; do not re-derive correctness.

### Per-Finding Format

```
### <ID>: <Short Title>
- **Severity**: LOW (default) | MEDIUM | HIGH (only per the promotion table)
- **Dimension**: <one of the 10 names>
- **Location**: `<file-path>:<line-range>`
- **Status**: NEW | Existing: #NNN | Regression of #NNN
- **Age**: <commit> <date> (git blame; omit if not determinable)
- **Effort**: trivial | small | medium | large
- **Description**: What the debt is and why it raises change-cost
- **Evidence**: Code snippet or exact path demonstrating it
- **Impact**: What it slows down / what bug class it invites
- **Siblings**: Other locations with the same pattern (see `_audit-common.md` Sibling Detection)
- **Related**: Links to related findings / issues / owning audit
- **Suggested Fix**: Concrete deletion, consolidation site, or split axis (1-3 sentences)
```

### Dimension 1: Stale Markers (TODO / FIXME / HACK / XXX)
**Entry points**: `auralis/`, `auralis-web/backend/`, `auralis-web/frontend/src/`, `vendor/auralis-dsp/src/`, and `tests/` (its own baseline line, #5143)
**Checklist**:
- Each marker: how old? (`git blame` → commit + date — anything older than 6 months gets reported). Skip markers from the last 30 days unless they reference a closed issue.
- Does the marker reference an issue number (`#NNNN`)? Cross-check against the dedup files — a marker citing a CLOSED issue has outlived its driver (delete or reopen).
- `# TODO: implement` / `// TODO` markers in code paths now reachable from a shipped FastAPI route (`auralis-web/backend/routers/`) or the player pipeline (`auralis/player/`).
- `HACK` / `XXX` around DSP math (`auralis/dsp/`, `auralis/core/`) — note but route correctness concerns to `/audit-engine` as `Related`.
**Output**: `/tmp/audit/auralis/tech-debt/dim_1.md`

### Dimension 2: Dead Code & Unused Surface
**Entry points**: `auralis/` (largest: `auralis/analysis/`), `auralis-web/backend/`, `auralis-web/frontend/src/`, `vendor/auralis-dsp/src/`
**Checklist**:
- Python: unused functions / classes / imports (`ruff check --select F401,F811` or `vulture` if installed; otherwise grep the symbol for non-definition call sites). Private module functions no other module imports.
- Stale `# type: ignore` comments whose underlying error no longer exists (`mypy` no longer reports there).
- Frontend: unused exports / dead components / dead hooks (`ts-prune` or `eslint` `no-unused-vars` if configured; otherwise grep the export name across `src/`).
- Re-exports through `__init__.py` / `index.ts` that no consumer uses.
- Re-exports kept "so existing imports keep working" after an extraction (e.g. the `noqa: F401` `*_models` / `*_deps` re-export blocks in `auralis-web/backend/routers/settings.py`, `routers/artists.py` and `routers/library.py`; the ones in `cache/manager.py`, `routers/enhancement.py` and `chunked_processor.py` are gone, the last in `78a39d25`, #5775): check whether any **non-test** importer remains.
- Clusters already deleted are listed under Retired Architecture in `_audit-common.md` — do not re-report their absence.
- Rust DSP: every `#[allow(dead_code)]` — is the item actually called from the PyO3 boundary now, or still dead?
- **Don't flag**: `if TYPE_CHECKING:` imports, `pytest` fixtures, FastAPI dependency-injection callables, public API of `auralis/` that the desktop/CLI surface consumes, PyO3 `#[pyfunction]`/`#[pymethods]` exposed to Python.
**Output**: `/tmp/audit/auralis/tech-debt/dim_2.md`

### Dimension 3: Logic Duplication
**Entry points**: any subsystem with N>1 similar files — the Sibling Detection groups in `_audit-common.md` are the prime targets: `auralis/library/repositories/` (12 repos, each extends `BaseRepository`), `auralis-web/backend/routers/` (20 registered routers), `auralis-web/backend/core/` (the `stream_*.py` / `chunk_*.py` / `job_*.py` / `streamlined_*.py` families), `auralis/core/` (the `mastering_*.py` family), the repository mixins (`track_repository_*.py`, `playlist_*_mixin.py`, `fingerprint_*_mixin.py`), `auralis/dsp/`, `auralis-web/frontend/src/hooks/`.
**Checklist**:
- Repeated query scaffolding across `auralis/library/repositories/` (session open → query → `selectinload` → map) — should it funnel through a base-repository helper?
- Repeated request-validation / error-`HTTPException` / response-shaping boilerplate across `auralis-web/backend/routers/` (cross-reference `/sync-contracts` for the schema side).
- Repeated DSP pre/post-amble in `auralis/dsp/` and `auralis/core/` (copy-before-modify, normalize, clip-to-[-1,1]) — propose a shared utility, but FLAG (do not silently merge) any copy that omits a guard a sibling has.
- Repeated `useEffect` cleanup / WebSocket subscribe-unsubscribe patterns across `auralis-web/frontend/src/hooks/`.
- Mirrored constant lists instead of imports — the enhancement preset list is the live example (the preset row in `_audit-common.md` Sibling Detection names every copy). Each local copy is a consolidation candidate onto `schemas.VALID_PRESETS` / `types/domain.ts`, except where a layering boundary forbids the import (`core/proactive_buffer.py` deliberately does not import `schemas`).
- **Cross-reference the user policy** (CLAUDE.md): "Always prioritize improving existing code rather than duplicating logic." Every duplication finding must name a specific consolidation site.
**Output**: `/tmp/audit/auralis/tech-debt/dim_3.md`

### Dimension 4: Magic Numbers & Hardcoded Constants
**Entry points**: `auralis/core/`, `auralis/dsp/`, `auralis-web/backend/`, `auralis-web/frontend/src/`
**Checklist**:
- Bare audio constants inline (sample rates, FFT/window sizes, hop lengths, crossfade durations, chunk sizes/intervals) that should live in the config layer — `auralis/core/config/` (UnifiedConfig) for engine parameters, `auralis-web/backend/core/chunk_boundaries.py` for chunk geometry, `auralis-web/backend/core/env_config.py` for env-tunable backend integers. A value defined in more than one of these is itself a finding.
- Chunk boundaries already have a single source of truth in `auralis-web/backend/core/chunk_boundaries.py` (`CHUNK_DURATION` 15.0 / `CHUNK_INTERVAL` 10.0 / `OVERLAP_DURATION` 5.0 / `CONTEXT_DURATION` 5.0) — flag any literal that bypasses it, and any chunk count computed as `ceil(duration / CHUNK_DURATION)` instead of the overlap-aware `content_chunk_count()`.
- Backend timeouts / TTLs / queue sizes / frame-byte budgets hardcoded inline (should be named module constants).
- Frontend: hardcoded hex/rgb colors that bypass `auralis-web/frontend/src/design-system/` tokens (overlaps `/audit-frontend` Dim 5 — report under whichever you run; dedup at merge).
- **Don't flag**: protocol/spec magic — WAV/audio-format header bytes, PCM bit depths (16/24), standard sample rates used as documented enum values, HTTP status codes. These are spec, not arbitrary tunables.
**Output**: `/tmp/audit/auralis/tech-debt/dim_4.md`

### Dimension 5: Stub & Placeholder Implementations
**Entry points**: `auralis/`, `auralis-web/backend/`, `auralis-web/frontend/src/`
**Checklist**:
- Every `raise NotImplementedError` / `pass`-only body / bare `...` ellipsis body / `return None # TODO` — is the call site reachable from a shipped route, the player pipeline, or a UI action? (Reachable → promote to MEDIUM per the table.)
- Functions returning empty `[]` / `{}` / `0.0` with a "stub" / "placeholder" / "real impl later" comment.
- Routes returning hardcoded/mock data instead of real engine/DB output.
- Frontend components rendering placeholder/"Coming soon" content wired into a shipped route.
- Abstract methods or Protocol stubs with no concrete implementation that any code path needs.
**Output**: `/tmp/audit/auralis/tech-debt/dim_5.md`

### Dimension 6: Test Hygiene
**Entry points**: `tests/`, `auralis-web/frontend/src/test/` and co-located `*.test.ts(x)` / `*_test.py` / `test_*.py`
**Checklist**:
- Every `@pytest.mark.skip` / `skipif` / `xfail` and frontend `it.skip` / `describe.skip` / `it.todo`: is there a referenced issue, and is it still open? A skip guarding a closed CRITICAL/HIGH regression test → MEDIUM.
- Smoke-only assertions (`assert result is not None` / `expect(x).toBeTruthy()` and nothing else) where the returned value should be asserted.
- Commented-out assertions inside otherwise-passing tests.
- Tests that print rather than assert (`print(...)` / `console.log(...)` with no follow-up assertion).
- Over-mocking: `vi.*` / `unittest.mock` mocks so broad the test no longer exercises real behavior (cross-reference the global auto-mocks in `auralis-web/frontend/src/test/`).
- Cross-reference "must not regress" baselines named in other `audit-*.md` skills — confirm each named regression test still exists and is not skipped.
- Note the frontend vitest baseline (empty since #6076, so any failing spec is new, not pre-existing) — a failure is a regression, not debt; report only skip/xfail rot and assertion-quality issues.
**Output**: `/tmp/audit/auralis/tech-debt/dim_6.md`

### Dimension 7: Stale Documentation & Comments
**Entry points**: `docs/`, `CLAUDE.md`, `README.md`, `auralis-web/backend/WEBSOCKET_API.md`, `docs/development/TESTING_GUIDELINES.md`, `.claude/commands/audit-*.md`, doc comments / docstrings in source
**Checklist**:
- Start from the `_audit-validate.sh` output captured in Phase 1 — every STALE line is a trivial-effort Dim 7 finding (backticked path that no longer resolves).
- **Version drift**: `auralis/version.py` is the single source of truth. Flag any other file (notably `pyproject.toml`, `README.md`, docs) quoting a different version string.
- CLAUDE.md "Codebase Map" and `_audit-common.md` "Project Layout" counts (router/repo/analysis-file/test totals) — recompute from the live tree and flag any mismatch instead of trusting the documented number.
- Docstrings / comments referencing renamed or deleted symbols (grep the named symbol; if it has no definition, the doc is stale).
- README / docs command examples that no longer work (changed flags, moved entry points; cross-check against the verified facts — e.g. entry point is `launch-auralis-web.py`).
- `auralis-web/backend/WEBSOCKET_API.md` message-shape descriptions that no longer match `auralis-web/backend/schemas/` or the emitted payloads (cross-reference `/sync-contracts`).
- **Convention**: backticked path refs in `audit-*.md` claim "this path exists now". Forward-looking or deleted refs must NOT use backticks (the validate gate enforces this).
**Output**: `/tmp/audit/auralis/tech-debt/dim_7.md`

### Dimension 8: Backwards-Compat Cruft & "No Variants" Violations
**Entry points**: `auralis/`, `auralis-web/backend/`, `auralis-web/frontend/src/`
**Checklist**:
- **No-Variants principle** (CLAUDE.md): flag `*_v2`, `*Enhanced`, `*Advanced`, `*New`, `*Old`, `*Legacy` duplicate modules/classes/components that should have been refactored in place. (Distinguish genuine domain names like `enhanced_audio_player.py` — the real player module, class `AudioPlayer` — from copy-of-X variants; verify by checking whether both the base and the variant are live. `Streamlined*` (`StreamlinedCacheManager`, `StreamlinedCacheWorker`), `UnifiedConfig` and `unified_loader` are the sole implementations whose bases are gone — CLAUDE.md Principle 3 records that they keep their names (#5829, `a2b11e2d`); do not flag them.)
- `_unused` / `_`-renamed parameters or fields that survived a refactor — CLAUDE.md says delete, don't rename to `_var`.
- `# removed:` / `// removed:` breadcrumb comments — delete completely, no breadcrumbs.
- `@deprecated` / `warnings.warn(DeprecationWarning)` items with no remaining consumers — delete instead of deprecate (Auralis is desktop-only with no external API consumers; see CLAUDE.md / memory).
- Re-exports of deleted/renamed symbols kept "for compatibility" — rot, since there are no external consumers.
- Compatibility shims for old DB schema versions already migrated past (cross-reference `auralis/library/` migrations; route correctness to `/audit-engine`).
**Output**: `/tmp/audit/auralis/tech-debt/dim_8.md`

### Dimension 9: File / Function / Module Complexity
**Entry points**: `auralis/`, `auralis-web/backend/`, `auralis-web/frontend/src/`
**Checklist**:
- The project rule is **< 300 lines per module** (CLAUDE.md Principles; frontend components explicitly < 300). List offenders:
  ```bash
  find auralis auralis-web/backend -name '*.py' -exec wc -l {} + | awk '$1>300 && $2!="total"' | sort -rn | head -40
  find auralis-web/frontend/src \( -name '*.ts' -o -name '*.tsx' \) -exec wc -l {} + | awk '$1>300 && $2!="total"' | sort -rn | head -40
  ```
  Do NOT hardcode the offender list in this skill — re-run each audit (membership drifts). For each oversized file propose a split **axis** (by responsibility / submodule), not by line count alone.
- Every god-file/oversized-module split issue this dimension files must carry an explicit acceptance criterion: **close only when the target file is verified under 300 LOC; otherwise re-scope and keep it open** (#4673). `fix-issue.md`'s Phase 7 **LOC** completeness check enforces this at close time — the criterion working, not a hypothetical: four issues (#4245, #4249, #4250, #4254) were closed in 2026-07 while their targets stayed 2.3-2.7x over the limit, were reopened once this criterion was adopted, and were then properly re-fixed and re-closed on 2026-08-21/22/26 — three genuinely under 300 LOC at close, one (#4250, `processing_engine.py`) deliberately re-scoped and closed at 365 LOC after a documented diminishing-returns call on a 6th extraction pass, and since brought under 300.
- Closed split targets are held by a ratchet: `loc-ceilings.json` lists each with the line count it may not exceed, and `scripts/check_loc_ratchet.py` (a `backend-tests.yml` step, #5830 `7c75b75c`) fails CI when one grows past it. Ceilings are written at each file's own closed size, not the blanket 299 (#6268, `238bde1e`). A listed file regrowing is already a CI failure, not a Dim 9 finding. What *is* a finding: a file whose split issue was closed but which is missing from `loc-ceilings.json`, or a ceiling above the file's current size (`python scripts/check_loc_ratchet.py --list`; `--update` lowers them). The one allowed exception is a not-yet-split offender held above 300 at its exact current size until its own split lands.
- Functions / methods > 100 LOC — propose extraction.
- Deeply nested conditionals (depth > 4): zero in `auralis/` and `auralis-web/backend/` since #5839 (`0ba655c5`), pinned by `tests/regression/test_control_flow_nesting_5839.py`. A failure there is the finding (regression of #5839); don't re-census Python by hand. It regressed once: `591cf2b72` (#5968) took `upload_files` in `auralis-web/backend/routers/files_upload.py` to depth 5 and the guard failed on master until `53ce32a2a` flattened it, so the guard is the check, not an assumption. The frontend is not covered by that guard.
- React components with too many `useState`/`useEffect` hooks (a sign the component is doing several jobs) — propose a custom-hook extraction.
- `__init__.py` / `index.ts` with > 20 re-exports (the module is doing two jobs).
**Output**: `/tmp/audit/auralis/tech-debt/dim_9.md`

### Dimension 10: Audit-Finding Rot
**Entry points**: `.claude/commands/audit-*.md` and `_audit-*.md`, `.claude/agents/*.md`, `docs/audits/`, `.claude/issues/`
**Checklist**:
- Run `.claude/commands/_audit-validate.sh` (done in Phase 1) — any STALE refs it reports are auto-eligible Dim 10 findings (effort: trivial). For symbol-anchor refs it can't verify (e.g. *some_module.py::function_name*), spot-check the symbol still exists.
- Issue references in skill and agent files whose issue is CLOSED but whose prose still says it is pending ("tracked in #N", "until #N lands", "open issue #N"). Extract every `#NNNN` from `.claude/commands/*.md` and `.claude/agents/*.md`, batch-check state with one `gh issue list --state all` dump, and read the sentence around each CLOSED one. A closed number cited as provenance ("deleted in #4565") is fine.
- Audit reports in `docs/audits/` older than 90 days whose CRITICAL/HIGH findings are not all triaged (open or closed) on GitHub.
- Skill files that reference dimension counts ("all 9 dimensions") that no longer match the current list — including THIS file (keep "all 10" honest).
- **Do NOT** flag `.claude/issues/<N>/ISSUE.md` state drift — those are immutable snapshots of the issue as filed; GitHub is authoritative for current state.
**Output**: `/tmp/audit/auralis/tech-debt/dim_10.md`

## Phase 3: Merge

1. Read all `/tmp/audit/auralis/tech-debt/dim_*.md` files.
2. Combine into `docs/audits/AUDIT_TECH_DEBT_<TODAY>.md` (YYYY-MM-DD) with structure:
   - **Executive Summary** — total findings by severity + delta vs `/tmp/audit/auralis/tech-debt/baseline.txt`.
   - **Baseline Snapshot** — the counts captured in Phase 1, so the next audit can diff direction.
   - **Top 10 Quick Wins** — trivial/small effort with immediate readability or build-time payoff.
   - **Top 5 Medium Investments** — file/function splits, duplication consolidations.
   - **Findings** — grouped by severity (HIGH → MEDIUM → LOW), then by dimension.
   - **Deferred** — findings gated on in-progress work; note the gating item.
3. Remove cross-dimension duplicates (e.g. a TODO inside a dead function reports under Dim 2, not also Dim 1; a hardcoded color reports under Dim 4 or `/audit-frontend` Dim 5, not both).
4. Do NOT create GitHub issues during the audit.

## Phase 4: Cleanup

1. `rm -rf /tmp/audit/auralis/tech-debt`
2. Inform the user the report is ready.
3. Suggest: `/audit-publish docs/audits/AUDIT_TECH_DEBT_<TODAY>.md`

## Labels

This audit publishes findings under the `tech-debt` label (registered in `_audit-common.md` Domain Labels), in addition to the standard severity label and the relevant domain label (`audio-integrity`, `backend`, `frontend`, `library`, `dsp`, …) and a type label (usually `maintenance`). `/audit-publish` applies them when it processes the report.
