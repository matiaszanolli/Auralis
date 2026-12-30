#!/usr/bin/env python3
"""
Recompute the structural counts quoted in CLAUDE.md and
.claude/commands/_audit-common.md (analysis file count, registered routers,
test files, test functions, docs topic dirs, library repository count)
directly from the live tree.

CLAUDE.md and _audit-common.md each hand-maintain their own copy of these
numbers, which drift apart whenever one is edited without the other (#4982).
Run this before touching either file's counts and paste the printed values
into both — it is the single source of truth for what the numbers *should*
be, the same role sync_version.py plays for the version string.

The repository count additionally gets an active check (not just a printed
value to paste in): `.claude/agents/*.md` is scanned for "N repositor(y|ies)"
references and any that diverge from the live count are flagged, since that
directory drifted silently for weeks after #4997 deleted a repository (#5044).

The test-function/test-file count (the fastest-moving numbers here — they
change on nearly every commit that touches tests/) gets the same kind of
active check via `--check-docs`: it re-parses the "~N test functions (M
files)" line out of CLAUDE.md and _audit-common.md and WARNS (never fails)
when either has drifted past a tolerance. This line drifted three times in a
row (#4685, #4982, #5045) despite two prior manual fixes, because nothing
re-checked it on a cadence; `.claude/commands/_audit-validate.sh` calls this
mode on every run so a stale count gets surfaced without gating anything.

The layout counts — registered routers, the auralis/analysis/ file count and
the tests/ subdirectory count — are the opposite trade-off (#6250): they move
only on a module split or a new suite, and every one of them has gone stale
(#4401, #5815, #6250) precisely because nothing asserted them. `--check-docs`
therefore re-parses every "N registered routers" / "largest module, N files"
/ "across N subdirs" statement in CLAUDE.md and _audit-common.md and EXITS
NON-ZERO on any mismatch, which turns the drift into a gate failure at the
next docs/CI run instead of a re-audit six weeks later.

Usage:
    python scripts/check_doc_counts.py               # print live counts + repo-count check
    python scripts/check_doc_counts.py --check-docs   # WARN on stale test counts;
                                                      # FAIL on stale layout counts
"""

import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# How far the doc-quoted "~N test functions (M files)" line may drift from
# the live tree before --check-docs warns. Loose on purpose: these are the
# fastest-moving counts in the file (every commit that adds/removes a test
# changes them), so a tight threshold would warn on nearly every commit and
# train people to ignore the warning. 10% catches the kind of week-plus
# staleness that kept recurring (#4685, #4982, #5045), not routine drift.
TEST_COUNT_DRIFT_TOLERANCE = 0.10

TEST_COUNT_LINE_RE = re.compile(r"~?([\d,]+)\s+test functions\s+\(([\d,]+)\s+files\)")

DOCS_WITH_TEST_COUNTS = ["CLAUDE.md", ".claude/commands/_audit-common.md"]

# Layout counts that must match the live tree EXACTLY: every match of these
# patterns in the two hand-maintained count copies is compared against the
# live value and a mismatch fails --check-docs (#6250). Two spellings per
# count because the docs phrase them differently ("largest module, N files"
# in CLAUDE.md's map, "Analysis: <dir> N files;" in _audit-common.md's table).
_STRUCTURAL_COUNT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(\d+)\s+registered routers"), "routers"),
    (re.compile(r"largest module,\s*(\d+)\s+files"), "analysis files"),
    (re.compile(r"Analysis:\s+\S+\s+(\d+)\s+files;"), "analysis files"),
    (re.compile(r"across (\d+)(?: tracked)? subdirs"), "tests subdirs"),
]


def count_files(pattern: str, root: str) -> int:
    return len(list((PROJECT_ROOT / root).rglob(pattern)))


def count_registered_routers() -> int:
    routes_file = PROJECT_ROOT / "auralis-web/backend/config/routes.py"
    content = routes_file.read_text()
    return len(re.findall(r"app\.include_router\(", content))


def count_test_functions() -> int:
    result = subprocess.run(
        ["grep", "-rn", "def test_", str(PROJECT_ROOT / "tests"), "--include=*.py"],
        capture_output=True, text=True, check=False,
    )
    return len(result.stdout.splitlines())


def count_test_files() -> int:
    tests_dir = PROJECT_ROOT / "tests"
    names = {p for p in tests_dir.rglob("test_*.py")} | {p for p in tests_dir.rglob("*_test.py")}
    return len(names)


def count_tests_subdirs() -> int:
    """Live tests/ subdirectory count (the docs' "across N subdirs")."""
    tests_dir = PROJECT_ROOT / "tests"
    return len([p for p in tests_dir.iterdir() if p.is_dir() and p.name != "__pycache__"])


def count_docs_topic_dirs() -> int:
    """docs/ subdirectories that hold tracked files.

    Counted from git, not the disk, so a directory left behind with only
    gitignored files in it (e.g. a local *_SUMMARY.md) does not count.
    """
    result = subprocess.run(
        ["git", "-C", str(PROJECT_ROOT), "ls-files", "docs"],
        capture_output=True, text=True, check=True,
    )
    return len({
        parts[1] for parts in (line.split("/") for line in result.stdout.splitlines())
        if len(parts) > 2
    })


def count_repositories() -> int:
    """Live library repository count.

    `*_repository.py` naturally excludes `base.py`/`factory.py`/`__init__.py`
    and the mixin/split-helper files (`track_repository_lifecycle.py`,
    `playlist_crud_mixin.py`, `fingerprint_shared.py`, ...) that implement
    pieces of a repository but aren't one themselves (#5044).
    """
    repo_dir = PROJECT_ROOT / "auralis/library/repositories"
    return len(list(repo_dir.glob("*_repository.py")))


# "13 repositories" and the shorthand "13 repos" both count; the shorthand is how
# CLAUDE.md's Codebase Map and _audit-common.md's layout table write it, and a
# regex that only knew the long form let both go stale unnoticed (#5813).
_REPO_COUNT_PATTERN = re.compile(r"(\d+)\s+repo(?:s|sitor(?:y|ies))\b")


def _repo_count_doc_paths() -> list[Path]:
    return (
        sorted((PROJECT_ROOT / ".claude/agents").glob("*.md"))
        + sorted((PROJECT_ROOT / ".claude/commands").glob("*.md"))
        + [PROJECT_ROOT / "CLAUDE.md"]
        + sorted((PROJECT_ROOT / "docs/architecture").glob("*.md"))
    )


def check_stale_repository_counts(live_count: int) -> list[str]:
    """Flag docs whose stated repository count has drifted from the live tree.

    Covers `.claude/agents/*.md`, `.claude/commands/*.md`, `CLAUDE.md` and
    `docs/architecture/*.md` (#5044 — #4997 deleted a repository and six
    references across three skill/agent files went stale for weeks with nothing
    to catch it; #5813 — #5526 then did it again, and the CLAUDE.md copy was
    outside this scan)."""
    warnings = []
    for path in _repo_count_doc_paths():
        content = path.read_text()
        for match in _REPO_COUNT_PATTERN.finditer(content):
            stated = int(match.group(1))
            if stated != live_count:
                line_no = content.count("\n", 0, match.start()) + 1
                warnings.append(
                    f"{path.relative_to(PROJECT_ROOT)}:{line_no} says "
                    f"{stated} repositories, live count is {live_count}"
                )
    return warnings


# "schema v21", "currently v18": a stated DB schema version. The docs now point at
# __db_schema_version__ instead of quoting a number (#5815 — CLAUDE.md said v21,
# module-map.md v18, overview.md v16 and _audit-common.md "through v017_to_v018"
# against a live v22), but a number that creeps back in is caught here.
_SCHEMA_VERSION_PATTERN = re.compile(r"(?:schema\s+v|currently\s+v)(\d+)\b", re.IGNORECASE)

# Fingerprint algorithm version patterns
_ALGORITHM_VERSION_PATTERN = re.compile(r"fingerprint\s+algorithm\s+(\d+)", re.IGNORECASE)


def live_schema_version() -> int:
    source = (PROJECT_ROOT / "auralis/__version__.py").read_text()
    match = re.search(r"^__db_schema_version__\s*=\s*(\d+)", source, re.MULTILINE)
    assert match, "auralis/__version__.py no longer defines __db_schema_version__"
    return int(match.group(1))


def live_algorithm_version() -> int:
    source = (PROJECT_ROOT / "auralis/__version__.py").read_text()
    match = re.search(r"^FINGERPRINT_ALGORITHM_VERSION\s*=\s*(\d+)", source, re.MULTILINE)
    assert match, "auralis/__version__.py no longer defines FINGERPRINT_ALGORITHM_VERSION"
    return int(match.group(1))


def check_stale_schema_versions(live_version: int) -> list[str]:
    """Flag docs that quote a DB schema version other than the live one."""
    warnings = []
    for path in _repo_count_doc_paths():
        content = path.read_text()
        for match in _SCHEMA_VERSION_PATTERN.finditer(content):
            stated = int(match.group(1))
            if stated != live_version:
                line_no = content.count("\n", 0, match.start()) + 1
                warnings.append(
                    f"{path.relative_to(PROJECT_ROOT)}:{line_no} says schema "
                    f"v{stated}, live is v{live_version}"
                )
    return warnings


def check_stale_algorithm_versions(live_version: int) -> list[str]:
    """Flag docs that quote a fingerprint algorithm version other than the live one."""
    warnings = []
    # Check CHANGELOG.md and RELEASE_NOTES_1_5_1.md
    for path_str in ["docs/releases/CHANGELOG.md", "docs/releases/RELEASE_NOTES_1_5_1.md"]:
        path = PROJECT_ROOT / path_str
        if not path.exists():
            continue
        content = path.read_text()
        for match in _ALGORITHM_VERSION_PATTERN.finditer(content):
            stated = int(match.group(1))
            if stated != live_version:
                line_no = content.count("\n", 0, match.start()) + 1
                warnings.append(
                    f"{path.relative_to(PROJECT_ROOT)}:{line_no} says fingerprint algorithm "
                    f"v{stated}, live is v{live_version}"
                )
    return warnings


def check_stale_test_counts(live_files: int, live_functions: int) -> list[str]:
    """WARN (never fail) when CLAUDE.md / _audit-common.md's "~N test
    functions (M files)" line has drifted from the live tree beyond
    TEST_COUNT_DRIFT_TOLERANCE. This exact line drifted three times in a row
    (#4685, #4982, #5045) because nothing re-checked it between manual
    fixes — this is that re-check, wired into _audit-validate.sh."""
    warnings = []
    for doc in DOCS_WITH_TEST_COUNTS:
        path = PROJECT_ROOT / doc
        if not path.exists():
            continue
        match = TEST_COUNT_LINE_RE.search(path.read_text())
        if not match:
            warnings.append(f"{doc}: no \"~N test functions (M files)\" line found to check")
            continue
        stated_functions = int(match.group(1).replace(",", ""))
        stated_files = int(match.group(2).replace(",", ""))
        for label, stated, live in (
            ("test functions", stated_functions, live_functions),
            ("test files", stated_files, live_files),
        ):
            if live == 0:
                continue
            drift = abs(live - stated) / live
            if drift > TEST_COUNT_DRIFT_TOLERANCE:
                warnings.append(
                    f"{doc}: says {stated} {label}, live is {live} "
                    f"({drift:.0%} drift, tolerance {TEST_COUNT_DRIFT_TOLERANCE:.0%})"
                )
    return warnings


def check_stale_structural_counts(live_counts: dict[str, int]) -> list[str]:
    """Flag every stated layout count that diverges from the live tree.

    Unlike the test counts above, these are expected to be exact: they
    describe repository layout, change only on a module split, and each one
    has rotted at least once while nothing asserted it (#4401, #5815, #6250).
    `--check-docs` turns the returned problems into a non-zero exit."""
    problems = []
    for doc in DOCS_WITH_TEST_COUNTS:
        path = PROJECT_ROOT / doc
        if not path.exists():
            continue
        content = path.read_text()
        for pattern, label in _STRUCTURAL_COUNT_PATTERNS:
            for match in pattern.finditer(content):
                stated = int(match.group(1))
                live = live_counts[label]
                if stated != live:
                    line_no = content.count("\n", 0, match.start()) + 1
                    problems.append(
                        f"{path.relative_to(PROJECT_ROOT)}:{line_no} says "
                        f"{stated} {label}, live count is {live}"
                    )
    return problems


def main() -> None:
    check_docs = "--check-docs" in sys.argv[1:]

    repo_count = count_repositories()
    test_files = count_test_files()
    test_functions = count_test_functions()
    counts = {
        "auralis/analysis/ .py files": count_files("*.py", "auralis/analysis"),
        "Registered routers": count_registered_routers(),
        "Test files": test_files,
        "Test functions": test_functions,
        "docs/ topic dirs": count_docs_topic_dirs(),
        "Library repositories": repo_count,
        "DB schema version": live_schema_version(),
        "Fingerprint algorithm version": live_algorithm_version(),
    }
    width = max(len(k) for k in counts)
    print("Live structural counts — paste into CLAUDE.md and _audit-common.md:\n")
    for label, value in counts.items():
        print(f"  {label:<{width}} {value}")

    stale_repos = check_stale_repository_counts(repo_count)
    if stale_repos:
        print("\nStale repository-count references (.claude/{agents,commands}, CLAUDE.md, docs/architecture):\n")
        for warning in stale_repos:
            print(f"  {warning}")
    else:
        print("\nRepository-count references are all current.")

    stale_schema = check_stale_schema_versions(live_schema_version())
    if stale_schema:
        print("\nStale DB schema-version references:\n")
        for warning in stale_schema:
            print(f"  {warning}")
    else:
        print("\nDB schema-version references are all current.")

    if check_docs:
        stale_tests = check_stale_test_counts(test_files, test_functions)
        if stale_tests:
            print("\nWARN: stale test-count references (non-blocking):\n")
            for warning in stale_tests:
                print(f"  WARN: {warning}")
        else:
            print("\nTest-count references in CLAUDE.md/_audit-common.md are current.")

        live_layout = {
            "routers": counts["Registered routers"],
            "analysis files": counts["auralis/analysis/ .py files"],
            "tests subdirs": count_tests_subdirs(),
        }
        stale_layout = check_stale_structural_counts(live_layout)
        if stale_layout:
            print("\nFAIL: stale layout-count references (must match the live tree exactly):\n")
            for problem in stale_layout:
                print(f"  {problem}")
            sys.exit(1)
        print("Layout-count references (routers / analysis files / tests subdirs) are exact.")

    # The test-count WARN above never fails (--check-docs is WARN-level for
    # fast-moving counts, the #5045 contract); only the exact-match layout
    # counts in #6250's check exit non-zero.


if __name__ == "__main__":
    main()
