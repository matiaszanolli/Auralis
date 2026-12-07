"""
``AudioMetrics.rms_to_db`` needs an explicit reference for a single value (#5099)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

It defaults its reference to the max of its own input, which is correct for an
array of per-frame RMS values. For a single value the reference *is* the value,
so the result is identically 0.0 dB.
"""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pytest


from auralis.analysis.fingerprint.metrics.audio_metrics import AudioMetrics

SAMPLE_RATE = 44100


# ---------------------------------------------------------------------------
# The helper itself
# ---------------------------------------------------------------------------

class TestRmsToDbSingleValue:
    def test_explicit_full_scale_reference_gives_real_dbfs(self):
        for amplitude, expected in [(1.0, 0.0), (0.5, -6.02), (0.05, -26.02), (0.001, -60.0)]:
            result = AudioMetrics.rms_to_db(np.array([amplitude]), ref=1.0)[0]
            assert result == pytest.approx(expected, abs=0.01), amplitude

    def test_without_a_reference_a_single_value_is_still_degenerate(self):
        """Documenting the trap, not endorsing it — the default is unchanged.

        Changing the default would silently alter the array-valued callers
        (`spectrum_operations.py`, `dynamic_range.py` x2), which rely on
        normalise-to-loudest and are correct as they stand.
        """
        for amplitude in (0.5, 0.05, 0.001, 0.9):
            assert AudioMetrics.rms_to_db(np.array([amplitude]))[0] == 0.0

    def test_the_degenerate_call_now_warns(self):
        """It used to pass silently, which is how this survived."""
        with patch('auralis.analysis.fingerprint.metrics.audio_metrics.warning') as warn:
            AudioMetrics.rms_to_db(np.array([0.5]))
        warn.assert_called_once()
        assert '5099' in warn.call_args[0][0]

    def test_an_explicit_reference_does_not_warn(self):
        with patch('auralis.analysis.fingerprint.metrics.audio_metrics.warning') as warn:
            AudioMetrics.rms_to_db(np.array([0.5]), ref=1.0)
        warn.assert_not_called()

    def test_array_input_does_not_warn(self):
        """The normalise-to-loudest default is right here and must stay quiet."""
        with patch('auralis.analysis.fingerprint.metrics.audio_metrics.warning') as warn:
            AudioMetrics.rms_to_db(np.array([0.5, 0.25, 1.0]))
        warn.assert_not_called()

    def test_array_normalisation_behaviour_is_unchanged(self):
        result = AudioMetrics.rms_to_db(np.array([0.5, 0.25, 1.0]))
        assert result[2] == pytest.approx(0.0)          # the loudest is the reference
        assert result[0] == pytest.approx(-6.02, abs=0.01)
        assert result[1] == pytest.approx(-12.04, abs=0.01)
