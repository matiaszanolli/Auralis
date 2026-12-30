"""
Phase Correlation Analysis
~~~~~~~~~~~~~~~~~~~~~~~~~

Stereo phase correlation and spatial analysis tools.
"""

from typing import Any

import numpy as np
from scipy import signal

from ..dsp.utils.spectral import ANALYSIS_WINDOW_S, frames_for_seconds
from .fingerprint.metrics import MetricUtils, SafeOperations
from auralis.dsp.constants import DEFAULT_SAMPLE_RATE
from auralis.dsp.basic import rms

_HILBERT_MAX_SECONDS = 30

# Maximum number of correlation history entries kept (100 = ~10 seconds at 10Hz update rate).
MAX_HISTORY_LENGTH = 100


class PhaseCorrelationAnalyzer:
    """Stereo phase correlation and spatial analysis

    .. warning::

        This class is **not thread-safe**. It maintains internal state
        (``correlation_history``) that is mutated during analysis. Instantiate
        a separate ``PhaseCorrelationAnalyzer`` per analysis task or thread.
        Sharing an instance across threads will result in race conditions
        and corrupted measurements.
    """

    def __init__(self, sample_rate: int = DEFAULT_SAMPLE_RATE, analysis_window: float = 0.1):
        self.sample_rate = sample_rate
        self.analysis_window = analysis_window
        self.window_samples = int(analysis_window * sample_rate)

        # Correlation history for temporal analysis
        self.correlation_history: list[float] = []
        self.max_history_length = MAX_HISTORY_LENGTH


    def analyze_correlation(self, stereo_audio: np.ndarray) -> dict[str, Any]:
        """
        Analyze phase correlation of stereo audio

        Args:
            stereo_audio: Stereo audio data [samples, 2]

        Returns:
            Dictionary with correlation analysis results
        """
        if stereo_audio.ndim != 2 or stereo_audio.shape[1] != 2:
            raise ValueError("Input must be stereo audio [samples, 2]")

        left = stereo_audio[:, 0]
        right = stereo_audio[:, 1]

        # Calculate basic correlation coefficient
        correlation = self._calculate_correlation(left, right)

        # Calculate instantaneous phase correlation
        phase_correlation = self._calculate_phase_correlation(left, right)

        # Analyze stereo width
        stereo_width = self._calculate_stereo_width(left, right)

        # Calculate mid/side representation
        mid, side = self._calculate_mid_side(left, right)

        # Analyze phase relationship over time
        phase_stability = self._analyze_phase_stability(left, right)

        # Update correlation history
        self.correlation_history.append(correlation)
        if len(self.correlation_history) > self.max_history_length:
            self.correlation_history.pop(0)

        # Calculate temporal statistics
        correlation_variance = np.var(self.correlation_history) if len(self.correlation_history) > 1 else 0.0
        correlation_trend = self._calculate_correlation_trend()

        return {
            'correlation': float(correlation),
            'phase_correlation': float(phase_correlation),
            'stereo_width': float(stereo_width),
            'phase_stability': float(phase_stability),
            'mid_level': rms(mid),
            'side_level': rms(side),
            'correlation_variance': float(correlation_variance),
            'correlation_trend': float(correlation_trend),
            'mono_compatibility': float(self._calculate_mono_compatibility(correlation)),
            'stereo_balance': self._calculate_stereo_balance(left, right),
            'phase_coherence': self._calculate_phase_coherence(left, right)
        }

    def _calculate_correlation(self, left: np.ndarray, right: np.ndarray) -> float:
        """Calculate Pearson correlation coefficient"""
        if len(left) == 0 or len(right) == 0:
            return 0.0

        # Normalize signals
        left_norm = left - np.mean(left)
        right_norm = right - np.mean(right)

        left_std = np.std(left_norm)
        right_std = np.std(right_norm)

        if left_std == 0 or right_std == 0:
            return 0.0

        correlation = np.mean(left_norm * right_norm) / (left_std * right_std)
        # Clip correlation to -1 to +1 range using MetricUtils
        return MetricUtils.clip_to_range(correlation, -1.0, 1.0)

    def _calculate_phase_correlation(self, left: np.ndarray, right: np.ndarray) -> float:
        """Calculate phase correlation using analytic signals"""
        # #4996: scipy.signal.hilbert raises ValueError on a 0-length array.
        # Matches the sentinel _calculate_correlation already returns for the
        # same degenerate-input case.
        if len(left) == 0 or len(right) == 0:
            return 0.0

        # Cap to avoid multi-GB allocation on long tracks; phase stats converge in seconds
        _cap = int(self.sample_rate * _HILBERT_MAX_SECONDS)
        left_analytic = signal.hilbert(left[:_cap])
        right_analytic = signal.hilbert(right[:_cap])

        # Calculate instantaneous phases
        left_phase = np.angle(left_analytic)
        right_phase = np.angle(right_analytic)

        # Phase difference
        phase_diff = left_phase - right_phase

        # Mean cosine of the phase difference: +1 in phase, 0 in quadrature, -1
        # in anti-phase. The magnitude of the mean phasor (what this returned,
        # with a no-op np.unwrap in front of it, #5743) scored a
        # polarity-inverted pair a perfect 1.0.
        return float(np.mean(np.cos(phase_diff)))

    def _calculate_stereo_width(self, left: np.ndarray, right: np.ndarray) -> float:
        """Calculate apparent stereo width"""
        # Convert to mid/side
        mid, side = self._calculate_mid_side(left, right)

        # Calculate RMS levels
        mid_rms = rms(mid)
        side_rms = rms(side)

        # Stereo width based on side/mid ratio
        if mid_rms > 0:
            width = side_rms / mid_rms
        else:
            width = 0.0

        # Normalize 0-2 range to 0-1 (0 = mono, 1 = wide stereo)
        # Use scale_to_range for clearer intent
        return MetricUtils.scale_to_range(width, 0.0, 2.0, 0.0, 1.0)

    def _calculate_mid_side(self, left: np.ndarray, right: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Convert L/R to Mid/Side"""
        mid = (left + right) / 2
        side = (left - right) / 2
        return mid, side

    def _analyze_phase_stability(self, left: np.ndarray, right: np.ndarray) -> float:
        """Analyze how stable the phase relationship is over time"""
        # Divide into small windows and analyze correlation in each
        window_size = self.window_samples // 4
        hop_size = window_size // 2

        correlations = []
        for i in range(0, len(left) - window_size, hop_size):
            left_window = left[i:i + window_size]
            right_window = right[i:i + window_size]

            corr = self._calculate_correlation(left_window, right_window)
            correlations.append(corr)

        if not correlations:
            return 1.0

        # Stability is inverse of variance (lower variance = more stable)
        variance = np.var(correlations)
        stability = 1.0 / (1.0 + variance)

        return float(stability)

    def _calculate_correlation_trend(self) -> float:
        """Calculate trend in correlation over time"""
        if len(self.correlation_history) < 5:
            return 0.0

        # Simple linear regression slope
        x = np.arange(len(self.correlation_history))
        y = np.array(self.correlation_history)

        slope = np.polyfit(x, y, 1)[0]
        return float(slope)

    def _calculate_mono_compatibility(self, correlation: float) -> float:
        """Calculate mono compatibility score"""
        # Mono compatibility is better when correlation is close to +1
        # Worst when correlation is close to -1 (phase cancellation)
        mono_compatibility = (correlation + 1) / 2
        return float(mono_compatibility)

    def _calculate_stereo_balance(self, left: np.ndarray, right: np.ndarray) -> dict[str, Any]:
        """Calculate stereo balance information"""
        left_rms = rms(left)
        right_rms = rms(right)

        total_rms = left_rms + right_rms
        if total_rms > 0:
            left_balance = left_rms / total_rms
            right_balance = right_rms / total_rms
        else:
            left_balance = 0.5
            right_balance = 0.5

        # Balance offset from center (0 = perfect balance)
        balance_offset = abs(left_balance - right_balance)

        return {
            'left_level': float(left_rms),
            'right_level': float(right_rms),
            'left_percentage': float(left_balance * 100),
            'right_percentage': float(right_balance * 100),
            'balance_offset': float(balance_offset)
        }

    def _calculate_phase_coherence(self, left: np.ndarray, right: np.ndarray) -> dict[str, Any]:
        """Calculate frequency-dependent phase coherence"""
        # Anchor the analysis window in time, not a bare sample-count literal,
        # so the coherence metric is comparable across sample rates (#5418,
        # the one sample-rate-dependent window site #4308 missed — shares
        # ANALYSIS_WINDOW_S with the onset analysis and ML extractor).
        nperseg = frames_for_seconds(self.sample_rate, ANALYSIS_WINDOW_S)

        # Use welch method for frequency domain analysis
        f, left_psd = signal.welch(left, self.sample_rate, nperseg=nperseg)
        f, right_psd = signal.welch(right, self.sample_rate, nperseg=nperseg)

        # Calculate cross-power spectral density
        f, cross_psd = signal.csd(left, right, self.sample_rate, nperseg=nperseg)

        # Calculate coherence with safe division
        numerator = np.abs(cross_psd)**2
        denominator = left_psd * right_psd
        coherence = SafeOperations.safe_divide(numerator, denominator, fallback=0.0)

        # Average coherence in frequency bands
        freq_bands = [
            (20, 200, 'low'),
            (200, 2000, 'mid'),
            (2000, 20000, 'high')
        ]

        band_coherence = {}
        for f_low, f_high, band_name in freq_bands:
            mask = (f >= f_low) & (f <= f_high)
            if np.any(mask):
                band_coherence[f'{band_name}_coherence'] = float(np.mean(coherence[mask]))
            else:
                band_coherence[f'{band_name}_coherence'] = 0.0

        return {
            'overall_coherence': float(np.mean(coherence)),
            **band_coherence,
            'frequency_bins': f.tolist(),
            'coherence_spectrum': coherence.tolist()
        }

    def reset_history(self) -> None:
        """Reset correlation history"""
        self.correlation_history.clear()
