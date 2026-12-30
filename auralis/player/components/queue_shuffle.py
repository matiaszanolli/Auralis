"""
Shuffle / unshuffle for QueueManager (split from queue_manager.py, #5836): the
pre-shuffle snapshot and the one place that invalidates it.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import random
import threading
from typing import Any
from collections.abc import Callable


class ShuffleMixin:
    """Snapshot-backed shuffle; ``tracks`` and ``_lock`` belong to QueueManager."""

    tracks: list[dict[str, Any]]
    current_index: int
    _lock: "threading.RLock"
    _pre_shuffle_tracks: list[dict[str, Any]] | None
    _pre_shuffle_index: int
    _order_version: int

    # Provided by QueueManager itself; shared with QueueNavigationMixin's host.
    _get_current_track_unlocked: "Callable[[], dict[str, Any] | None]"

    def _invalidate_shuffle_snapshot_unlocked(self) -> None:
        """
        Drop the pre-shuffle snapshot (caller must hold self._lock).

        #4525: any mutation of self.tracks while shuffled makes the snapshot
        stale — restoring it in unshuffle() would silently discard the
        mutation. Declining to restore (unshuffle() returns False once the
        snapshot is None) is safer than resurrecting/dropping tracks.
        """
        self._order_version += 1
        self._pre_shuffle_tracks = None
        self._pre_shuffle_index = -1

    def shuffle(self) -> None:
        """Shuffle the queue, keeping the current track in place"""
        with self._lock:
            if len(self.tracks) <= 1:
                return

            # Keep the first snapshot across repeated shuffles. A list edit
            # invalidates it, allowing the next shuffle to snapshot again (#5315).
            if self._pre_shuffle_tracks is None:
                self._pre_shuffle_tracks = list(self.tracks)
                self._pre_shuffle_index = self.current_index

            current_track = self._get_current_track_unlocked()

            # Shuffle all tracks
            random.shuffle(self.tracks)
            self._order_version += 1

            # Move the current track to the front, found by identity not 'id': set_queue entries
            # are {'filepath': ...} with no id, so the id lookup never matched (#5564).
            if current_track is not None:
                for i, track in enumerate(self.tracks):
                    if track is current_track:
                        self.tracks[0], self.tracks[i] = self.tracks[i], self.tracks[0]
                        self.current_index = 0
                        break

    def unshuffle(self) -> bool:
        """Restore the pre-shuffle queue order. Returns True if restored."""
        with self._lock:
            if self._pre_shuffle_tracks is None:
                return False

            current_track = self._get_current_track_unlocked()

            self.tracks = self._pre_shuffle_tracks
            self._order_version += 1
            self.current_index = self._pre_shuffle_index

            # If the current track moved, find it in the restored order (by identity, #5564)
            if current_track is not None:
                for i, track in enumerate(self.tracks):
                    if track is current_track:
                        self.current_index = i
                        break

            self._pre_shuffle_tracks = None
            self._pre_shuffle_index = -1
            return True
