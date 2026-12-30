"""
Dynamic Range Analysis: comprehensive dynamic range measurement and analysis tools.
"""

from typing import Any

import numpy as np
from scipy import signal

from auralis.analysis.fingerprint.metrics import AudioMetrics
from ..dsp.utils.conversion import peak_db, rms_db
from .dynamic_range_dr_value import DRValueMixin
from .dynamic_range_dynamics import DynamicsMetricsMixin
from auralis.dsp.constants import DEFAULT_SAMPLE_RATE

# Maximum number of crest factor history entries kept (200 = ~10 seconds at 20Hz).
MAX_CREST_HISTORY = 200

class DynamicRangeAnalyzer(DynamicsMetricsMixin, DRValueMixin):
    """Comprehensive dynamic range analysis

    .. warning::

        This class is **not thread-safe**. It maintains internal state
        (``crest_history``) that is mutated during analysis. Instantiate
        a separate ``DynamicRangeAnalyzer`` per analysis task or thread.
        Sharing an instance across threads will result in race conditions
        and corrupted measurements.
    """

    def __init__(self, sample_rate: int = DEFAULT_SAMPLE_RATE):
        self.sample_rate = sample_rate

        self.rms_window_size = int(0.05 * sample_rate)  # 50ms RMS window

        # Crest factor analysis
        self.crest_history: list[float] = []
        self.max_crest_history = MAX_CREST_HISTORY

    def analyze_dynamic_range(self, audio_data: np.ndarray) -> dict[str, Any]:
        """
        Comprehensive dynamic range analysis

        Args:
            audio_data: Audio data (mono or stereo)

        Returns:
            Dictionary with dynamic range metrics
        """
        if audio_data.ndim == 2:
            channels = [audio_data[:, c] for c in range(audio_data.shape[1])]
        else:
            channels = [audio_data]

        # Per-channel peak and RMS levels
        peak_levels = [self._calculate_peak_level(ch) for ch in channels]
        rms_levels = [self._calculate_rms_level(ch) for ch in channels]

        # Crest factor per channel, then averaged (matches DR approach)
        crest_factors = [
            peak - rms if np.isfinite(peak) and np.isfinite(rms) else 0.0
            for peak, rms in zip(peak_levels, rms_levels)
        ]
        crest_factor = float(np.mean(crest_factors))

        # Dynamic range measurements: DR is per channel and averaged
        dr_value = float(np.mean([self._calculate_dr_value(ch) for ch in channels]))

        # PLR per channel, then averaged
        plr_values = [self._calculate_plr(ch) for ch in channels]
        plr = float(np.mean(plr_values))

        # Temporal analysis - per channel, then averaged
        rms_variations = [self._analyze_rms_variation(ch) for ch in channels]
        rms_variation = self._average_rms_variation(rms_variations)

        peak_distributions = [self._analyze_peak_distribution(ch) for ch in channels]
        peak_distribution = self._average_peak_distribution(peak_distributions)

        # Compression detection
        compression_ratios = [self._estimate_compression_ratio(ch) for ch in channels]
        compression_ratio = float(np.mean(compression_ratios))

        attack_times = [self._estimate_attack_time(ch) for ch in channels]
        attack_time = float(np.mean(attack_times))

        # Envelope analysis
        envelope_stats_list = [self._analyze_envelope(ch) for ch in channels]
        envelope_stats = self._average_envelope_stats(envelope_stats_list)

        # Overall peak and RMS for reporting (use mean of channels)
        peak_level = float(np.mean(peak_levels))
        rms_level = float(np.mean(rms_levels))
        crest_factor = float(np.mean(crest_factors))

        # Update crest factor history (use first channel's crest factor for history)
        self.crest_history.append(crest_factors[0] if crest_factors else 0.0)
        if len(self.crest_history) > self.max_crest_history:
            self.crest_history.pop(0)

        return {
            'peak_level_dbfs': peak_level,
            'rms_level_dbfs': rms_level,
            'crest_factor_db': crest_factor,
            'dr_value': float(dr_value),
            'peak_to_loudness_ratio': plr,
            'rms_variation': rms_variation,
            'peak_distribution': peak_distribution,
            'compression_ratio': compression_ratio,
            'estimated_attack_time_ms': float(attack_time * 1000),
            'envelope_stats': envelope_stats,
            'dynamic_range_category': self._categorize_dynamic_range(dr_value),
            'loudness_war_indicator': self._assess_loudness_war(crest_factor, dr_value)
        }

    def _empty_result(self) -> dict[str, Any]:
        """Neutral result for input with no samples (nothing to measure)."""
        return {
            'peak_level_dbfs': float(-np.inf),
            'rms_level_dbfs': float(-np.inf),
            'crest_factor_db': 0.0,
            'dr_value': 0.0,
            'peak_to_loudness_ratio': 0.0,
            'rms_variation': self._analyze_rms_variation(np.zeros(0)),
            'peak_distribution': self._analyze_peak_distribution(np.zeros(0)),
            'compression_ratio': 1.0,
            'estimated_attack_time_ms': 10.0,
            'envelope_stats': {},
            'dynamic_range_category': self._categorize_dynamic_range(0.0),
            'loudness_war_indicator': self._assess_loudness_war(0.0, 0.0),
        }

    def _calculate_peak_level(self, audio: np.ndarray) -> float:
        """Calculate peak level in dBFS"""
        if audio.size == 0:
            return float(-np.inf)
        return peak_db(audio)

    def _calculate_rms_level(self, audio: np.ndarray) -> float:
        """Calculate RMS level in dBFS"""
        if audio.size == 0:
            return float(-np.inf)
        return rms_db(audio)

    def _calculate_plr(self, audio: np.ndarray) -> float:
        """Calculate Peak-to-Loudness Ratio"""
        peak_level = self._calculate_peak_level(audio)

        # Simple loudness estimate (not true LUFS, but correlated)
        # Use A-weighted RMS as loudness approximation
        loudness_estimate = self._calculate_rms_level(audio)

        if np.isfinite(peak_level) and np.isfinite(loudness_estimate):
            return peak_level - loudness_estimate
        else:
            return 0.0

    def _analyze_rms_variation(self, audio: np.ndarray) -> dict[str, Any]:
        """Analyze RMS variation over time"""
        # Calculate RMS in sliding windows
        hop_size = self.rms_window_size // 2
        rms_values = []

        for i in range(0, len(audio) - self.rms_window_size, hop_size):
            window = audio[i:i + self.rms_window_size]
            window_db = rms_db(window)
            if np.isfinite(window_db):  # silent (and NaN) windows are skipped, not recorded as -inf
                rms_values.append(window_db)

        if not rms_values:
            return {
                'rms_range_db': 0.0,
                'rms_variance': 0.0,
                'rms_stability': 1.0
            }

        rms_array = np.array(rms_values)
        finite_rms = rms_array[np.isfinite(rms_array)]

        if len(finite_rms) == 0:
            return {
                'rms_range_db': 0.0,
                'rms_variance': 0.0,
                'rms_stability': 1.0
            }

        rms_range = np.ptp(finite_rms)  # Peak-to-peak range
        rms_variance = np.var(finite_rms)
        rms_stability = 1.0 / (1.0 + rms_variance)  # Higher variance = lower stability

        return {
            'rms_range_db': float(rms_range),
            'rms_variance': float(rms_variance),
            'rms_stability': float(rms_stability),
            'rms_percentiles': {
                'p5': float(np.percentile(finite_rms, 5)),
                'p50': float(np.percentile(finite_rms, 50)),
                'p95': float(np.percentile(finite_rms, 95))
            }
        }

    def _analyze_peak_distribution(self, audio: np.ndarray) -> dict[str, Any]:
        """Analyze distribution of peak levels"""
        # Find peaks using scipy
        peaks, properties = signal.find_peaks(np.abs(audio), height=0.01, distance=100)

        if len(peaks) == 0:
            return {
                'peak_count': 0,
                'peak_density': 0.0,
                'average_peak_level_db': -np.inf,
                'peak_level_variance': 0.0
            }

        peak_amplitudes = np.abs(audio[peaks])
        # Use SafeOperations for safe log conversion with epsilon protection
        # ref=1.0: dBFS levels (the loudest-element default made max_peak_level_db 0.0 for any signal, #6328).
        peak_levels_db = AudioMetrics.rms_to_db(peak_amplitudes, ref=1.0)

        # Calculate peak density (peaks per second)
        duration_seconds = len(audio) / self.sample_rate
        peak_density = len(peaks) / duration_seconds

        return {
            'peak_count': int(len(peaks)),
            'peak_density': float(peak_density),
            'average_peak_level_db': float(np.mean(peak_levels_db)),
            'peak_level_variance': float(np.var(peak_levels_db)),
            'max_peak_level_db': float(np.max(peak_levels_db)),
            'peak_distribution': {
                'p25': float(np.percentile(peak_levels_db, 25)),
                'p50': float(np.percentile(peak_levels_db, 50)),
                'p75': float(np.percentile(peak_levels_db, 75)),
                'p95': float(np.percentile(peak_levels_db, 95))
            }
        }

    def _categorize_dynamic_range(self, dr_value: float) -> str:
        """Categorize dynamic range value"""
        if dr_value >= 20:
            return "Excellent"
        elif dr_value >= 14:
            return "Very Good"
        elif dr_value >= 10:
            return "Good"
        elif dr_value >= 7:
            return "Fair"
        elif dr_value >= 4:
            return "Poor"
        else:
            return "Very Poor"

    def _get_dynamic_range_recommendations(self, crest_factor: float, dr_value: float) -> list[str]:
        """Get recommendations for improving dynamic range"""
        recommendations = []

        if crest_factor < 6:
            recommendations.append("Consider reducing limiter/compressor intensity")

        if dr_value < 7:
            recommendations.append("Increase dynamic range by reducing compression ratio")

        if crest_factor < 8 and dr_value < 10:
            recommendations.append("Use multiband processing to preserve transients")

        if not recommendations:
            recommendations.append("Dynamic range is well preserved")

        return recommendations

    def reset_history(self) -> None:
        """Reset analysis history"""
        self.crest_history.clear()

    def _average_rms_variation(self, variations: list[dict[str, Any]]) -> dict[str, Any]:
        """Average RMS variation metrics across channels"""
        if not variations:
            return {
                'rms_range_db': 0.0,
                'rms_variance': 0.0,
                'rms_stability': 1.0,
                'rms_percentiles': {'p5': 0.0, 'p50': 0.0, 'p95': 0.0}
            }

        keys = ['rms_range_db', 'rms_variance', 'rms_stability']
        avg: dict[str, Any] = {}
        for key in keys:
            avg[key] = float(np.mean([v[key] for v in variations]))

        # Average percentiles (handle missing percentiles for short inputs)
        percentiles = ['p5', 'p50', 'p95']
        avg['rms_percentiles'] = {}
        for p in percentiles:
            values = [v.get('rms_percentiles', {}).get(p, 0.0) for v in variations]
            avg['rms_percentiles'][p] = float(np.mean(values))

        return avg

    def _average_peak_distribution(self, distributions: list[dict[str, Any]]) -> dict[str, Any]:
        """Average peak distribution metrics across channels"""
        if not distributions:
            return {
                'peak_count': 0,
                'peak_density': 0.0,
                'average_peak_level_db': -np.inf,
                'peak_level_variance': 0.0,
                'max_peak_level_db': -np.inf,
                'peak_distribution': {'p25': -np.inf, 'p50': -np.inf, 'p75': -np.inf, 'p95': -np.inf}
            }

        keys = ['peak_count', 'peak_density', 'average_peak_level_db', 'peak_level_variance', 'max_peak_level_db']
        avg: dict[str, Any] = {}
        for key in keys:
            values = [d.get(key, 0.0 if key != 'max_peak_level_db' and key != 'average_peak_level_db' else -np.inf) for d in distributions]
            avg[key] = float(np.mean(values))

        # Average percentile distribution
        percentiles = ['p25', 'p50', 'p75', 'p95']
        avg['peak_distribution'] = {}
        for p in percentiles:
            values = [d.get('peak_distribution', {}).get(p, -np.inf) for d in distributions]
            avg['peak_distribution'][p] = float(np.mean(values))

        return avg

    def _average_envelope_stats(self, envelope_stats_list: list[dict[str, Any]]) -> dict[str, Any]:
        """Average envelope stats across channels"""
        if not envelope_stats_list:
            return {}

        # Keys that are single values
        single_keys = [
            'envelope_range_db', 'envelope_variance', 'average_attack_rate',
            'average_release_rate', 'envelope_smoothness'
        ]
        avg: dict[str, Any] = {}
        for key in single_keys:
            avg[key] = float(np.mean([e[key] for e in envelope_stats_list]))

        # Average percentiles
        percentiles = ['p10', 'p50', 'p90']
        avg['envelope_percentiles'] = {}
        for p in percentiles:
            avg['envelope_percentiles'][p] = float(np.mean([e['envelope_percentiles'][p] for e in envelope_stats_list]))

        return avg