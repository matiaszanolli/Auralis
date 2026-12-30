# -*- coding: utf-8 -*-

"""
Regression tests for NumPy tempo estimation (#5168).

The analysis path must estimate BPM without attempting an import of the
nonexistent Rust integration module. Check the source as well as the result
because a swallowed import error would leave the estimated BPM unchanged.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import importlib
import inspect

import numpy as np
import pytest

from auralis.dsp.utils import spectral
from auralis.dsp.utils.spectral import tempo_estimate

SAMPLE_RATE = 44100


def _click_track(bpm: float, seconds: float = 5.0, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Percussive clicks at a known BPM — an unambiguous onset train."""
    n = int(sample_rate * seconds)
    audio = np.zeros(n, dtype=np.float64)
    period = int(sample_rate * 60.0 / bpm)
    for start in range(0, n, period):
        length = min(2000, n - start)
        envelope = np.exp(-np.linspace(0.0, 20.0, length))
        tone = np.sin(2.0 * np.pi * 1000.0 * np.arange(length) / sample_rate)
        audio[start:start + length] += envelope * tone
    return audio


def test_module_does_not_reference_the_phantom_rust_import() -> None:
    """The import path that never existed must not reappear in executable code.

    Asserted against the source rather than by importing, because the original
    defect was precisely that the failed import was invisible at runtime.
    """
    source = inspect.getsource(spectral)
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith(('import ', 'from ')):
            assert 'rust_integration' not in stripped, (
                f"#5168: dead import is back: {stripped!r}"
            )


def test_optimization_rust_integration_really_does_not_exist() -> None:
    """Pin the fact the fix rests on, so a future module of that name is noticed."""
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module('auralis.optimization.rust_integration')


@pytest.mark.parametrize('bpm', [90.0, 120.0, 140.0])
def test_tempo_estimate_recovers_a_known_bpm(bpm: float) -> None:
    """A 15% tolerance covers observed click-track errors of 5–9% while
    catching half-tempo, double-tempo and constant estimates.
    """
    estimated = tempo_estimate(_click_track(bpm, seconds=20.0), SAMPLE_RATE)
    assert estimated == pytest.approx(bpm, rel=0.15), (
        f"tempo_estimate returned {estimated:.2f} for a {bpm} BPM click track"
    )


def test_tempo_estimate_accepts_stereo() -> None:
    """Identical left and right channels should yield the mono estimate."""
    mono = _click_track(120.0)
    stereo = np.column_stack([mono, mono])
    assert tempo_estimate(stereo, SAMPLE_RATE) == pytest.approx(tempo_estimate(mono, SAMPLE_RATE))
