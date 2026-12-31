"""Phase coherence is meaningful at realistic signal levels (#6389)."""

import numpy as np
import pytest

from auralis.analysis.phase_correlation import PhaseCorrelationAnalyzer

SR = 44100


@pytest.mark.parametrize("amplitude", [3.0, 1.0, 0.5, 0.1, 0.01])
def test_coherent_pair_reports_near_one_coherence_at_any_level(amplitude):
    t = np.arange(SR) / SR
    left = amplitude * np.sin(2 * np.pi * 440.0 * t)
    right = 0.9 * left
    analyzer = PhaseCorrelationAnalyzer(sample_rate=SR)

    result = analyzer._calculate_phase_coherence(left, right)

    assert result["overall_coherence"] > 0.95
    assert result["low_coherence"] > 0.95
