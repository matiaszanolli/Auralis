"""
Analysis fast-path FFT windows scale with sample rate (#4308).

Originally four analysis fast paths hardcoded small FFT window/hop sizes as
bare sample counts (512/1024/2048), silently changing the frequency/time
resolution tradeoff across sample rates (same family of bug as the
already-fixed #4029/#4030). Windows are now anchored in time via
frames_for_seconds() (auralis/dsp/utils/spectral.py), reproducing the
historical 44.1kHz literals exactly while scaling proportionally at other
rates. Now two: the ContentAwareAnalyzer fast path was removed as dead code
(#4592, zero production callers), and so was ContentAnalysisFacade.analyze_quick
(#5207, same reason — its window-scaling coverage went with it, same as #4592).
"""

import numpy as np

from auralis.analysis.ml.feature_extractor import FeatureExtractor
from auralis.dsp.utils.spectral import _tempo_estimate_python, frames_for_seconds


def _tone(sample_rate, duration=2.0, freq=440.0):
    n = int(sample_rate * duration)
    t = np.arange(n) / sample_rate
    return (0.3 * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def test_frames_for_seconds_reproduces_historical_literals_at_44100():
    """The 44.1kHz path must be unchanged for every literal these sites used."""
    for n in (512, 1024, 2048):
        assert frames_for_seconds(44100, n / 44100) == n


def test_frames_for_seconds_scales_with_sample_rate():
    """Doubling the sample rate should not leave the window fixed in samples."""
    base = frames_for_seconds(44100, 512 / 44100)
    doubled = frames_for_seconds(88200, 512 / 44100)
    assert doubled > base


def test_feature_extractor_onset_rate_runs_at_multiple_rates():
    for sr in (44100, 48000, 96000):
        extractor = FeatureExtractor(sample_rate=sr)
        onset_rate = extractor._onset_rate(_tone(sr))
        assert np.isfinite(onset_rate)
        assert onset_rate >= 0


def test_tempo_estimate_python_runs_at_multiple_rates():
    for sr in (44100, 48000, 96000):
        tempo = _tempo_estimate_python(_tone(sr, freq=2.0), sr)
        assert 60 <= tempo <= 240  # clip raised from 200 to 240 (#6365)


def test_onset_rate_varies_across_tempos():
    """Click trains at different BPMs yield different onset rates (#6365)."""
    from auralis.dsp.utils.spectral import tempo_estimate

    def _click_track(bpm: float, seconds: float = 10.0, sample_rate: int = 44100) -> np.ndarray:
        n = int(sample_rate * seconds)
        audio = np.zeros(n, dtype=np.float64)
        period = int(sample_rate * 60.0 / bpm)
        for start in range(0, n, period):
            length = min(2000, n - start)
            envelope = np.exp(-np.linspace(0.0, 20.0, length))
            tone = np.sin(2.0 * np.pi * 1000.0 * np.arange(length) / sample_rate)
            audio[start:start + length] += envelope * tone
        return audio

    sr = 44100
    extractor_60 = FeatureExtractor(sample_rate=sr)
    extractor_140 = FeatureExtractor(sample_rate=sr)

    onset_60 = extractor_60._onset_rate(_click_track(60.0, sample_rate=sr))
    onset_140 = extractor_140._onset_rate(_click_track(140.0, sample_rate=sr))

    # 140 BPM has more than 2x the onsets of 60 BPM
    assert onset_140 > onset_60 * 1.5, (
        f"onset_rate should vary with tempo: 60BPM={onset_60:.2f}, 140BPM={onset_140:.2f}"
    )

    tempo_60 = tempo_estimate(_click_track(60.0, sample_rate=sr), sr)
    tempo_140 = tempo_estimate(_click_track(140.0, sample_rate=sr), sr)

    # Tempos should track their inputs and not both saturate at the clip bound
    assert abs(tempo_60 - 60.0) < abs(tempo_140 - 60.0), (
        f"tempo should track 60 BPM input: got {tempo_60:.1f}, 140BPM input got {tempo_140:.1f}"
    )
    assert abs(tempo_140 - 140.0) < abs(tempo_60 - 140.0), (
        f"tempo should track 140 BPM input: got {tempo_140:.1f}, 60BPM input got {tempo_60:.1f}"
    )
