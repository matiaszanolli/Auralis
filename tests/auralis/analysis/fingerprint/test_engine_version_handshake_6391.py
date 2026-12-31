"""The compiled Rust engine must match the Python algorithm version (#6391)."""

import re
import sys
import types
from pathlib import Path

from auralis.__version__ import FINGERPRINT_ALGORITHM_VERSION
from auralis.analysis.fingerprint import rust_fingerprint

REPO_ROOT = Path(__file__).resolve().parents[4]


def test_missing_engine_reports_import_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "auralis_dsp", None)

    error = rust_fingerprint.fingerprint_engine_error()

    assert error is not None
    assert "auralis_dsp" in error


def test_matching_engine_version_reports_ready(monkeypatch):
    fake = types.SimpleNamespace(ALGORITHM_VERSION=FINGERPRINT_ALGORITHM_VERSION)
    monkeypatch.setitem(sys.modules, "auralis_dsp", fake)

    assert rust_fingerprint.fingerprint_engine_error() is None


def test_mismatched_engine_version_is_reported(monkeypatch):
    fake = types.SimpleNamespace(ALGORITHM_VERSION=FINGERPRINT_ALGORITHM_VERSION + 1)
    monkeypatch.setitem(sys.modules, "auralis_dsp", fake)

    error = rust_fingerprint.fingerprint_engine_error()

    assert error is not None
    assert "does not match" in error


def test_missing_version_export_is_reported(monkeypatch):
    monkeypatch.setitem(sys.modules, "auralis_dsp", types.SimpleNamespace())

    error = rust_fingerprint.fingerprint_engine_error()

    assert error is not None
    assert "ALGORITHM_VERSION" in error


def test_rust_constant_matches_python_algorithm_version():
    lib_rs = (REPO_ROOT / "vendor" / "auralis-dsp" / "src" / "lib.rs").read_text()
    match = re.search(r"pub const ALGORITHM_VERSION: u32 = (\d+);", lib_rs)

    assert match is not None, "Rust crate must declare ALGORITHM_VERSION"
    assert int(match.group(1)) == FINGERPRINT_ALGORITHM_VERSION
