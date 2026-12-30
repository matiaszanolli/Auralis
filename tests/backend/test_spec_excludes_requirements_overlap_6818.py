"""
Regression test for #6818: no `requirements.txt` import name may appear in the
PyInstaller spec's `excludes` list.

Pillow became a hard runtime dependency for thumbnails (#4447) and the artwork
decompression-bomb guard (#6153), but the spec still excluded it, so the
packaged backend has no PIL and every thumbnail request raises ImportError.

The spec's `excludes` is a Python list of quoted module names; we parse it
directly from source (no PyInstaller import needed) and assert that none of
the import names derived from requirements.txt appears in it.
"""

import re
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).parent.parent.parent / "auralis-web" / "backend"
sys.path.insert(0, str(BACKEND_DIR))

SPEC_PATH = BACKEND_DIR / "auralis-backend.spec"
REQUIREMENTS_PATH = BACKEND_DIR / "requirements.txt"


def _spec_excludes() -> set[str]:
    """Parse the quoted module names from the spec's ``excludes = [...]`` list."""
    source = SPEC_PATH.read_text()
    m = re.search(r"excludes\s*=\s*\[(.*?)\]", source, re.DOTALL)
    assert m is not None, "spec has no excludes = [...] list"
    body = m.group(1)
    return set(re.findall(r"'([^']+)'", body))


def _requirements_import_names() -> set[str]:
    """Derive import names from requirements.txt lines like ``pillow==13.0.0``."""
    names = set()
    for line in REQUIREMENTS_PATH.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        pkg = re.split(r"[=<>\[\];]", line)[0].strip().lower()
        names.add(pkg)
    # Package → import-name overrides where the import name differs.
    overrides = {"pillow": "PIL"}
    for pkg in list(names):
        names.add(overrides.get(pkg, pkg))
    return names


def test_no_requirements_import_in_spec_excludes():
    excludes = _spec_excludes()
    required = _requirements_import_names()
    overlap = excludes & required
    assert not overlap, (
        f"requirements.txt import names still excluded from the PyInstaller spec: "
        f"{sorted(overlap)}. Remove them from excludes in {SPEC_PATH}."
    )


def test_pillow_not_in_spec_excludes():
    """Pillow is a runtime dependency; its exclusion breaks thumbnails (#6818)."""
    excludes = _spec_excludes()
    assert "PIL" not in excludes, "'PIL' must not be excluded from the spec"
    assert "Pillow" not in excludes, "'Pillow' must not be excluded from the spec"
