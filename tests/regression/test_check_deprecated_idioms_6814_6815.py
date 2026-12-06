"""
Regression test for scripts/check_deprecated_idioms.py (#6814, #6815)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``from __future__ import annotations`` (#5411) and ``np.hanning`` (#5416) each
came back in production after a manual sweep. This pins the gate: both fail it,
the scipy window and a comment mention pass, and the live tree is clean.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "check_deprecated_idioms.py"


def _run(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
    )


def _scratch(tmp_path: Path, body: str, where: str = "auralis") -> subprocess.CompletedProcess[str]:
    (tmp_path / where).mkdir(parents=True, exist_ok=True)
    (tmp_path / where / "scratch.py").write_text(body)
    return _run(tmp_path)


def test_future_annotations_fails_the_gate(tmp_path: Path) -> None:
    result = _scratch(tmp_path, "from __future__ import annotations\n\nX = 1\n")
    assert result.returncode == 1
    assert "scratch.py:1" in result.stdout


def test_future_annotations_in_backend_fails_the_gate(tmp_path: Path) -> None:
    result = _scratch(
        tmp_path, '"""doc"""\n\nfrom __future__ import annotations\n', "auralis-web/backend"
    )
    assert result.returncode == 1
    assert "scratch.py:3" in result.stdout


@pytest.mark.parametrize("name", ["hanning", "hamming", "blackman"])
def test_numpy_window_fails_the_gate(tmp_path: Path, name: str) -> None:
    result = _scratch(tmp_path, f"import numpy as np\nw = np.{name}(8)\n")
    assert result.returncode == 1
    assert f"np.{name}" in result.stdout


def test_scipy_window_and_comment_mention_pass(tmp_path: Path) -> None:
    body = (
        "from scipy.signal.windows import hann\n"
        "# np.hanning is the symmetric window hann() also returns\n"
        "w = hann(8)\n"
    )
    assert _scratch(tmp_path, body).returncode == 0


def test_tests_tree_is_out_of_scope(tmp_path: Path) -> None:
    assert _scratch(tmp_path, "from __future__ import annotations\n", "tests").returncode == 0


def test_live_production_tree_is_clean() -> None:
    result = _run(REPO_ROOT)
    assert result.returncode == 0, result.stdout
