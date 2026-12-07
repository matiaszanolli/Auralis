"""Regression tests: no 0.5 dB dead-band in chunk loudness normalization (#5578)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The per-chunk path applied the LUFS correction only when
`abs(adjustment) > 0.5` — a 0.49 dB error applied nothing, 0.51 dB applied in
full, so near-target material got an unprincipled ±0.5 dB level and adjacent
chunks straddling the threshold got 0.5 dB steps. The correction is now
ramped through `smooth_gate` (#4860's continuous-parameter rule).
"""

import numpy as np
import pytest

from auralis.core.processing.continuous_dsp_ops import ContinuousDSPOpsMixin
from auralis.dsp.utils.adaptive import calculate_loudness_units


def _tone(dbfs: float, seconds: float = 3.0, sr: int = 44100) -> np.ndarray:
    t = np.arange(int(sr * seconds)) / sr
    amp = 10 ** (dbfs / 20)
    return np.column_stack([amp * np.sin(2 * np.pi * 997 * t)] * 2).astype(np.float32)


class _Cfg:
    internal_sample_rate = 44100


@pytest.fixture
def ops() -> ContinuousDSPOpsMixin:
    # _chunk_loudness_gain_db only reads self.config.internal_sample_rate.
    ops = ContinuousDSPOpsMixin.__new__(ContinuousDSPOpsMixin)
    ops.config = _Cfg()
    return ops


class TestChunkLoudnessGainRamp:
    def test_049_and_051_gain_within_0_1_db(self, ops):
        """Adjustments of 0.49 and 0.51 dB must produce nearly the same
        gain — the old hard gate made them differ by ~0.5 dB."""
        audio = _tone(-20.0)
        current = calculate_loudness_units(audio, 44100)

        gain_049 = ops._chunk_loudness_gain_db(audio, current + 0.49)
        gain_051 = ops._chunk_loudness_gain_db(audio, current + 0.51)

        assert 0.0 < gain_049 < gain_051
        assert gain_051 - gain_049 < 0.1

    def test_correction_ramps_continuously_to_zero(self, ops):
        audio = _tone(-20.0)
        current = calculate_loudness_units(audio, 44100)

        gains = [
            ops._chunk_loudness_gain_db(audio, current + error)
            for error in (0.0, 0.05, 0.2, 0.4)
        ]

        assert gains[0] == 0.0
        assert gains == sorted(gains)
        assert all(gain < error for gain, error in zip(gains[1:], (0.05, 0.2, 0.4)))

    def test_silence_needs_no_gain(self, ops):
        silence = np.zeros((44100, 2), dtype=np.float32)

        assert ops._chunk_loudness_gain_db(silence, -10.0) == 0.0

    def test_large_adjustment_still_applies_in_full(self, ops):
        """The ramp must not soften real corrections: a 6 dB error still
        gives 6 dB."""
        audio = _tone(-26.0)
        current = calculate_loudness_units(audio, 44100)

        assert ops._chunk_loudness_gain_db(audio, current + 6.0) == pytest.approx(6.0)
