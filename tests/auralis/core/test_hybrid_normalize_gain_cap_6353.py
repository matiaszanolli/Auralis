"""Regression tests for #6353: hybrid mode peak-normalises with unbounded gain.

HybridMode._apply_hybrid_processing used to call ``normalize(blended_audio, 0.9886)``
with no gain cap and no silence floor, so a dither-only or noise-floor file was
lifted to about -0.3 dBFS regardless of input level. The fix caps gain at
``MAX_NORMALIZATION_GAIN_DB`` (24 dB) so a -126 dBFS input cannot be boosted
to -0.3 dBFS (+125 dB of gain).

Coverage:
- Near-silent (-86 dBFS) noise is not amplified beyond input peak + MAX_NORMALIZATION_GAIN_DB.
- Normal-level audio still peaks at the -0.1 dB target (0.9886).
"""

import numpy as np
import pytest

from auralis.core.config import UnifiedConfig
from auralis.core.processing.hybrid_mode import HybridMode
from auralis.dsp.utils.adaptive import MAX_NORMALIZATION_GAIN_DB
from auralis.dsp.utils.conversion import amplitude_to_db, db_to_amplitude


class _MockAdaptiveProcessor:
    """Stand-in that passes audio through unchanged, isolating the normalize step."""

    def process(self, audio, eq_processor):
        return audio


def _make_hybrid_mode():
    return HybridMode(UnifiedConfig(), _MockAdaptiveProcessor())


def _make_noise(duration_seconds: float, peak_db: float, seed: int = 42) -> np.ndarray:
    """Generate Gaussian noise with a controlled peak level."""
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(int(44100 * duration_seconds))
    noise = noise / np.max(np.abs(noise)) * db_to_amplitude(peak_db)
    return noise.astype(np.float32)


class TestHybridModePeakNormalization:
    """Regression coverage for #6353."""

    def test_near_silent_audio_not_amplified_to_full_scale(self):
        """-86 dBFS noise must not be boosted to -0.3 dBFS (~+125 dB gain)."""
        mode = _make_hybrid_mode()
        noise = _make_noise(3.0, -86.0)
        reference = np.zeros_like(noise)

        result = mode._apply_hybrid_processing(noise, reference, None)

        input_peak = float(np.max(np.abs(noise)))
        output_peak = float(np.max(np.abs(result)))

        max_allowed = input_peak * db_to_amplitude(MAX_NORMALIZATION_GAIN_DB)
        assert output_peak <= max_allowed + 1e-6, (
            f"Output peak {amplitude_to_db(output_peak):.1f} dBFS exceeds "
            f"input peak {amplitude_to_db(input_peak):.1f} dBFS "
            f"+ {MAX_NORMALIZATION_GAIN_DB} dB cap "
            f"(max allowed {amplitude_to_db(max_allowed):.1f} dBFS)"
        )

    def test_normal_level_audio_keeps_target_peak(self):
        """Normal-level audio should still peak at ~0.9886 (-0.1 dBFS)."""
        mode = _make_hybrid_mode()
        audio = (np.sin(2 * np.pi * 440 * np.arange(44100) / 44100) * 0.5).astype(np.float32)
        reference = np.zeros_like(audio)

        result = mode._apply_hybrid_processing(audio, reference, None)

        output_peak = float(np.max(np.abs(result)))
        assert abs(output_peak - 0.9886) < 0.01, (
            f"Expected peak ~0.9886 (-0.1 dBFS), got {output_peak:.4f}"
        )

    def test_silence_returns_unchanged(self):
        """Exact silence (peak == 0) must be returned unchanged (no divide-by-zero)."""
        mode = _make_hybrid_mode()
        silence = np.zeros(44100, dtype=np.float32)
        reference = np.zeros_like(silence)

        result = mode._apply_hybrid_processing(silence, reference, None)

        assert np.array_equal(result, silence)


class TestHybridModeNormalizationBoundary:
    """Boundary tests around the MAX_NORMALIZATION_GAIN_DB cap."""

    def test_gain_capped_at_max_normalization_gain_db(self):
        """Input at -30 dBFS would need +30 dB to reach -0.1 dBFS, but is capped at 24 dB."""
        mode = _make_hybrid_mode()
        audio = _make_noise(1.0, -30.0)
        reference = np.zeros_like(audio)

        result = mode._apply_hybrid_processing(audio, reference, None)

        input_peak = float(np.max(np.abs(audio)))
        output_peak = float(np.max(np.abs(result)))

        # The blend step (reference_matched * (1 - s) + adaptive * s) reduces
        # amplitude before normalization, so output <= input * max_gain.
        expected_peak = input_peak * db_to_amplitude(MAX_NORMALIZATION_GAIN_DB)
        assert output_peak <= expected_peak + 1e-6, (
            f"Output peak {amplitude_to_db(output_peak):.1f} dBFS exceeds "
            f"input peak {amplitude_to_db(input_peak):.1f} dBFS "
            f"+ {MAX_NORMALIZATION_GAIN_DB} dB cap "
            f"(max allowed {amplitude_to_db(expected_peak):.1f} dBFS)"
        )