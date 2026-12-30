"""
Spectral Analysis Utilities
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Spectral feature extraction and analysis functions

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import numpy as np
from scipy.signal.windows import hann

from ..constants import DEFAULT_FFT_SIZE
from .audio_info import to_mono
from auralis.dsp.constants import DEFAULT_SAMPLE_RATE

# The time-anchored analysis window/hop shared by onset analysis, the ML
# feature extractor and phase-correlation analysis (#6228): 1024/512
# samples at the 44.1kHz reference rate, held in TIME so the resolution
# doesn't drift with sample rate (#4308). Retuning the analysis window
# means changing these two definitions, not copying the ratio.
ANALYSIS_WINDOW_S: float = 1024 / DEFAULT_SAMPLE_RATE
ANALYSIS_HOP_S: float = 512 / DEFAULT_SAMPLE_RATE


def frames_for_seconds(sample_rate: int, seconds: float, *, power_of_two: bool = True) -> int:
    """
    Convert a time duration to a sample count, anchoring window/hop sizes in
    TIME rather than a bare sample-count literal.

    A fixed sample count (e.g. 512) implicitly assumes a specific sample rate:
    at 96kHz it covers roughly half the time duration it covers at 44.1kHz,
    silently changing the frequency/time resolution tradeoff of the analysis
    (#4308, following the same fix pattern as #4030's resonance_notcher.py).

    Args:
        sample_rate: Sample rate in Hz.
        seconds: Target window/hop duration in seconds.
        power_of_two: Round up to the next power of two (default True — FFT
            efficiency; also what makes the 44.1kHz path reproduce the
            historical literal exactly, since 512/1024/2048 are all already
            powers of two).

    Returns:
        Frame count (>= 1).
    """
    target = max(1, round(seconds * sample_rate))
    if power_of_two:
        return 1 << (target - 1).bit_length()
    return target


def spectral_centroid(audio: np.ndarray, sample_rate: int) -> float:
    """
    Calculate spectral centroid (brightness measure)

    The spectral centroid indicates where the "center of mass" of the spectrum
    is located. Higher values indicate brighter sounds.

    The centroid is averaged over frames spread across the whole track
    (#6365 — was: one 4096-sample frame at the 25% mark, which made it a
    near-constant feature for tracks of the same length).

    Args:
        audio: Input audio signal
        sample_rate: Sample rate in Hz. Required (#4622) — used to convert
            FFT bins to Hz, so a missing/wrong value silently mis-reports
            the centroid for the actual audio.

    Returns:
        Spectral centroid in Hz
    """
    audio = to_mono(audio)

    N_FRAMES = 16  # matches FeatureExtractor.SPECTRAL_FRAMES (#6142 pattern)

    if len(audio) <= DEFAULT_FFT_SIZE:
        frames = [audio]
    else:
        # Spread frames evenly across the track (#6142 pattern)
        step = (len(audio) - DEFAULT_FFT_SIZE) / (N_FRAMES - 1)
        last = len(audio) - DEFAULT_FFT_SIZE
        offsets = [min(int(round(i * step)), last) for i in range(N_FRAMES)]
        frames = [audio[off:off + DEFAULT_FFT_SIZE] for off in offsets]

    # Compute per-frame centroids, then take the median — robust to brief
    # noisy/silent heads that would skew a mean (#6365).
    centroids = []
    for audio_segment in frames:
        window = hann(len(audio_segment))
        windowed_audio = audio_segment * window
        fft = np.fft.rfft(windowed_audio)
        magnitude = np.abs(fft)
        freqs = np.linspace(0, sample_rate // 2, len(magnitude))
        magnitude_sum = np.sum(magnitude)
        if magnitude_sum > 1e-10:
            centroids.append(np.sum(freqs * magnitude) / magnitude_sum)

    if centroids:
        return float(np.median(centroids))

    return float(sample_rate // 4)  # Default to quarter of sample rate


def spectral_rolloff(audio: np.ndarray,
                    sample_rate: int,
                    rolloff_percent: float = 0.85) -> float:
    """
    Calculate spectral rolloff frequency

    The frequency below which a certain percentage of the total spectral
    energy is contained.

    Args:
        audio: Input audio signal
        sample_rate: Sample rate in Hz. Required (#4622) — used to convert
            FFT bins to Hz, so a missing/wrong value silently mis-reports
            the rolloff frequency for the actual audio.
        rolloff_percent: Percentage of energy for rolloff calculation (0-1)

    Returns:
        Rolloff frequency in Hz
    """
    audio = to_mono(audio)

    # Compute magnitude spectrum
    fft = np.fft.rfft(audio)
    magnitude = np.abs(fft) ** 2  # Power spectrum

    # Frequency bins
    freqs = np.linspace(0, sample_rate // 2, len(magnitude))

    # Calculate rolloff
    total_energy = np.sum(magnitude)
    if total_energy > 0:
        cumulative_energy = np.cumsum(magnitude)
        rolloff_threshold = rolloff_percent * total_energy
        rolloff_idx = np.where(cumulative_energy >= rolloff_threshold)[0]
        if len(rolloff_idx) > 0:
            return float(freqs[rolloff_idx[0]])

    return float(sample_rate // 2)  # Default to Nyquist frequency


def zero_crossing_rate(audio: np.ndarray) -> float:
    """
    Calculate zero crossing rate

    The rate at which the signal changes from positive to negative or back.
    Higher values indicate more high-frequency content.

    Args:
        audio: Input audio signal

    Returns:
        Zero crossing rate (0-1)
    """
    audio = to_mono(audio)

    # Count zero crossings
    zero_crossings = np.sum(np.diff(np.sign(audio)) != 0)
    return float(zero_crossings / (2 * len(audio)))


def crest_factor(audio: np.ndarray) -> float:
    """
    Calculate crest factor (peak-to-RMS ratio)

    Indicates the ratio between peak and average levels.
    Higher values indicate more dynamic content.

    Args:
        audio: Input audio signal

    Returns:
        Crest factor in dB; 0.0 for digital silence (the shared level_stats, #6597)
    """
    from .conversion import level_stats

    return level_stats(audio).crest_db


def tempo_estimate(audio: np.ndarray, sample_rate: int) -> float:
    """
    Rough tempo estimation using onset detection

    sample_rate is required (#4622) — a missing/wrong value silently
    mis-reports the tempo for the actual audio.

    Uses spectral flux to detect onsets and estimate tempo.

    This used to open with a "try the Rust implementation first (3-5x faster)"
    branch that imported ``...optimization.rust_integration``. That module has
    never existed, so the import raised ``ModuleNotFoundError`` on every call
    and the enclosing ``except Exception`` swallowed it — the branch was dead
    from the day it was written and every call already ran the NumPy path
    (#5168).

    Do not wire ``auralis_dsp.detect_tempo`` in here: measuring it showed the
    premise backwards. On music-like input at
    44.1 kHz, ``auralis_dsp.detect_tempo`` is **~25-29x slower** than the NumPy
    implementation below at every buffer length tested (5 s: 98 ms vs 3.9 ms;
    60 s: 1247 ms vs 43 ms), for the same BPM to within 0.2, and it halves the
    tempo on some click tracks. ``tempo_estimate`` runs on the live analysis
    path (``core/analysis/content_analyzer.py``, ``analysis/ml/feature_extractor.py``),
    so wiring the Rust call in would have been a large regression, not a
    speedup.

    #4599's rustfft work was not stranded by that removal: it optimised the
    crate's **other** spectral-flux tempo routine,
    ``fingerprint_compute.rs::estimate_tempo``, which production reaches
    through ``auralis_dsp.compute_fingerprint`` (see
    ``analysis/fingerprint/rust_fingerprint.py``).

    Args:
        audio: Input audio signal
        sample_rate: Sample rate in Hz

    Returns:
        Estimated tempo in BPM
    """
    return _tempo_estimate_python(audio, sample_rate)


def _tempo_estimate_python(audio: np.ndarray, sample_rate: int) -> float:
    """
    Python fallback for tempo estimation using spectral flux.

    sample_rate is required (#4622) — a missing/wrong value silently
    mis-reports the tempo for the actual audio.

    This is the original pure-Python implementation, used when Rust module
    is unavailable.
    """
    audio = to_mono(audio)

    # Simple onset detection using spectral flux. Window/hop are anchored in
    # time, not bare sample counts, so resolution doesn't silently drift with
    # sample rate (#4308) — 1024/512 samples at 44.1kHz.
    window_size = frames_for_seconds(sample_rate, ANALYSIS_WINDOW_S)
    hop_size = frames_for_seconds(sample_rate, ANALYSIS_HOP_S)

    # Calculate spectral flux
    flux_values = []
    prev_spectrum = None

    for i in range(0, len(audio) - window_size, hop_size):
        window = audio[i:i + window_size]
        spectrum = np.abs(np.fft.rfft(window))

        if prev_spectrum is not None:
            flux = np.sum(np.maximum(0, spectrum - prev_spectrum))
            flux_values.append(flux)

        prev_spectrum = spectrum

    if len(flux_values) < 2:
        return 120.0  # Default tempo

    # Find peaks in flux (rough onset detection)
    flux_array = np.array(flux_values)
    mean_flux = np.mean(flux_array)
    std_flux = np.std(flux_array)
    threshold = mean_flux + 0.5 * std_flux

    peaks = []
    for i in range(1, len(flux_array) - 1):
        if (flux_array[i] > flux_array[i-1] and
            flux_array[i] > flux_array[i+1] and
            flux_array[i] > threshold):
            peaks.append(i)

    if len(peaks) < 2:
        return 120.0  # Default tempo

    # Calculate average interval between peaks
    intervals = np.diff(peaks)
    if len(intervals) > 0:
        avg_interval = np.mean(intervals)
        # Convert to BPM
        time_per_hop = hop_size / sample_rate
        beat_interval = avg_interval * time_per_hop
        if beat_interval > 0:
            bpm = 60.0 / beat_interval
            # Constrain to reasonable range — 240 covers DnB/hardcore without
            # saturating every fast track at the old 200 BPM cap (#6365).
            return float(np.clip(bpm, 60, 240))

    return 120.0  # Default tempo
