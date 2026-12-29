"""
Regression tests for #6353/#6354: EnvelopeFollower must not be poisoned by
Inf/NaN input samples, and AdaptiveCompressor must reset its envelope state
on track change.

A single ``inf`` sample in ``process_buffer`` produces ``inf - inf = nan``,
which poisons ``self.envelope`` and makes every subsequent call return NaN
forever. The fix masks non-finite input to 0 before the dB conversion and
guards the envelope state.
"""

import numpy as np
import pytest

from auralis.dsp.dynamics.compressor import AdaptiveCompressor, CompressorSettings
from auralis.dsp.dynamics.envelope import EnvelopeFollower


def _make_envelope() -> EnvelopeFollower:
    return EnvelopeFollower(sample_rate=44100, attack_ms=5.0, release_ms=50.0)


def _make_compressor() -> AdaptiveCompressor:
    settings = CompressorSettings(
        threshold_db=-20.0,
        ratio=4.0,
        attack_ms=10.0,
        release_ms=100.0,
        knee_db=0.0,
        makeup_gain_db=0.0,
    )
    return AdaptiveCompressor(settings, 44100)


# ---------------------------------------------------------------------------
# Issue #6354: Inf sample permanently poisons the envelope
# ---------------------------------------------------------------------------

def test_envelope_rejects_inf_input_and_recovers():
    """A single Inf sample must not permanently poison the envelope.

    After the Inf frame, a subsequent all-zero buffer must produce finite
    output (not NaN).
    """
    env = _make_envelope()

    # Feed an Inf sample followed by silence.
    noisy = np.array([np.inf, 0.0, 0.0, 0.0], dtype=np.float32)
    env.process_buffer(noisy)

    # Clean buffer after the Inf spike.
    clean = np.zeros(10, dtype=np.float32)
    output = env.process_buffer(clean)

    assert np.all(np.isfinite(output)), f"envelope output contains NaN: {output}"
    assert output[-1] == 0.0, f"envelope should settle to 0, got {output[-1]}"


def test_envelope_rejects_nan_input_and_recovers():
    """A single NaN sample must not permanently poison the envelope."""
    env = _make_envelope()

    noisy = np.array([np.nan, 0.0, 0.0], dtype=np.float32)
    env.process_buffer(noisy)

    clean = np.zeros(10, dtype=np.float32)
    output = env.process_buffer(clean)

    assert np.all(np.isfinite(output)), f"envelope output contains NaN: {output}"


def test_envelope_normal_audio_still_works():
    """Normal audio must still be processed correctly after the guard."""
    env = _make_envelope()

    audio = np.full(100, 0.5, dtype=np.float32)
    output = env.process_buffer(audio)

    assert np.all(np.isfinite(output))
    assert output[0] > 0  # envelope rises from 0


def test_compressor_with_inf_input_recovers():
    """Compressor fed an Inf-laden buffer must produce finite output on the
    next clean buffer."""
    comp = _make_compressor()

    # Mono audio with an Inf sample.
    noisy = np.zeros(100, dtype=np.float32)
    noisy[0] = np.inf
    noisy[1:] = 0.1

    out1, _ = comp.process(noisy)
    assert not np.all(np.isfinite(out1)), "first pass should contain NaN from Inf"

    # Next buffer is clean silence.
    clean = np.zeros(100, dtype=np.float32)
    out2, _ = comp.process(clean)

    assert np.all(np.isfinite(out2)), f"output after clean buffer is not finite: {out2}"


def test_compressor_reset_clears_envelope():
    """reset() must restore the envelope to 0.0 even after poisoning."""
    comp = _make_compressor()

    noisy = np.array([np.inf, 0.0, 0.0], dtype=np.float32)
    comp.process(noisy)
    assert np.isfinite(comp.gain_follower.envelope), "envelope should stay finite"

    comp.reset()
    assert comp.gain_follower.envelope == 0.0

    # And subsequent processing is clean.
    clean = np.ones(10, dtype=np.float32) * 0.5
    out, _ = comp.process(clean)
    assert np.all(np.isfinite(out))


def test_auto_master_reset_on_fingerprint_change():
    """set_fingerprint and clear_fingerprint must reset the compressor and
    peak ceiling state (#6354 completeness check)."""
    from auralis.player.realtime.auto_master import AutoMasterProcessor
    from auralis.player.config import PlayerConfig

    amp = AutoMasterProcessor(PlayerConfig())
    amp.set_fingerprint({"lufs": -20.0, "crest_db": 10.0, "stereo_width": 0.5})

    # Poison the compressor state.
    noisy = np.array([np.inf, 0.0, 0.0], dtype=np.float32)
    amp.compressor.process(noisy)
    assert np.isfinite(amp.compressor.gain_follower.envelope), "envelope should stay finite"

    # Clearing the fingerprint should reset the compressor state.
    amp.clear_fingerprint()
    assert amp.compressor.gain_follower.envelope == 0.0

    # Re-setting the fingerprint should also reset.
    amp.set_fingerprint({"lufs": -20.0, "crest_db": 10.0, "stereo_width": 0.5})
    assert amp.compressor.gain_follower.envelope == 0.0