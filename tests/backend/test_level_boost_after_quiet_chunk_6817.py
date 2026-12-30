"""
Regression test for #6817: the level-smoothing ramp must cap the previous
chunk's held gain against the current chunk's headroom, so a boosted quiet
passage followed by a loud one never clips the loud onset.

#6817: peak_safe_gain_db capped only the *new* gain against the *current*
chunk. Both ramp branches then started from `prev_gain`, sized for the previous
(quiet) chunk's headroom. A loud onset in the first 50 ms of the next chunk
got the full quiet-passage boost → hard clip.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from core.level_manager import LevelManager  # noqa: E402
from core.level_peak_guard import PEAK_CEILING  # noqa: E402

SR = 44100
RAMP_LEN = int(round(0.05 * SR))  # GAIN_RAMP_SECONDS * SR


def _chunk(rms_db: float, peak: float = 0.966, seconds: float = 2.0) -> np.ndarray:
    """High-crest chunk: mostly low-level noise with a few samples at `peak`.

    The noise is clipped to `peak` so no sample exceeds the limiter ceiling
    before gain is applied — the test is about the *ramp-applied boost*,
    not about a chunk that already clips on its own.
    """
    n = int(SR * seconds)
    rng = np.random.default_rng(42)
    body = rng.standard_normal((n, 2)).astype(np.float32)
    body *= 10 ** (rms_db / 20) / float(np.sqrt(np.mean(body ** 2)))
    np.clip(body, -peak, peak, out=body)
    body[::SR // 2] = peak
    return body


def test_loud_quiet_loud_sequence_never_clips_at_loud_onset():
    """A quiet (boosted) chunk followed by a loud one must not produce a sample
    above the limiter ceiling in the first 50 ms (#6817)."""
    manager = LevelManager()

    # Chunk 0: loud, establishes baseline (no adjustment).
    loud1 = _chunk(-12.0, peak=0.966)
    manager.smooth_transition(loud1, 0, sample_rate=SR)

    # Chunk 1: quiet, gets boosted. The boost is stored in gain_history.
    quiet = _chunk(-25.0, peak=0.1)  # plenty of headroom
    adjusted_q, gain_db_q, applied_q = manager.smooth_transition(quiet, 1, sample_rate=SR)
    assert applied_q and gain_db_q > 3.0, f"quiet chunk should be boosted: gain={gain_db_q:.2f} dB"

    # Chunk 2: loud again with an onset at the ceiling. The first 50 ms ramps
    # from the previous chunk's held boost (+~13 dB). Without the #6817 fix,
    # the ramp applies the quiet-passage boost to the loud onset → clip.
    loud2 = _chunk(-10.0, peak=0.966)
    adjusted_l, gain_db_l, applied_l = manager.smooth_transition(loud2, 2, sample_rate=SR)

    peak_out = float(np.max(np.abs(adjusted_l)))
    assert peak_out <= PEAK_CEILING + 1e-4, (
        f"loud onset after boosted quiet chunk clipped: peak={peak_out:.4f} "
        f"(ceiling={PEAK_CEILING:.4f})"
    )


def test_loud_quiet_loud_sequence_through_cache_hit_path():
    """Same loud-quiet-loud sequence where the middle (quiet) chunk is a
    cache-hit record-only call; the following loud chunk must still not clip
    (#6817: cache hits and fresh renders behave identically)."""
    manager = LevelManager()

    loud1 = _chunk(-12.0, peak=0.966)
    manager.smooth_transition(loud1, 0, sample_rate=SR)

    # Quiet chunk as cache-hit: recorded (apply_adjustment=False) so its gain
    # is stored in history but the chunk itself is not boosted.
    quiet = _chunk(-25.0, peak=0.1)
    _, _, applied_q = manager.smooth_transition(quiet, 1, apply_adjustment=False, sample_rate=SR)
    assert not applied_q

    # The next loud chunk smoothes against the quiet chunk's RMS and the held
    # gain from the quiet chunk's would-be boost.
    loud2 = _chunk(-10.0, peak=0.966)
    adjusted_l, gain_db_l, applied_l = manager.smooth_transition(loud2, 2, sample_rate=SR)

    peak_out = float(np.max(np.abs(adjusted_l)))
    assert peak_out <= PEAK_CEILING + 1e-4, (
        f"loud onset after cache-hit quiet chunk clipped: peak={peak_out:.4f} "
        f"(ceiling={PEAK_CEILING:.4f})"
    )


def test_ramp_back_to_unity_does_not_clip_loud_chunk():
    """The ramp-back branch (#4352) must also cap prev_gain against the current
    chunk: a held boost followed by a loud chunk must not clip during the
    ramp-down (#6817, both envelope branches)."""
    manager = LevelManager()

    loud1 = _chunk(-12.0, peak=0.966)
    manager.smooth_transition(loud1, 0, sample_rate=SR)

    # Quiet chunk gets boosted (held gain != 0).
    quiet = _chunk(-25.0, peak=0.1)
    adjusted_q, gain_db_q, applied_q = manager.smooth_transition(quiet, 1, sample_rate=SR)
    assert applied_q and gain_db_q > 3.0

    # Chunk 2 is close in RMS to chunk 1's adjusted RMS → no adjustment, but
    # the ramp-back branch fires: ramps from held gain back to unity.
    # Make chunk 2 loud at the ceiling so the held boost would clip it.
    loud2 = _chunk(-10.0, peak=0.966)
    adjusted_l, _, _ = manager.smooth_transition(loud2, 2, sample_rate=SR)

    peak_out = float(np.max(np.abs(adjusted_l)))
    assert peak_out <= PEAK_CEILING + 1e-4, (
        f"ramp-back clipped loud onset: peak={peak_out:.4f} "
        f"(ceiling={PEAK_CEILING:.4f})"
    )
