#!/usr/bin/env python3
"""Fail on idioms the production tree has deliberately retired.

Two conventions regrew after a manual sweep, each time because nothing gated
them:

* ``from __future__ import annotations`` (#5411, back in #6814). Python 3.14
  defers annotation evaluation natively (PEP 649), so the import is redundant
  and PEP 749 schedules it for deprecation.
* ``np.hanning`` / ``np.hamming`` / ``np.blackman`` (#5416, back in #6815).
  The project builds windows with ``scipy.signal.windows`` so one library owns
  the window convention. NumPy does not deprecate these; the rule is
  consistency, not removal.

Checked roots are production code only: auralis/, auralis-web/backend/ and
vendor/. Tests, scripts and root files are out of scope (#5411 left them out).

Usage:
    python scripts/check_deprecated_idioms.py [--root REPO_ROOT]
"""

import argparse
import re
import sys
from pathlib import Path

SCAN_ROOTS = ("auralis", "auralis-web/backend", "vendor")

FUTURE_ANNOTATIONS = re.compile(r"^from __future__ import annotations\b", re.MULTILINE)
NUMPY_WINDOW = re.compile(r"\bnp\.(hanning|hamming|blackman)\b")
# Deleted-name comments and docstrings may still mention the NumPy names.
COMMENT_LINE = re.compile(r"^\s*#")


def check_source(rel: str, text: str) -> list[str]:
    """Return one message per violation in ``text``."""
    problems = []
    match = FUTURE_ANNOTATIONS.search(text)
    if match:
        line = text.count("\n", 0, match.start()) + 1
        problems.append(
            f"{rel}:{line}: 'from __future__ import annotations' is redundant on "
            "Python 3.14 (PEP 649/749); delete it"
        )
    for number, line in enumerate(text.splitlines(), start=1):
        if COMMENT_LINE.match(line):
            continue
        hit = NUMPY_WINDOW.search(line)
        if hit:
            problems.append(
                f"{rel}:{number}: np.{hit.group(1)} — build windows with "
                "scipy.signal.windows (the project convention)"
            )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    root = parser.parse_args().root

    problems: list[str] = []
    for scan_root in SCAN_ROOTS:
        base = root / scan_root
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            rel = path.relative_to(root).as_posix()
            if "/target/" in rel or "/.venv/" in rel:
                continue
            problems.extend(check_source(rel, path.read_text(encoding="utf-8", errors="replace")))

    for problem in problems:
        print(problem)
    if problems:
        print(f"\n{len(problems)} retired idiom(s) found.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
