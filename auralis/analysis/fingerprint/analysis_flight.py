"""
Analysis flight
~~~~~~~~~~~~~~~

One whole-file fingerprint analysis per file, however many producers ask at once (#6504).

The library fingerprint worker, the play path's Tier-3 extraction and the player's fingerprint
service all analyse through ``compute_windowed_fingerprint``. The backend's
``fingerprint_single_flight`` only joined callers of the target service, so a play racing the
background queue on an unscanned track decoded and analysed the same file twice.

``analysis_turn`` replaces a bare ``analysis_budget.reserve()``: the flight is claimed only once the
gate has admitted the caller, so an interactive caller keeps its place ahead of the background
queue and never waits on a job still queued behind it. A follower gives its reservation back
before it waits and is handed the leader's result. ``reuse`` lets a caller that queued at the gate
pick up a result another producer stored meanwhile (the worker re-reads the ``.25d`` sidecar).
Calls that do not overlap share nothing: there is no result cache here.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import copy
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from auralis.utils.single_flight import Flight, SingleFlight

from .analysis_budget import AnalysisCancelled, analysis_budget

analysis_flights = SingleFlight()


@dataclass
class AnalysisTurn:
    """``shared`` is a finished fingerprint to return as is; otherwise this caller analyses."""

    shared: dict[str, Any] | None = None
    published: dict[str, Any] | None = None

    def publish(self, fingerprint: dict[str, Any] | None) -> dict[str, Any] | None:
        """Hand ``fingerprint`` to any followers waiting on this analysis, and return it."""
        self.published = fingerprint
        return fingerprint


def file_key(audio_path: Path) -> str | None:
    """The file's identity: a replaced file is a different key (#6558). None when it can't be stat()ed."""
    try:
        stat = audio_path.stat()
        return f"{audio_path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}"
    except OSError:
        return None


def _cancel_check(should_stop: Callable[[], bool] | None) -> Callable[[], None]:
    def check() -> None:
        if should_stop is not None and should_stop():
            raise AnalysisCancelled("abandoned while waiting for another caller's analysis")
    return check


@contextmanager
def analysis_turn(
    key: str | None,
    span_minutes: float,
    *,
    interactive: bool,
    should_stop: Callable[[], bool] | None,
    reuse: Callable[[], dict[str, Any] | None] | None = None,
) -> Iterator[AnalysisTurn]:
    """Admit the caller through the analysis gate, then lead the analysis of ``key`` or share it.

    ``key`` None (pre-loaded audio, or an unreadable file) skips the flight. Raises
    ``AnalysisCancelled`` when ``should_stop`` fires while waiting at the gate or on a leader.
    """
    while True:
        with analysis_budget.reserve(span_minutes, interactive=interactive, should_stop=should_stop):
            # Re-check cancel after admission (#6824): an abandoned stream init
            # must not decode or analyse after the gate admits it. The gate
            # only checks should_stop while waiting; once admitted the analysis
            # body runs to completion.
            if should_stop is not None and should_stop():
                raise AnalysisCancelled("stream abandoned after budget admission")
            existing = reuse() if reuse is not None else None
            flight = analysis_flights.claim(key) if existing is None and key is not None else None
            if existing is not None or flight is None or flight.leader:
                yield from _lead(flight, existing)
                return
        if (shared := _follow(flight, should_stop)) is not None:
            yield AnalysisTurn(shared=shared)
            return
        # The leader failed or was cancelled: queue again and claim the key ourselves.


def _lead(flight: Flight | None, existing: dict[str, Any] | None) -> Iterator[AnalysisTurn]:
    turn = AnalysisTurn(shared=existing)
    try:
        yield turn
    finally:
        if flight is not None:
            analysis_flights.release(flight, turn.published)


def _follow(flight: Flight, should_stop: Callable[[], bool] | None) -> dict[str, Any] | None:
    """Wait outside the gate for the leader; a copy of its fingerprint, or None if it produced none."""
    flight.wait_for_leader(_cancel_check(should_stop))
    result = flight.result
    return copy.deepcopy(result) if result is not None else None
