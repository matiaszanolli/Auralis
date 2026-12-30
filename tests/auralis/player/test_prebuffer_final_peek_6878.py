"""The prebuffer worker's final match and store share one update_lock (#6878).

A queue edit's ``on_queue_changed()`` invalidates under ``update_lock``. When the
worker peeked the queue outside that lock, the edit could clear the buffer and
arm a re-arm between the peek and the store, leaving the stale buffer visible to
``advance_with_prebuffer`` (which then fell back to a blocking decode) until the
next pass rewrote it. The final peek and the store now happen under one lock
hold.
"""

import threading
from unittest.mock import MagicMock

import numpy as np


class _TrackingLock:
    """Minimal RLock wrapper that records how many holders are inside."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.depth = 0

    def __enter__(self) -> "_TrackingLock":
        self._lock.acquire()
        self.depth += 1
        return self

    def __exit__(self, *args: object) -> None:
        self.depth -= 1
        self._lock.release()

    def acquire(self, *args: object, **kwargs: object) -> bool:
        return self._lock.acquire(*args, **kwargs)

    def release(self) -> None:
        self._lock.release()


def test_final_peek_runs_inside_update_lock(gapless_playback_engine):
    engine = gapless_playback_engine
    engine.prebuffer_enabled = True
    engine.update_lock = _TrackingLock()
    engine._load_audio = MagicMock(
        side_effect=lambda path: (np.zeros(512, dtype=np.float32), 44100)
    )
    entry = {"id": 1, "file_path": "/t1.wav"}
    depths: list[int] = []

    def peek():
        depths.append(engine.update_lock.depth)
        return entry

    engine.queue = MagicMock()
    engine.queue.peek_next_track.side_effect = peek

    engine.start_prebuffering()
    engine.prebuffer_thread.join(timeout=5)

    assert not engine.prebuffer_thread.is_alive()
    assert depths == [0, 1]
    assert engine.next_track_info == entry
    assert engine.next_track_buffer is not None
