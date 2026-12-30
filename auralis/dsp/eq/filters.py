"""
EQ Filter Implementation
~~~~~~~~~~~~~~~~~~~~~~~

FFT-based EQ filter application with critical band processing

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import numpy as np
from scipy.fft import fft, ifft

from .padding import pad_for_fft


# Maximum gain allowed in dB before clamping (design envelope: ±12 dB)
MAX_EQ_GAIN_DB = 12.0


def _clamp_and_log_gains(gains: np.ndarray) -> np.ndarray:
    """
    Clamp gains to design envelope and log if clamping occurs.

    Args:
        gains: Gain values in dB for each critical band

    Returns:
        Clamped gains
    """
    gains = np.asarray(gains, dtype=float)
    if np.any(gains > MAX_EQ_GAIN_DB) or np.any(gains < -MAX_EQ_GAIN_DB):
        # Log the clamping event for debugging
        original_min = float(np.min(gains))
        original_max = float(np.max(gains))
        clamped_gains: np.ndarray = np.clip(gains, -MAX_EQ_GAIN_DB, MAX_EQ_GAIN_DB)
        from ...utils.logging import debug
        debug(
            f"EQ gains clamped to ±{MAX_EQ_GAIN_DB} dB: "
            f"original range [{original_min:.2f}, {original_max:.2f}] "
            f"-> clamped [{float(np.min(clamped_gains)):.2f}, {float(np.max(clamped_gains)):.2f}]"
        )
        return clamped_gains
    return gains


def apply_eq_gains(audio_chunk: np.ndarray,
                  gains: np.ndarray,
                  freq_to_band_map: np.ndarray,
                  fft_size: int) -> np.ndarray:
    """
    Apply EQ gains to audio chunk

    Args:
        audio_chunk: Input audio data (mono or stereo)
        gains: Gain values in dB for each critical band
        freq_to_band_map: Mapping from FFT bins to critical bands
        fft_size: FFT size for processing

    Returns:
        EQ-processed audio
    """
    # Validate and clamp gains at DSP boundary to prevent overflow in 10**(gains/20)
    gains = _clamp_and_log_gains(gains)

    original_len = len(audio_chunk)

    if original_len < fft_size:
        audio_chunk = pad_for_fft(audio_chunk, fft_size)

    # Process each channel
    if audio_chunk.ndim == 1:
        return apply_eq_mono(audio_chunk, gains, freq_to_band_map, fft_size)[:original_len]
    else:
        processed_channels = []
        for channel in range(audio_chunk.shape[1]):
            processed_channel = apply_eq_mono(
                audio_chunk[:, channel],
                gains,
                freq_to_band_map,
                fft_size
            )
            processed_channels.append(processed_channel)
        return np.column_stack(processed_channels)[:original_len]


def apply_eq_mono(audio_mono: np.ndarray,
                 gains: np.ndarray,
                 freq_to_band_map: np.ndarray,
                 fft_size: int) -> np.ndarray:
    """
    Apply EQ to mono audio using FFT processing

    Note: No windowing is applied for EQ processing. Windowing is used for spectral
    analysis to reduce leakage, but for filtering/EQ it creates amplitude modulation
    artifacts. For chunked processing, overlap-add with windowing should be handled
    at the chunk level, not here.

    Args:
        audio_mono: Mono audio data
        gains: Gain values in dB for each critical band
        freq_to_band_map: Mapping from FFT bins to critical bands
        fft_size: FFT size for processing

    Returns:
        Processed mono audio
    """
    # #3742: surface the implicit `len(audio) <= fft_size` contract. The
    # caller (EQProcessor._process_with_psychoacoustic_eq) chunks input
    # at fft_size, so this never trips in production. Any future
    # bypass-the-chunker caller (fast path, unit test, external
    # integration) would silently lose samples past fft_size — the
    # `processed_audio[:len(audio_mono)]` return slices the IFFT output
    # to the smaller of the two, masking the truncation. Fail loud
    # instead.
    if len(audio_mono) > fft_size:
        raise ValueError(
            f"apply_eq_mono: audio length {len(audio_mono)} exceeds "
            f"fft_size {fft_size}; caller must chunk at fft_size or use "
            f"a streaming EQ that operates on full-length buffers."
        )

    # Transform to frequency domain (no windowing for EQ)
    spectrum = fft(audio_mono[:fft_size])

    # One gain per FFT bin, built once. Applying it to the whole spectrum in a
    # single multiply is ~2.7x faster than masking the spectrum band by band
    # (#6617: this used to be the slow sibling of a second, vectorized copy that
    # PsychoacousticEQ preferred).
    num_bins = fft_size // 2 + 1
    gain_curve = np.ones(num_bins)
    gains_linear = 10 ** (np.asarray(gains) / 20)  # per-band array: db_to_amplitude is scalar
    for i, gain_linear in enumerate(gains_linear):
        gain_curve[freq_to_band_map == i] = gain_linear

    # Positive frequencies, then the mirrored negative ones to keep Hermitian
    # symmetry. gain_curve[1:-1] excludes DC (index 0) and Nyquist (last), so
    # the mirror is right for every band including band 0 (sub-bass).
    spectrum[:num_bins] *= gain_curve
    spectrum[num_bins:] *= gain_curve[1:-1][::-1]

    # Transform back to time domain
    processed_audio = np.real(ifft(spectrum))

    return np.asarray(processed_audio[:len(audio_mono)], dtype=audio_mono.dtype)
