"""Concurrent fingerprint producers share one analysis of a file (#6504 follow-up).

The backend's Tier-3 single-flight joined only callers of the target service, so a play racing
the library worker on one unscanned track decoded and analysed the file twice.
``compute_windowed_fingerprint`` now claims an ``analysis_flight`` once the gate admits the
caller: overlapping calls for one file run one analysis, a follower gives its gate reservation
back while it waits, and a follower whose leader failed analyses the file itself.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from auralis.analysis.fingerprint import analysis_flight, windowed_compute
from auralis.analysis.fingerprint.analysis_budget import AnalysisBudget
from auralis.analysis.fingerprint.metrics.constants import FINGERPRINT_DIMENSION_NAMES
from auralis.services.fingerprint_extractor import FingerprintExtractor

FULL = {name: 0.5 for name in FINGERPRINT_DIMENSION_NAMES}


class _GatedAnalyzer:
    """An analyzer that blocks inside analyze() until released, counting its calls."""

    def __init__(self, fail_first: bool = False) -> None:
        self.calls = 0
        self.entered = threading.Event()
        self.release = threading.Event()
        self.fail_first = fail_first

    def analyze(self, audio, sr):
        self.calls += 1
        self.entered.set()
        assert self.release.wait(5.0)
        if self.fail_first and self.calls == 1:
            raise RuntimeError("leader failed")
        return dict(FULL)


@pytest.fixture
def track(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "track.flac"
    path.write_bytes(b"\0" * 64)
    monkeypatch.setattr(windowed_compute, "analysis_span_s", lambda p, a, s: (48.0, 48.0))
    monkeypatch.setattr(
        windowed_compute, "load_track_audio",
        lambda p, a=None, s=None, *, total_s=None: (np.zeros((2, 100), np.float32), 22050, []),
    )
    monkeypatch.setattr(analysis_flight, "analysis_budget", AnalysisBudget(capacity_minutes=2.0))
    return path


def _start(analyzer, path, results, **kwargs) -> threading.Thread:
    t = threading.Thread(
        target=lambda: results.append(windowed_compute.compute_windowed_fingerprint(analyzer, path, **kwargs)),
        daemon=True,
    )
    t.start()
    return t


def test_overlapping_calls_for_one_file_run_one_analysis(track):
    analyzer, results = _GatedAnalyzer(), []
    leader = _start(analyzer, track, results)
    assert analyzer.entered.wait(2.0)
    follower = _start(analyzer, track, results)
    time.sleep(0.3)  # parked on the leader's flight
    analyzer.release.set()
    leader.join(2.0)
    follower.join(2.0)

    assert analyzer.calls == 1
    assert results == [FULL, FULL]
    assert results[0] is not results[1]  # each caller owns its copy
    assert analysis_flight.analysis_flights.in_flight() == 0


def test_a_waiting_follower_holds_no_gate_reservation(track):
    analyzer, results = _GatedAnalyzer(), []
    leader = _start(analyzer, track, results)
    assert analyzer.entered.wait(2.0)
    budget = analysis_flight.analysis_budget
    follower = _start(analyzer, track, results)
    time.sleep(0.3)

    assert budget._in_flight == pytest.approx(0.8)  # the leader's 48 s only

    analyzer.release.set()
    leader.join(2.0)
    follower.join(2.0)
    assert budget._in_flight == pytest.approx(0.0)


def test_a_follower_whose_leader_failed_analyses_the_file_itself(track):
    analyzer, results = _GatedAnalyzer(fail_first=True), []
    leader = _start(analyzer, track, results)
    assert analyzer.entered.wait(2.0)
    follower = _start(analyzer, track, results)
    time.sleep(0.3)
    analyzer.release.set()
    leader.join(2.0)
    follower.join(2.0)

    assert analyzer.calls == 2
    assert sorted(results, key=lambda r: r is None) == [FULL, None]


def test_a_cancelled_follower_returns_none_and_the_leader_finishes(track):
    analyzer, results, stop = _GatedAnalyzer(), [], threading.Event()
    leader = _start(analyzer, track, results)
    assert analyzer.entered.wait(2.0)
    follower = _start(analyzer, track, results, should_stop=stop.is_set)
    time.sleep(0.3)
    stop.set()
    follower.join(2.0)
    assert results == [None]

    analyzer.release.set()
    leader.join(2.0)
    assert results == [None, FULL]
    assert analyzer.calls == 1


def test_reuse_returns_a_result_stored_while_the_caller_queued(track):
    analyzer = _GatedAnalyzer()
    stored = dict(FULL, lufs=-9.0)

    result = windowed_compute.compute_windowed_fingerprint(analyzer, track, reuse=lambda: stored)

    assert result == stored
    assert analyzer.calls == 0


def test_the_library_worker_rereads_the_sidecar_once_admitted(track):
    """The worker checks the sidecar first; a play that wrote it meanwhile spares the analysis."""
    extractor = FingerprintExtractor(Mock(upsert=Mock(return_value=True)), use_sidecar_files=True)
    analyzer = _GatedAnalyzer()
    extractor.analyzer = analyzer
    sidecar_reads = iter([None, dict(FULL)])  # missing at the first check, written by the play since
    extractor._load_sidecar_fingerprint = lambda track_id, path: next(sidecar_reads)
    extractor._write_sidecar = Mock()

    assert extractor.extract_and_store(7, str(track)) is True

    assert analyzer.calls == 0
    stored = extractor.fingerprint_repo.upsert.call_args.args[1]
    assert stored["lufs"] == FULL["lufs"]
