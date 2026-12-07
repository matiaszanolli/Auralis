"""#5786 — every list of the 25 fingerprint dimension names derives from the schema.

The names were hand-copied in the normalizer, metrics/constants and
FingerprintService, next to DIMENSION_SCHEMA's "single source of truth" docstring,
and the tests only pinned ``len(...) == 25``. The vector order matters (normalizer,
TrackFingerprint.to_vector()), so adding or reordering a dimension meant hand edits
with no failing test.
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "auralis-web" / "backend"))

from core.fingerprint_loading import load_from_database  # noqa: E402

from auralis.analysis.fingerprint import fingerprint_service, windowed_compute
from auralis.analysis.fingerprint.dimension_weights import DimensionWeights
from auralis.analysis.fingerprint.metrics.constants import FINGERPRINT_DIMENSION_NAMES
from auralis.analysis.fingerprint.normalizer import FingerprintNormalizer
from auralis.analysis.fingerprint.schema import (
    BAND_PCT_KEYS,
    DIMENSION_NAMES,
    DIMENSION_SCHEMA,
    band_pct_valid,
)
from auralis.core.processing.target_derivation import TARGET_FEATURES
from auralis.core.utils.fingerprint_unpacker import FINGERPRINT_DEFAULTS, FingerprintUnpacker
from auralis.learning.reference_seeder import BAND_FIELDS
from auralis.library.models import TrackFingerprint


def test_schema_names_are_the_schema_keys_in_order() -> None:
    assert DIMENSION_NAMES == tuple(DIMENSION_SCHEMA)
    assert len(DIMENSION_NAMES) == 25


def test_band_keys_are_the_seven_pct_dimensions() -> None:
    assert len(BAND_PCT_KEYS) == 7
    assert BAND_PCT_KEYS == DIMENSION_NAMES[:7]
    assert all(key.endswith('_pct') for key in BAND_PCT_KEYS)


@pytest.mark.parametrize(
    "copy",
    [
        pytest.param(list(FingerprintNormalizer.DIMENSION_NAMES), id="normalizer"),
        pytest.param(list(fingerprint_service._FP_KEYS), id="fingerprint_service"),
    ],
)
def test_ordered_copies_equal_the_schema_order(copy: list[str]) -> None:
    assert copy == list(DIMENSION_NAMES)


def test_unordered_and_subset_copies_agree_with_the_schema() -> None:
    assert FINGERPRINT_DIMENSION_NAMES == frozenset(DIMENSION_NAMES)
    assert BAND_FIELDS == BAND_PCT_KEYS
    assert TARGET_FEATURES[:7] == BAND_PCT_KEYS
    assert set(TARGET_FEATURES) <= set(DIMENSION_NAMES)


class TestBandPctValid:
    def test_accepts_sums_within_five_percent(self) -> None:
        for total in (0.95, 1.0, 1.05):
            fp = {key: total / 7 for key in BAND_PCT_KEYS}
            assert band_pct_valid(fp), total

    def test_rejects_sums_outside_the_tolerance(self) -> None:
        for total in (0.0, 0.9, 1.1, 2.0):
            fp = {key: total / 7 for key in BAND_PCT_KEYS}
            assert not band_pct_valid(fp), total

    def test_missing_keys_count_as_zero(self) -> None:
        assert not band_pct_valid({})


def test_there_is_one_band_check_and_no_dead_copy() -> None:
    assert not hasattr(fingerprint_service.FingerprintService, '_band_pct_valid')
    assert not hasattr(fingerprint_service.FingerprintService, '_numpy_to_python')
    # windowed_compute's own copy was never called; it is gone, not shared.
    assert not hasattr(windowed_compute, '_band_pct_valid')
    assert not hasattr(windowed_compute, '_BAND_PCT_KEYS')
    assert fingerprint_service.band_pct_valid is band_pct_valid


class TestValueBearingSitesFollowTheSchema:
    """The sites that carry values, not just names (#6744). Distinct values per
    dimension, so a swapped or missing one cannot cancel out."""

    VALUES = {name: float(position + 1) for position, name in enumerate(DIMENSION_NAMES)}

    def test_to_vector_is_in_schema_order(self) -> None:
        row = TrackFingerprint(**self.VALUES)

        assert row.to_vector() == [self.VALUES[name] for name in DIMENSION_NAMES]

    def test_weight_array_is_in_schema_order(self) -> None:
        array = DimensionWeights(**self.VALUES).to_array()

        expected = np.array([self.VALUES[name] for name in DIMENSION_NAMES])
        np.testing.assert_allclose(array, expected / expected.sum(), rtol=1e-6)

    def test_unpacker_returns_every_dimension_in_schema_order(self) -> None:
        unpacker = FingerprintUnpacker.from_dict(dict(self.VALUES))

        assert list(unpacker.as_dict().items()) == [(n, self.VALUES[n]) for n in DIMENSION_NAMES]

    def test_unpacker_exposes_only_schema_dimensions(self) -> None:
        unpacker = FingerprintUnpacker.from_dict({})

        assert unpacker.air_pct == FINGERPRINT_DEFAULTS["air_pct"]
        with pytest.raises(AttributeError):
            unpacker.spectral_centroid_hz  # a defaults entry, not a dimension

    def test_database_load_returns_every_dimension(self) -> None:
        repository = MagicMock()
        repository.get_by_track_id.return_value = TrackFingerprint(track_id=1, **self.VALUES)

        fingerprint = load_from_database(lambda: repository, 1)

        assert fingerprint == self.VALUES
