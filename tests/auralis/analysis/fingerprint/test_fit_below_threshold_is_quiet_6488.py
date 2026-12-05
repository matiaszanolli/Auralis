"""A library with fewer than ``min_samples`` fingerprints is a return value, not an ERROR (#6488).

The auto-fit worker calls ``FingerprintSimilarity.fit()`` at startup and every 5 minutes, so on a
new library the two ERROR lines ("Insufficient fingerprints...", "Failed to fit similarity
system") repeated every pass and taught readers to ignore ERROR in the persisted log.
"""

import logging
from unittest.mock import MagicMock

import pytest

from auralis.analysis.fingerprint.similarity import FingerprintSimilarity


def _repo(count: int) -> MagicMock:
    repo = MagicMock()
    repo.get_count.return_value = count
    return repo


@pytest.mark.parametrize("count", [0, 9])
def test_a_small_library_fits_to_false_without_any_error_record(count, caplog):
    sim = FingerprintSimilarity(_repo(count))

    with caplog.at_level(logging.DEBUG, logger="auralis"):
        assert sim.fit(min_samples=10) is False

    assert sim.fitted is False
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []
    assert any("Insufficient fingerprints" in r.getMessage() for r in caplog.records)


def test_a_repeated_pass_stays_quiet(caplog):
    sim = FingerprintSimilarity(_repo(3))

    with caplog.at_level(logging.INFO, logger="auralis"):
        for _ in range(3):
            sim.fit(min_samples=10)

    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_a_real_exception_inside_fit_still_propagates(caplog):
    repo = _repo(50)
    repo.get_batch_after_id.side_effect = RuntimeError("database is locked")
    sim = FingerprintSimilarity(repo)

    with pytest.raises(RuntimeError, match="database is locked"):
        sim.fit(min_samples=10)

    assert sim.fitted is False


def test_no_readable_rows_after_a_passing_count_is_still_an_error(caplog):
    repo = _repo(50)
    repo.get_batch_after_id.return_value = []
    sim = FingerprintSimilarity(repo)

    with caplog.at_level(logging.DEBUG, logger="auralis"):
        assert sim.fit(min_samples=10) is False

    assert any(
        r.levelno == logging.ERROR and "0 readable rows" in r.getMessage() for r in caplog.records
    )
