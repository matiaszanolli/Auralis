"""An engine failure during content analysis propagates (#6392)."""

import numpy as np
import pytest

from auralis.analysis.fingerprint.audio_fingerprint_analyzer import FingerprintUnavailable
from auralis.core.analysis import content_analyzer


def test_fingerprint_engine_failure_propagates(monkeypatch):
    analyzer = content_analyzer.ContentAnalyzer(
        use_ml_classification=False,
        use_fingerprint_analysis=True,
        use_tempo_detection=False,
    )
    analyzer.fingerprint_analyzer = object()
    t = np.arange(44100) / 44100
    audio = np.column_stack([0.2 * np.sin(2 * np.pi * 440 * t)] * 2).astype(np.float32)

    def fail(*args, **kwargs):
        raise FingerprintUnavailable("auralis_dsp unavailable")

    monkeypatch.setattr(content_analyzer, "fingerprint_preloaded", fail)

    with pytest.raises(FingerprintUnavailable, match="auralis_dsp unavailable"):
        analyzer.analyze_content(audio)
