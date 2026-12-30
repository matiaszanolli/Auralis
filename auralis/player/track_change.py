"""
One engine-level lock for every operation that changes the loaded track (#6531, the engine half of #6082).

The loaded track is several pieces written in separate critical sections: the audio buffer and
``current_file`` (swapped under ``_audio_lock``), ``current_track`` (under ``_position_lock``), the
queue pointer and the scheduled fingerprint. Two loads that overlapped (a double click, a load
racing ``next_track``) settled in decode-completion order, so the audio of one track could end up
with the ``current_track`` of the other, and two concurrent first ``add_to_queue`` calls selected
only one of them. Each track-changing method of ``AudioPlayer`` now runs holding the player's
``_track_change_lock``, an RLock taken outermost (before ``_audio_lock`` and every other player
lock), so one change completes before the next starts and nested calls (``previous_track`` ->
``load_track_from_library``) re-enter it.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import functools
import threading
from collections import deque
from collections.abc import Callable
from typing import Any, TypeVar, cast

_Method = TypeVar("_Method", bound=Callable[..., Any])


def _track_change_lock(player: Any) -> threading.RLock:
    """The player's lock; created on first use (dict.setdefault is atomic) for a player built bare."""
    state: dict[str, Any] = vars(player)
    lock: threading.RLock | None = state.get("_track_change_lock")
    if lock is None:
        lock = cast(threading.RLock, state.setdefault("_track_change_lock", threading.RLock()))
    return lock


_state = threading.local()


def after_track_change(method: _Method) -> _Method:
    """Deliver after the outermost change commits. Calls outside a change stay synchronous."""
    @functools.wraps(method)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        pending = getattr(_state, "pending", None)
        if pending is None:
            return method(*args, **kwargs)
        pending.append(functools.partial(method, *args, **kwargs))

    return cast(_Method, wrapper)


def after_stop(work: Callable[[], None]) -> None:
    """Run library bookkeeping after stop delivery, serialized with subsequent swaps."""
    owner = getattr(_state, "owner", None)
    if owner is None:
        work()
        return
    audio = owner.file_manager.audio_data

    @after_track_change
    @serialised_track_change
    def publish(player: Any) -> None:
        if player.file_manager.audio_data is audio:
            work()

    publish(owner)


def _drain(player: Any, generation: int, pending: list[Callable[[], None]]) -> None:
    # A callback can synchronously load another track. Append its events behind
    # the current delivery, dropping the old track's remaining publications.
    queue = getattr(_state, "queue", None)
    if queue is not None:
        queue.append((player, generation, pending))
        return
    queue = _state.queue = deque([(player, generation, pending)])
    try:
        while queue:
            owner, version, callbacks = queue.popleft()
            for callback in callbacks:
                if getattr(owner, "_track_generation", 0) != version:
                    break
                callback()
    finally:
        del _state.queue


def serialised_track_change(method: _Method) -> _Method:
    """Run ``method`` holding its player's ``_track_change_lock``; never call it under ``_audio_lock``."""

    @functools.wraps(method)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        if hasattr(_state, "pending"):
            with _track_change_lock(self):
                return method(self, *args, **kwargs)
        pending: list[Callable[[], None]] = []
        _state.pending = pending
        _state.owner = self
        try:
            with _track_change_lock(self):
                try:
                    return method(self, *args, **kwargs)
                finally:
                    generation = getattr(self, "_track_generation", 0)
        finally:
            del _state.pending, _state.owner
            _drain(self, generation, pending)

    return cast(_Method, wrapper)
