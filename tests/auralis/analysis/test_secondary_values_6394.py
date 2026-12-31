"""Secondary analysis values agree with their documentation (#6394)."""

import numpy as np
import pytest

from auralis.analysis.fingerprint.schema import DIMENSION_SCHEMA
from auralis.analysis.loudness_meter import LoudnessMeter
from auralis.analysis.ml.feature_extractor import FeatureExtractor
from auralis.analysis.ml.genre_classifier import RuleBasedGenreClassifier

SR = 44100


def test_phase_correlation_schema_range_is_signed():
    _, lo, hi = DIMENSION_SCHEMA["phase_correlation"]

    assert (lo, hi) == (-1.0, 1.0)


def test_loudness_window_block_counts_derive_from_block_duration():
    meter = LoudnessMeter(SR)

    assert meter.momentary_blocks == round(0.4 / 0.4)
    assert meter.short_term_blocks == round(3.0 / 0.4)
    assert meter.momentary_blocks * 0.4 == pytest.approx(0.4)
    assert 3.0 <= meter.short_term_blocks * 0.4 < 3.4


def test_chroma_rounds_midi_note_instead_of_truncating():
    extractor = FeatureExtractor(sample_rate=SR)
    bin_index = 10
    freq = bin_index * SR / extractor.FFT_SIZE
    t = np.arange(extractor.FFT_SIZE) / SR
    tone = np.sin(2 * np.pi * freq * t).astype(np.float32)
    midi_note = 12 * np.log2(freq / 440.0) + 69
    expected_bin = int(round(midi_note)) % 12

    chroma = extractor._extract_chroma(tone)

    assert expected_bin != int(midi_note) % 12
    assert int(np.argmax(chroma)) == expected_bin


def test_unscored_features_can_be_skipped():
    extractor = FeatureExtractor(sample_rate=SR)
    t = np.arange(SR) / SR
    tone = (0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    extractor._extract_mfcc = lambda audio: (_ for _ in ()).throw(AssertionError("mfcc called"))
    extractor._extract_chroma = lambda audio: (_ for _ in ()).throw(AssertionError("chroma called"))
    extractor._extract_tonnetz = lambda audio: (_ for _ in ()).throw(AssertionError("tonnetz called"))

    features = extractor.extract_features(tone, include_unscored=False)

    assert features.mfcc == []
    assert features.chroma == []
    assert features.tonnetz == []


def test_classifier_does_not_extract_unscored_features(monkeypatch):
    classifier = RuleBasedGenreClassifier()
    extractor = classifier.feature_extractor
    monkeypatch.setattr(
        extractor, "_extract_mfcc", lambda audio: (_ for _ in ()).throw(AssertionError("mfcc called"))
    )
    monkeypatch.setattr(
        extractor, "_extract_chroma", lambda audio: (_ for _ in ()).throw(AssertionError("chroma called"))
    )
    monkeypatch.setattr(
        extractor, "_extract_tonnetz", lambda audio: (_ for _ in ()).throw(AssertionError("tonnetz called"))
    )
    t = np.arange(SR) / SR
    tone = (0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)

    result = classifier.classify(tone)

    assert result["primary"]
