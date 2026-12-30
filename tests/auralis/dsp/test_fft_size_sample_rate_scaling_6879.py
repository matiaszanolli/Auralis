"""FFT size scales with sample rate so the EQ window stays ~93 ms (#6879).

A fixed 4096-point FFT is only 21 ms at 192 kHz (~47 Hz/bin), leaving the
lowest Bark bands with little more than a bin each. The parameterised
processing config now derives its size from the track's sample rate unless the
caller passes an explicit override.
"""

import pytest

from auralis.core.config.unified_config import UnifiedConfig
from auralis.dsp.constants import (
    DEFAULT_FFT_SIZE,
    fft_size_for_sample_rate,
)
from auralis.dsp.eq.psychoacoustic_eq import EQSettings, PsychoacousticEQ


@pytest.mark.parametrize(
    ("sample_rate", "expected"),
    [
        (44100, 4096),
        (48000, 4096),
        (88200, 8192),
        (96000, 8192),
        (176400, 16384),
        (192000, 16384),
    ],
)
def test_fft_size_keeps_constant_window_across_rates(sample_rate, expected):
    fft_size = fft_size_for_sample_rate(sample_rate)

    assert fft_size == expected
    window_seconds = fft_size / sample_rate
    assert 0.08 <= window_seconds <= 0.10


def test_invalid_sample_rate_is_rejected():
    with pytest.raises(ValueError, match="sample_rate must be positive"):
        fft_size_for_sample_rate(0)


def test_unified_config_derives_fft_size_from_sample_rate():
    assert UnifiedConfig().fft_size == DEFAULT_FFT_SIZE
    assert UnifiedConfig(internal_sample_rate=96000).fft_size == 8192
    assert UnifiedConfig(internal_sample_rate=192000).fft_size == 16384
    # An explicit override still wins for callers pinning a size.
    explicit = UnifiedConfig(internal_sample_rate=192000, fft_size=4096)
    assert explicit.fft_size == 4096


def test_eq_settings_derives_fft_size_from_sample_rate():
    assert EQSettings().fft_size == DEFAULT_FFT_SIZE
    assert EQSettings(sample_rate=88200).fft_size == 8192
    assert EQSettings(sample_rate=192000).fft_size == 16384
    assert EQSettings(sample_rate=192000, fft_size=2048).fft_size == 2048


def test_bass_bands_have_multiple_bins_at_192khz():
    eq = PsychoacousticEQ(EQSettings(sample_rate=192000))
    counts = [int((eq.freq_to_band_map == band).sum()) for band in range(4)]

    # The first four Bark bands cover the sub-bass/bass range; the old fixed
    # 4096 window gave band 0 only 3 bins including DC and band 1 just 2.
    assert min(counts) >= 4
    assert len(eq.freq_to_band_map) == eq.fft_size // 2 + 1


def test_hybrid_processor_propagates_scaled_fft_size():
    from auralis.core.hybrid_processor import HybridProcessor

    processor = HybridProcessor(UnifiedConfig(internal_sample_rate=96000))
    try:
        assert processor.config.fft_size == 8192
        assert processor.psychoacoustic_eq.fft_size == 8192
        assert len(processor.psychoacoustic_eq.freq_to_band_map) == 8192 // 2 + 1
    finally:
        processor.close()
