"""ParallelEQ boosts short buffers without turning into a broadband gain (#6120, #6880).

The three boosts extract a band and add ``band * (gain - 1)`` back. A buffer
shorter than ``sosfiltfilt``'s pad used to drop the boost entirely (zeros band,
#6120 rejected the earlier passthrough fallback because it became a broadband
gain). #6880 pads the buffer to ``padlen + 1`` before extraction and trims the
result, so the shelf/bandpass still applies on the short final chunk.
"""

import numpy as np
import pytest

from auralis.core.dsp.parallel_eq import ParallelEQUtilities as EQ
from auralis.dsp.utils.conversion import db_to_amplitude

SR = 44100
BOOST_DB = 6.0
BOOST_GAIN = db_to_amplitude(BOOST_DB)


def _audio(n: int, dtype=np.float32) -> np.ndarray:
    return (0.3 * np.random.default_rng(n).standard_normal((2, n))).astype(dtype)


# order-2 low/high shelves are one section (padlen 9); the bandpass has two (padlen 15).
SHELF_TOO_SHORT = [1, 2, 5, 9]
BANDPASS_TOO_SHORT = [1, 2, 5, 9, 12, 15]


@pytest.mark.parametrize("n", SHELF_TOO_SHORT)
def test_low_shelf_applies_dc_gain_to_a_too_short_buffer(n):
    audio = np.full((2, n), 0.2, dtype=np.float32)
    out = EQ.apply_low_shelf_boost(audio, boost_db=BOOST_DB, freq_hz=120.0, sample_rate=SR)

    assert out.shape == audio.shape and out.dtype == audio.dtype
    np.testing.assert_allclose(out, audio * BOOST_GAIN, rtol=1e-4, atol=1e-6)


@pytest.mark.parametrize("n", SHELF_TOO_SHORT)
def test_high_shelf_does_not_become_a_broadband_gain_on_a_short_buffer(n):
    audio = _audio(n)
    out = EQ.apply_high_shelf_boost(audio, boost_db=BOOST_DB, freq_hz=8000.0, sample_rate=SR)

    assert out.shape == audio.shape and out.dtype == audio.dtype
    assert np.isfinite(out).all()
    if n == 1:
        # A single sample is a constant with no high band to extract.
        np.testing.assert_array_equal(out, audio)
    else:
        assert not np.array_equal(out, audio)
        # #6120's failure mode: whole-signal passthrough as the "band" would
        # multiply everything by +6 dB instead of boosting only the high band.
        assert not np.allclose(out, audio * BOOST_GAIN, rtol=1e-4)


@pytest.mark.parametrize("n", BANDPASS_TOO_SHORT)
def test_bandpass_preserves_shape_and_avoids_broadband_gain(n):
    audio = _audio(n)
    out = EQ.apply_bandpass_boost(
        audio, boost_db=BOOST_DB, low_hz=200.0, high_hz=2000.0, sample_rate=SR
    )

    assert out.shape == audio.shape and out.dtype == audio.dtype
    assert np.isfinite(out).all()
    if n == 1:
        # A single sample is a constant with no band to extract.
        np.testing.assert_array_equal(out, audio)
    else:
        assert not np.array_equal(out, audio)
        assert not np.allclose(out, audio * BOOST_GAIN, rtol=1e-4)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_dtype_and_shape_survive_a_short_buffer(dtype):
    audio = _audio(5, dtype)
    out = EQ.apply_low_shelf_boost(audio, boost_db=6.0, freq_hz=120.0, sample_rate=SR)
    assert out.dtype == audio.dtype and out.shape == audio.shape


def test_a_long_enough_buffer_still_boosts():
    """The fix must not turn the stage off: a real buffer still gets its band."""
    t = np.arange(SR) / SR
    audio = np.stack([0.2 * np.sin(2 * np.pi * 60 * t)] * 2).astype(np.float32)

    out = EQ.apply_low_shelf_boost(audio, boost_db=6.0, freq_hz=120.0, sample_rate=SR)

    assert np.max(np.abs(out)) > np.max(np.abs(audio)) * 1.5
