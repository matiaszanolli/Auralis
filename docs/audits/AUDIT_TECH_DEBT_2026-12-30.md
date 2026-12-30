# Technical debt review · 2026-12-30

## Executive summary

At `c3bc74239`, ten new low-severity maintenance findings remain after deduplication. There are no new medium or high findings in this review. The first actions are to correct the WebSocket example, synchronize generated instructions and remove conflicting queue guidance. The current source passes the path, module-size, breadcrumb, Python nesting, weak-assertion and unused-import checks. The separate command mirror check failed.

The review used 6,642 GitHub issues through #6922, including 826 labeled tech-debt. All ten dimensions ran inline. The scans covered Python, TypeScript, Rust, tests and project instructions, with selected candidates traced to callers. Historical audit reports were excluded by the suite. Issue snapshots and Git history supplied provenance, so old-report triage and historical trend comparisons remain unverified.

## Baseline snapshot

The command-defined snapshot at the start of this review is the comparison point. This report changes no product code. There is no measured historical delta. Relative to the expected clean mirror, one generated skill is stale. One of the three genuine source markers points to a closed issue.

```text
markers, genuine (src):      3
markers, raw (pre-filter):   6
markers, genuine (tests/):   0
prose deferrals (non-test):  9
NotImplementedError:        0
type: ignore (py):          51
@ts-ignore/@ts-expect-error (non-test): 0
@ts-ignore/@ts-expect-error (raw):      41
'any' non-test (ts):         0
'any' raw incl. tests (ts):  535
skipped tests (py):         0
conditional skips (py):     16
skipped tests (ts):         0
py files >300 LOC:          0
ts/tsx files >300 LOC:      77
allow(dead_code) (rust):    0
sample_rate default (44.1k): 16
```

Raw counts include tests and prose. The source marker scan includes frontend specs and excludes Python tests. The non-test TypeScript directive metric has a known filtering limitation (#6807). All 77 frontend files over 300 lines are under test paths, nine over 800 (#6805). No production file split is proposed on length alone. The Python AST scan found 46 product functions over 100 lines. A Babel AST scan counted 78 TypeScript functions or methods over 100 lines, including callbacks and theme builders (#6804). These are screening counts, not separate findings.

The structural validator checked 4,043 references and 665 Markdown links with zero stale paths. It found 72 analysis files, 12 repositories, 20 routers, 1,118 Python test files and 8,707 test functions. Both version.py and pyproject.toml say 1.5.1. The command and agent metadata scan identified 682 distinct issue references. No confirmed false claim that an issue remains open survived review of candidate wording.

## Top 10 quick wins

These are actions within the findings below. They do not add to the finding count.

1. Remove the obsolete queue array in the WebSocket example (TD-06).
2. Add directions for recovering queue contents on connect (TD-06).
3. Regenerate the stale audit-common wrapper (TD-10).
4. Correct both repository counts in the Codex library brief (TD-10).
5. Drop the repository tally in the dependency comment (TD-10).
6. Separate the deferred shelf policy from closed measurement work (TD-01).
7. Drop MediaCardVariant (TD-03).
8. Drop MediaMetadata (TD-03).
9. Replace duplicate queue action signatures with interface inheritance (TD-04).
10. Lock down empty-input semantics and remove the redundant result builder (TD-02).

## Top 5 medium investments

1. Carry NormalStreamPlan through normal streaming (TD-07).
2. Share the window and spacer calculations for track tables (TD-05).
3. Extract playlist relocation inside the existing transaction (TD-08).
4. Split router registration by family (TD-09).
5. Add command-mirror validation alongside documentation checks and cover the agent inventory (TD-10 follow-up).

## Findings · Low severity

### TD-01 · The flat shelf deferral cites a closed issue

- **Severity** LOW
- **Dimension** Stale markers
- **Location** `auralis/core/processing/parameter_generator_eq.py:77-85`
- **Status** NEW
- **Age** b39797900 · 2026-11-23
- **Effort** trivial
- **Description** The only marker pointing to a closed issue asks for a gain law once the air measurement changes. The law still sets high_shelf_gain to zero.
- **Evidence** #6721 is closed. Its local acceptance notes include re-enabling that gain. The v18 comment in `auralis/__version__.py:153` describes the measurement change, while `.claude/commands/audit-engine.md:79` calls gain derivation follow-up work.
- **Impact** A maintainer cannot tell which open task owns the intentionally deferred gain.
- **Siblings** The other two source markers cite open issues #5098 and #5484. No Python test marker survived the filter.
- **Related** #6599 covered earlier untracked wording. See ENG-6-01 for measurement correctness.
- **Suggested fix** Document the present flat-gain policy and point further work at an active task once triaged. Do not enable a shelf on the strength of the version comment.

### TD-02 · Dynamic range has a second, unused result builder

- **Severity** LOW
- **Dimension** Dead code
- **Location** `auralis/analysis/dynamic_range.py:32-47,85-116`
- **Status** NEW
- **Age** ce8938554 · 2026-12-29
- **Effort** small
- **Description** The private _empty_result method duplicates the output field list without a caller.
- **Evidence** The source and test symbol sweep found only its definition. The analysis entry point proceeds directly to channel iteration. The regular result and helper both spell out the twelve keys.
- **Impact** Adding a metric requires deciding whether the unused representation is part of the contract.
- **Siblings** Individual peak and RMS helpers already handle zero samples.
- **Related** #6885 introduced channel averaging.
- **Suggested fix** Pin the intended empty-input contract in a test first. Keep one result builder and remove the unused method if no explicit empty branch is necessary.

### TD-03 · MediaCard exposes two unused types

- **Severity** LOW
- **Dimension** Dead code
- **Location** `auralis-web/frontend/src/components/shared/MediaCard/MediaCard.types.ts:11,41-80`
- **Status** NEW
- **Age** 4f1030c58 · 2025-12-27
- **Effort** trivial
- **Description** MediaCardVariant and MediaMetadata remain exported without consumers.
- **Evidence** A tracked-code symbol search returned only these declarations. The actual discriminated union is MediaCardProps with variant literals on each branch.
- **Impact** A new card mode might update a type that has no effect on the component.
- **Siblings** TrackMediaCardProps and AlbumMediaCardProps are part of the live union and must remain.
- **Related** #6419 separately covers unused queue selectors.
- **Suggested fix** Remove both unused declarations. Derive a variant from MediaCardProps if a consumer later needs it.

### TD-04 · Queue action signatures give conflicting reorder instructions

- **Severity** LOW
- **Dimension** Logic duplication
- **Location** `auralis-web/frontend/src/hooks/player/queueMutationTypes.ts:12-41`, `auralis-web/frontend/src/hooks/player/usePlaybackQueue.ts:76-126,168-181`
- **Status** NEW
- **Age** 8e7eb193c · 2026-10-22 introduced the separate action interface. The older ID wording dates to e79f39436 · 2025-12-01.
- **Effort** small
- **Description** PlaybackQueueActions repeats the mutation interface even though the hook simply spreads the mutations into the returned object.
- **Evidence** One comment calls newOrder a list of track IDs. QueueMutations calls it an index permutation and useQueueEditMutations.ts:108-126 indexes the previous queue with each element.
- **Impact** Both signatures are number arrays, so the type checker cannot flag the contradictory instructions.
- **Siblings** Both declarations also repeat loading, error and clearError.
- **Related** #5840 split the mutation types.
- **Suggested fix** Extend QueueMutations from PlaybackQueueActions and keep only the read-side fields on the latter. Test with nonconsecutive track IDs.

### TD-05 · Two virtualized track tables repeat the same calculations

- **Severity** LOW
- **Dimension** Logic duplication
- **Location** `auralis-web/frontend/src/components/library/Views/TracksTab.tsx:42-61,77-82`, `auralis-web/frontend/src/components/library/Items/tables/AlbumTrackTable.tsx:112-130,144-149`
- **Status** NEW
- **Age** 0f3a91c53 · 2026-12-29 added the second instance.
- **Effort** medium
- **Description** Both tables own the scroll lookup, first-row measurement, size estimate, virtual range, slice and spacer calculations.
- **Evidence** Both update rowHeight only when the measured difference reaches one pixel, calculate firstIndex and lastIndex from the window and derive two spacer heights by multiplying the omitted row counts by rowHeight.
- **Impact** Windowing fixes require two edits and two independent boundary checks.
- **Siblings** #6751 covers CSS grids with a different layout algorithm. These two render table rows.
- **Related** FE-09 covers the initial full mount. Coordinate that change with this extraction.
- **Suggested fix** Move window calculation and measurement into one hook alongside useGridVirtualizer. Keep table cells and headers in each caller. Exercise empty, first and final windows with a shared test.

### TD-06 · The WebSocket example still includes the entire queue

- **Severity** LOW
- **Dimension** Stale documentation
- **Location** `auralis-web/backend/WEBSOCKET_API.md:219-230`
- **Status** NEW
- **Age** 31783f60a · 2026-12-29 changed the wire payload after the example was written.
- **Effort** trivial
- **Description** The player_state example promises queue entries on each update.
- **Evidence** Both `core/state_manager.py:194-200` and `ws_handlers/connection.py:169` serialize with queue excluded. The typed player payload at `websocket/outbound/player.py:32-43` contains the index and size only.
- **Impact** A reader following this example would wait for content the frame does not carry.
- **Siblings** The queue_changed contract in the same document at line 247 already explains when tracks are present.
- **Related** #5960 reduced broadcast size. #6781 concerns album metadata, a separate field.
- **Suggested fix** Remove the array from the example. Point clients at the queue endpoint for initial contents and queue_changed for subsequent snapshots.

### TD-07 · Normal streaming unpacks the same plan across three interfaces

- **Severity** LOW
- **Dimension** File and function complexity
- **Location** `auralis-web/backend/core/stream_normal.py:139-168,194-207`, `auralis-web/backend/core/stream_normal_chunks.py:56-81,164-201`
- **Status** NEW
- **Age** eac5ec87a · 2026-08-25
- **Effort** medium
- **Description** The 209-line stream function unpacks NormalStreamPlan into locals, passes them separately to the pump and repeats them in the flavour constructor.
- **Evidence** The plan in `core/chunk_boundaries.py:159-175` already groups the start, count, interval, trim and duration. The pump forwards those same values together.
- **Impact** Each new geometry field requires changes to several signatures and callers.
- **Siblings** Keep the shared chunk pump independent of normal-stream details.
- **Related** #5032 extracted the plan.
- **Suggested fix** Carry the immutable plan to the normal flavour and extract the start-frame builder. Preserve seek and trim tests. Verify both modules stay under 300 lines before closing.

### TD-08 · Playlist insertion combines repositioning and insertion policy

- **Severity** LOW
- **Dimension** File and function complexity
- **Location** `auralis/library/repositories/playlist_membership_mixin.py:66-215`
- **Status** NEW
- **Age** 86f44a397 · 2026-08-22 for the method in this mixin
- **Effort** medium
- **Description** The 150-line add_track handles existence, idempotence, removal, gap closure, two insertion policies and transaction management.
- **Evidence** Lines 122–148 remove and compact an existing position. Lines 158–201 choose between append with readback and clamped insertion with a shift.
- **Impact** Position changes require reasoning across several branches with different assumptions about current length.
- **Siblings** add_tracks already shares the next-position insertion helper.
- **Related** #5573 and #6562 protect position and transaction semantics.
- **Suggested fix** Extract existing-row relocation and explicit-slot insertion into helpers receiving the active session. Leave commit and rollback with add_track. Keep the file under 300 lines and verify idempotent append and both move directions.

### TD-09 · One startup function wires twenty routers

- **Severity** LOW
- **Dimension** File and function complexity
- **Location** `auralis-web/backend/config/routes.py:44-281`
- **Status** NEW
- **Age** a8687a0cd · 2025-12-05 introduced setup_routers.
- **Effort** medium
- **Description** A 238-line function mixes feature flags and component lookup with registration of mandatory routes and fallback handling for optional families.
- **Evidence** Optional processing setup handles import failures near lines 73–88. Library, tracks and scan register directly at lines 168–190. The similarity family repeats optional registration near the end.
- **Impact** Reviewing a startup change requires checking unrelated exception boundaries and route ordering.
- **Siblings** The structural counter in `scripts/check_doc_counts.py:79-82` reads this file directly.
- **Related** Preserve the documented 20-router inventory and optional startup behavior.
- **Suggested fix** Extract family-level registration functions in this file, retaining explicit include_router calls and order. Test optional dependencies present and absent. Verify the file remains below 300 lines before closing.

### TD-10 · The generated audit skill and repository inventory disagree with the live tree

- **Severity** LOW
- **Dimension** Audit-finding rot
- **Location** `.agents/skills/audit-common/SKILL.md:29`, `.codex/agents/library-specialist.toml:4,59`, `pyproject.toml:81`
- **Status** NEW
- **Age** de9e8980f · 2026-12-30 updated the authoritative layout. The repository counts date to e4353a53c · 2026-07-25 and 9f6e243a1 · 2026-08-14.
- **Effort** small
- **Description** The generated skill still names 71 analysis files. The Codex library brief and dependency comment claim 14 repositories.
- **Evidence** The live counter found 72 files and 12 repositories. The source brief and common command agree. Running `bash scripts/sync_agent_commands.sh --check` exited 1 naming exactly the audit-common wrapper.
- **Impact** Different agent entry points start with different inventories despite a green documentation count check.
- **Siblings** `scripts/check_doc_counts.py:139-145` excludes the TOML and generated copies.
- **Related** #5044 and #5813 addressed other count sources.
- **Suggested fix** Regenerate the command mirror, remove the incidental count from the dependency comment and align the Codex agent with the library specialist source. Verify both the mirror and the count gate.

## Deferred and cross-referenced observations

- No additional magic-number finding after filtering protocol values, examples and existing issues. Chunk geometry has named constants. Sixteen default-rate matches are a drift indicator. The air analysis rate and duplicate computation belong to ENG-6-01.

- The Python body scan found 59 pass-only or ellipsis functions including overload and protocol declarations. The concrete AudioFingerprintAnalyzer initializer is empty and its adjacent no-op close chain is tracked in #6793. No new missing operation was demonstrated. Rust source had no todo! or unimplemented! hits.

- The weak-assertion gates passed with 28 sole-presence and 28 zero-assertion Python entries. Sixteen conditional decorators cover platform, tools or fingerprint version. Mandatory failure baselines were empty. FE-11 owns the premature queue test assertion. Existing test hygiene work includes #6767–#6771.

- Compatibility residue confirmed in the queue input alias (#6792) and per-sample gain arguments (#6901). The breadcrumb checker passed. No additional duplicate implementation qualified after excluding domain names and migration compatibility.

- ENG-6-01 owns the Rust air-band input and repeated spectrum calculation in fingerprint_compute.rs:149–160. Resolve input-rate semantics before deciding which spectrum is reusable.
- The cross-check of issue records did not replace a review of older unpublished reports. No claims about their publication status are made.

## Triage ledger (added 2026-12-30)

| Finding | Severity | Validation | Deduplication | GitHub issue |
|---|---|---|---|---|
| TD-01 | LOW | Confirmed | New | [#6950](https://github.com/matiaszanolli/Auralis/issues/6950) |
| TD-02 | LOW | Confirmed | New | [#6951](https://github.com/matiaszanolli/Auralis/issues/6951) |
| TD-03 | LOW | Confirmed | New | [#6952](https://github.com/matiaszanolli/Auralis/issues/6952) |
| TD-04 | LOW | Confirmed | New | [#6953](https://github.com/matiaszanolli/Auralis/issues/6953) |
| TD-05 | LOW | Confirmed | New | [#6954](https://github.com/matiaszanolli/Auralis/issues/6954) |
| TD-06 | LOW | Confirmed | New | [#6955](https://github.com/matiaszanolli/Auralis/issues/6955) |
| TD-07 | LOW | Confirmed | New | [#6956](https://github.com/matiaszanolli/Auralis/issues/6956) |
| TD-08 | LOW | Confirmed | New | [#6957](https://github.com/matiaszanolli/Auralis/issues/6957) |
| TD-09 | LOW | Confirmed | New | [#6958](https://github.com/matiaszanolli/Auralis/issues/6958) |
| TD-10 | LOW | Confirmed | New | [#6959](https://github.com/matiaszanolli/Auralis/issues/6959) |
