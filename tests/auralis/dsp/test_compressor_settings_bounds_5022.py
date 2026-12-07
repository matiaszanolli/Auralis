"""CompressorSettings clamps out-of-range values to its named bounds (#5022)."""

import pytest

from auralis.dsp.dynamics.settings import (
    RATIO_BOUNDS,
    THRESHOLD_DB_BOUNDS,
    CompressorSettings,
)


@pytest.mark.regression
class TestClampBounds:
    @pytest.mark.parametrize(("value", "expected"), [(150.0, 100.0), (0.0, 1.0)])
    def test_ratio_clamps_to_its_bounds(self, value: float, expected: float) -> None:
        assert CompressorSettings(ratio=value).ratio == expected
        assert expected in RATIO_BOUNDS

    @pytest.mark.parametrize(("value", "expected"), [(-200.0, -80.0), (6.0, 0.0)])
    def test_threshold_db_clamps_to_its_bounds(self, value: float, expected: float) -> None:
        assert CompressorSettings(threshold_db=value).threshold_db == expected
        assert expected in THRESHOLD_DB_BOUNDS
