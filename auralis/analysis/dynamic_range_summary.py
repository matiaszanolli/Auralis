"""Channel aggregation and reporting for DynamicRangeAnalyzer."""

from typing import Any

import numpy as np


class DynamicRangeSummaryMixin:
    """Summarize channel measurements without changing analyzer history."""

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
