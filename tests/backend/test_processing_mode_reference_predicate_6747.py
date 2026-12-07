"""
One definition of which processing modes read a reference file (#6747).

The submit-time check, the write of ``reference_path`` and the read of it once
spelled the mode list separately, and disagreeing failed every reference job
(#4735).
"""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from auralis.core.config.settings import (
    DEFAULT_PROCESSING_MODE,
    PROCESSING_MODES,
    REFERENCE_MODES,
    mode_uses_reference,
)
from core import job_lifecycle
from core.processing_engine import ProcessingEngine
from routers.processing_models import ProcessingSettings


def test_predicate_per_mode():
    assert {mode: mode_uses_reference(mode) for mode in PROCESSING_MODES} == {
        "adaptive": False,
        "reference": True,
        "hybrid": True,
    }
    assert set(REFERENCE_MODES) <= set(PROCESSING_MODES)
    assert DEFAULT_PROCESSING_MODE in PROCESSING_MODES


@pytest.mark.parametrize("mode", PROCESSING_MODES)
def test_request_model_agrees_with_the_predicate(mode):
    assert ProcessingSettings(mode=mode).requires_reference is mode_uses_reference(mode)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", PROCESSING_MODES)
async def test_reference_path_is_stored_only_for_reference_modes(mode, tmp_path):
    engine = ProcessingEngine()
    with patch.object(job_lifecycle, "persist"):
        job = await engine.create_job(
            input_path=str(tmp_path / "in.wav"),
            settings={},
            mode=mode,
            reference_path=str(tmp_path / "ref.wav"),
        )

    expected = str(tmp_path / "ref.wav") if mode_uses_reference(mode) else None
    assert job.settings.get("reference_path") == expected
