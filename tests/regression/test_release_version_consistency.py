"""Release metadata must agree with the canonical product version."""

from __future__ import annotations

import importlib
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from auralis import version as product_version
from scripts.validate_release_metadata import validate_release_metadata

compatibility_version_module = importlib.import_module("auralis.__version__")


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_FILES = (
    PROJECT_ROOT / "package.json",
    PROJECT_ROOT / "auralis-web/frontend/package.json",
    PROJECT_ROOT / "desktop/package.json",
)


def test_dependency_free_release_preflight_passes() -> None:
    assert validate_release_metadata(product_version.__version__) == []


def test_dependency_free_release_preflight_rejects_wrong_version() -> None:
    errors = validate_release_metadata("9.9.9")
    assert any("does not match canonical version" in error for error in errors)


def test_all_release_metadata_matches_product_version() -> None:
    expected = product_version.__version__

    # The compatibility mirror in auralis/__version__.py is gone (#6262);
    # only the schema/fingerprint versions live there now.
    assert not hasattr(compatibility_version_module, "__version__")
    assert not hasattr(compatibility_version_module, "__version_info__")
    for package_file in PACKAGE_FILES:
        package = json.loads(package_file.read_text())
        assert package["version"] == expected, package_file

    pyproject = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text())
    assert pyproject["project"]["version"] == expected


def test_version_components_match_semantic_version() -> None:
    match = re.fullmatch(
        r"(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?",
        product_version.__version__,
    )
    assert match is not None

    major, minor, patch, prerelease_type, prerelease_number = match.groups()
    expected_core = (int(major), int(minor), int(patch))
    assert product_version.__version_info__[:3] == expected_core
    assert (
        product_version.VERSION_MAJOR,
        product_version.VERSION_MINOR,
        product_version.VERSION_PATCH,
    ) == expected_core

    expected_prerelease = (
        f"{prerelease_type}.{prerelease_number}" if prerelease_type else ""
    )
    assert product_version.VERSION_PRERELEASE == expected_prerelease


def test_version_sync_from_outside_checkout(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    for source in (
        *PACKAGE_FILES,
        PROJECT_ROOT / "pyproject.toml",
        PROJECT_ROOT / "auralis/version.py",
        PROJECT_ROOT / "auralis/__version__.py",
        PROJECT_ROOT / "sync_version.py",
    ):
        target = checkout / source.relative_to(PROJECT_ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    subprocess.run(
        [sys.executable, "-I", "-S", str(checkout / "sync_version.py"), "9.8.7"],
        cwd=tmp_path,
        check=True,
    )
    for package in PACKAGE_FILES:
        path = checkout / package.relative_to(PROJECT_ROOT)
        assert json.loads(path.read_text())["version"] == "9.8.7"
    assert '__version__ = "9.8.7"' in (checkout / "auralis/version.py").read_text()
    assert (
        tomllib.loads((checkout / "pyproject.toml").read_text())["project"]["version"]
        == "9.8.7"
    )
