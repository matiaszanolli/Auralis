"""The runtime lock and uv.lock resolve the same Python stack (#6898)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
GUARD = REPO_ROOT / ".github" / "scripts" / "check_lock_matches_manifest.py"


def _guard_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("lock_guard", GUARD)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_repository_locks_and_manifest_agree() -> None:
    guard = _guard_module()

    assert guard.main() == 0


def test_divergent_and_missing_versions_are_reported() -> None:
    guard = _guard_module()

    failures = guard.resolution_differences(
        {"fastapi": "0.170.3", "pydantic": "2.14.4"},
        {"fastapi": "0.141.1", "pydantic": "2.14.4", "httpx": "0.29.0"},
    )

    assert any("fastapi" in failure and "0.141.1" in failure for failure in failures)
    assert any("httpx" in failure and "ABSENT" in failure for failure in failures)
    assert not any("pydantic" in failure for failure in failures)


def test_shipped_backend_manifest_mirrors_root() -> None:
    def requirement_lines(path: Path) -> list[str]:
        lines = []
        for raw in path.read_text().splitlines():
            line = raw.split("#", 1)[0].strip()
            if line and line[0].isalpha():
                lines.append(line)
        return sorted(lines)

    root = requirement_lines(REPO_ROOT / "requirements.txt")
    shipped = requirement_lines(
        REPO_ROOT / "auralis-web" / "backend" / "requirements.txt"
    )

    assert shipped == root


def test_pre_commit_tool_revisions_match_uv_lock() -> None:
    guard = _guard_module()
    locked = guard.uv_lock_pins(guard.UV_LOCK)
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text())
    revisions = {
        hook["id"]: repo["rev"]
        for repo in config["repos"]
        if repo["repo"] != "local"
        for hook in repo["hooks"]
    }

    for tool, prefix in (("black", ""), ("isort", ""), ("mypy", "v"), ("pylint", "v")):
        assert revisions[tool] == prefix + locked[tool], tool
