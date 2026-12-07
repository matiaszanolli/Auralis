"""Regression coverage for the runtime compressor surface (#4917)."""

import inspect

import pytest

from auralis.dsp.dynamics import AdaptiveCompressor


@pytest.mark.regression
def test_compressor_has_no_inert_detection_mode_parameter() -> None:
    """Do not reintroduce a caller-selected mode unless it changes DSP behavior."""
    assert (
        "detection_mode" not in inspect.signature(AdaptiveCompressor.process).parameters
    )
