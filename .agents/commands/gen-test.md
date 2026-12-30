---
description: "Generate regression and unit tests following established project patterns"
argument-hint: "[<file-path> | <issue-#> | <commit-hash>]"
---

# Test Generation

Generate regression and unit tests following established project patterns.

**Input**: `$ARGUMENTS` = file path, issue number, commit hash, or empty (uncommitted changes)

## Step 1: Determine Target

Parse `$ARGUMENTS`:

- **File path** (e.g. `auralis/core/simple_mastering.py`): Generate tests for that file
- **Issue number** (e.g. `2613`): Generate regression test for the fix via `gh issue view`
- **Commit hash** (e.g. `abc1234`): Generate tests for changes in that commit via `git show --stat`
- **Empty**: Generate tests for uncommitted changes via `git diff --name-only`

## Step 2: Study Existing Tests

Before writing ANY test, study 2-3 existing tests in the target directory to match style:

```bash
# Find existing tests for the target module
find tests/ -name "*.py" -path "*<module_name>*" | head -5
```

Read the found test files and note:
- Import patterns and fixtures used — import (and `patch()`) each symbol from the module that defines it, not a re-export: #5775 and #5827 removed the re-exports and compat shims that kept old test import paths alive, and the #5831–#5841 splits moved code into sibling modules and mixins, so a path copied from an older test can fail at collection or patch the wrong name
- Assertion style (pytest asserts, parametrize, etc.)
- Mock patterns (unittest.mock, monkeypatch, etc.)
- Marker usage (`@pytest.mark.regression`, domain markers from `pytest.ini`; `--strict-markers` is on, so an unregistered marker is a collection error, and a test that needs the developer's personal library carries the `local_library` marker, skipped unless `AURALIS_LOCAL_LIBRARY_TESTS=1`, not an ambient path-sniffing skip, #6242; a test under `tests/performance`, `tests/load_stress` or `tests/stress` is auto-marked `slow` and runs only in the nightly job, #6708)
- Setup/teardown patterns

## Step 3: Generate Tests

### Python Tests (pytest)

Follow `docs/development/TESTING_GUIDELINES.md`:

- **Test invariants, not implementation**: Assert WHAT should be true, not HOW it's computed
- **Markers**: Use `@pytest.mark.regression` for regression tests + domain markers from `pytest.ini`
- **Naming**: `test_<function_name>_<scenario>` or `test_<issue_number>_<description>`
- **Structure**: Arrange/Act/Assert pattern
- **Isolation**: Each test must be independent — no shared mutable state between tests

#### DSP Tests MUST assert all 4:

```python
# 1. Sample count preserved
assert len(output) == len(input), "Sample count changed"

# 2. Dtype preserved
assert output.dtype == input.dtype, f"Dtype changed: {input.dtype} -> {output.dtype}"

# 3. Finite values (no NaN/Inf)
assert np.all(np.isfinite(output)), "Output contains NaN or Inf"

# 4. Clipping range
assert np.all(output >= -1.0) and np.all(output <= 1.0), "Output exceeds [-1.0, 1.0]"
```

#### DB/Repository Tests MUST cover:

- Repository method returns correct data
- Fixtures: `session_factory` (and `repository_factory` / `track_repository` built on it) opens a fresh, *versioned* schema via `MigrationManager.initialize_fresh_database()` but does not enforce foreign keys, so a test that depends on FK behaviour or on a `LibraryDatabase` over the same file uses `library_database`. Use a tmp-file DB, never `LibraryDatabase(':memory:')`; give an inserted `Artist` a `normalized_name`, or `TrackRepository.add()` rolls back and returns None
- Missing record handling (returns None, not crash)
- Concurrent access safety (if applicable)

#### Regression Tests:

- MUST fail if the fix is reverted — test the exact condition that caused the bug
- Reference the issue number in test name and docstring
- Include the minimal reproduction case from the issue
- Assert the specific value or behaviour, never only `is not None`, `assert True` or `len(x) >= 0`, and never leave a `test_*` with no assertion: `scripts/check_weak_assertions.py` (default and `--zero` modes, run in `backend-tests.yml`) fails on new offenders, and a baseline only shrinks (#5154, #5807, #6237). A test named for a rejection (`invalid`, `negative`...) asserts the one status it expects, not a `status_code in [...]` set that admits a 2xx — fixed in 11928d501 (#6499); a hard runtime dependency is imported, not wrapped in an `importorskip`/skip guard that cannot fire (#6655)
- Do not pin behaviour by reading source text (`inspect.getsource`, grep of a module) or by asserting on a `Mock` you configured yourself; call the real code (#6244, #6238)

### Frontend Tests (Vitest)

- Use `render`/`screen` from `@/test/test-utils`
- Use `vi.fn()` for mocks, `vi.spyOn()` for spying
- Use `userEvent` for user interactions, not `fireEvent`
- Test component behavior, not implementation details
- Include loading, error, and empty states
- Assert a specific value, not presence (`toBeDefined` / `toBeTruthy` / `not.toBeNull`) and never leave an `it` with no assertion: `pnpm run test:weak` (`auralis-web/frontend/scripts/check-weak-tests.mjs`, a `frontend-test.yml` step; it also scans `*.spec.tsx` and `it.each` bodies, #6472) fails on new offenders (#5682), including an assertion inside an `if` with no `else`: query with `getBy*` and assert unconditionally (#6659)
- A REST call the spec makes needs an MSW handler (`src/test/mocks/handlers.ts` carries defaults for the common endpoints); `setup.ts` fails the test in `afterEach` on an `/api` request nothing answers (#5681)

```typescript
import { render, screen } from '@/test/test-utils';
import { vi, describe, it, expect } from 'vitest';
```

## Step 4: Place Test Files

- Python: Place in the corresponding `tests/` subdirectory matching the source structure
- Frontend: Co-locate with component or place in `src/test/` if cross-cutting

## Step 5: Verify

Run the generated tests to confirm they pass:

```bash
# Python
python -m pytest <test-file> -vv -s 2>&1 | tail -40

# Frontend
cd auralis-web/frontend && pnpm run test:memory -- <test-file> 2>&1 | tail -40
```

If generating a regression test, also verify it WOULD fail without the fix:
- Read the fix commit/diff
- Mentally trace: if the fix were reverted, would this test catch it?
- If not, revise the test to be more specific

## Output

- Generated test file(s) with file paths
- Pass/fail verification results
- For regression tests: confirmation that the test targets the exact fix condition
