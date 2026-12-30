"""Sub-bass control keeps its shelf gain on a short chunk (#6880).

The parallel low-shelf used to return an empty band for buffers shorter than
``sosfiltfilt``'s pad, so the sub-bass cut dropped out abruptly at a short
final chunk. Padding the extraction buffer to ``padlen + 1`` gives the short
chunk the same shelf response as a full-length chunk.
"""

import numpy as np
import pytest

from auralis.core.mastering_config import SimpleMasteringConfig
from auralis.core.stages import sub_bass_control
from auralis.dsp.utils.conversion import db_to_amplitude

SR = 44100


@pytest.mark.parametrize("n", [1, 2, 5, 9, 15])
def test_short_chunk_gets_the_same_sub_bass_shelf_gain_as_a_long_chunk(n):
    cfg = SimpleMasteringConfig()
    audio = np.full((2, n), 0.2, dtype=np.float32)

    # sub_bass_pct=0.24 drives the shelf cut (SUB_TOL_HIGH=0.13) without
    # activating the rumble HP (ramp starts at 0.25).
    out, info = sub_bass_control.apply(audio, 0.24, 1.0, SR, False, cfg)

    assert info is not None
    assert info["hp_applied"] is False
    assert out.shape == audio.shape and out.dtype == audio.dtype
    expected_gain = db_to_amplitude(info["reduction_db"])
    np.testing.assert_allclose(out, audio * expected_gain, rtol=1e-4, atol=1e-6)


def test_short_chunk_keeps_its_shape_dtype_and_finiteness():
    cfg = SimpleMasteringConfig()
    audio = (0.2 * np.random.default_rng(6880).standard_normal((2, 5))).astype(np.float32)

    out, info = sub_bass_control.apply(audio, 0.24, 1.0, SR, False, cfg)

    assert info is not None
    assert out.shape == audio.shape
    assert out.dtype == audio.dtype
    assert np.isfinite(out).all()
