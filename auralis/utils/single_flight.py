"""
Single-flight
~~~~~~~~~~~~~

One run of an expensive job per key, however many callers ask at once (#5258, #6504).

The first caller to claim a key is the leader and does the work; a caller that claims it while
the leader runs is a follower and waits for the leader's release. A leader may hand its result
to its followers through ``release()``. A follower of a leader that failed or was cancelled finds
no result and claims the key again itself, so no follower inherits the leader's failure.
Different keys never wait on each other.

Users: the backend's chunk renders (``chunk_single_flight.py``) and Tier-3 extraction
(``fingerprint_single_flight.py``), and the engine's file analysis (``analysis_flight.py``).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

# How often a waiting follower re-checks its own cancel predicate.
FOLLOWER_POLL_S = 0.1


@dataclass(eq=False)
class _Shared:
    """What a leader and its followers share: the release signal and the leader's result."""

    done: threading.Event = field(default_factory=threading.Event)
    result: Any = None


@dataclass(eq=False)
class Flight:
    """One claim on a key. ``leader`` is True for the caller that must do the work."""

    key: str
    leader: bool
    _shared: _Shared = field(default_factory=_Shared, repr=False)

    @property
    def result(self) -> Any:
        """The leader's result once it released, or None (no result, failed or cancelled)."""
        return self._shared.result

    def wait_for_leader(self, check_cancelled: Callable[[], None]) -> None:
        """Block until the leader releases, polling ``check_cancelled`` (raises to abandon)."""
        while not self._shared.done.wait(FOLLOWER_POLL_S):
            check_cancelled()


class SingleFlight:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._leaders: dict[str, Flight] = {}

    def claim(self, key: str) -> Flight:
        """Become the leader for ``key``, or get the running leader's flight to wait on."""
        with self._lock:
            running = self._leaders.get(key)
            if running is not None:
                return Flight(key, leader=False, _shared=running._shared)
            flight = Flight(key, leader=True)
            self._leaders[key] = flight
            return flight

    def release(self, flight: Flight, result: Any = None) -> None:
        """The leader is done (finished, cancelled or failed): publish ``result``, wake every follower."""
        with self._lock:
            if self._leaders.get(flight.key) is flight:
                del self._leaders[flight.key]
        flight._shared.result = result
        flight._shared.done.set()

    def in_flight(self) -> int:
        """Number of leaders in flight. Test introspection only: proves the map drains (#6611)."""
        with self._lock:
            return len(self._leaders)
