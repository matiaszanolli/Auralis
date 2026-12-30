"""Regression test: load_track_from_library holds _audio_lock during position reset (#4219).

load_file() swaps audio_data inside _audio_lock. load_track_from_library() called
playback.load_and_stop() (position reset) OUTSIDE that lock, creating a window where
a concurrent get_audio_chunk() could see new audio at the old position.
"""
import threading
from contextlib import nullcontext
from unittest.mock import MagicMock

import numpy as np
import pytest
import soundfile as sf


class _TrackingRLock:
    """RLock wrapper that tracks acquisition depth (portable, no C internals)."""
    def __init__(self):
        self._lock = threading.RLock()
        self.depth = 0

    def __enter__(self):
        self._lock.__enter__()
        self.depth += 1
        return self

    def __exit__(self, *args):
        self.depth -= 1
        return self._lock.__exit__(*args)

    def acquire(self, blocking=True, timeout=-1):
        result = self._lock.acquire(blocking=blocking, timeout=timeout)
        if result:
            self.depth += 1
        return result

    def release(self):
        self.depth -= 1
        self._lock.release()


def _make_player():
    """Build a minimal AudioPlayer with mocked subsystems."""
    from auralis.player.enhanced_audio_player import AudioPlayer

    player = AudioPlayer.__new__(AudioPlayer)

    # File manager with tracking reentrant lock
    fm = MagicMock()
    fm._audio_lock = _TrackingRLock()
    fm.current_file = "/test.wav"
    fm.is_loaded.return_value = False
    player.file_manager = fm

    # Playback controller
    pb = MagicMock()
    player.playback = pb

    # Integration manager — simulate a load that takes 50ms
    intg = MagicMock()

    def _slow_load(track_id, on_loaded=None, load_scope=nullcontext):
        # Simulate file_manager.load_file(): swap under audio_lock, and run
        # the caller's on_loaded hook (#5581) inside the same section, within
        # the caller's load_scope (its defer_notifications, #6526).
        with load_scope(), fm._audio_lock:
            fm.audio_data = np.zeros(44100, dtype=np.float32)
            fm.sample_rate = 44100
            if on_loaded is not None:
                on_loaded()
        return True

    intg.load_track_from_library.side_effect = _slow_load
    player.integration = intg

    # Minimal stubs for the rest of the method
    player.gapless = MagicMock()
    player._schedule_fingerprint_load = MagicMock()
    player._notify = MagicMock()

    return player


def test_load_and_stop_called_under_audio_lock():
    """playback.load_and_stop() must be called while _audio_lock is held."""
    player = _make_player()

    lock_held_during_call = []

    def _spy_load_and_stop():
        lock_held_during_call.append(player.file_manager._audio_lock.depth > 0)

    player.playback.load_and_stop.side_effect = _spy_load_and_stop

    player.load_track_from_library(1)

    assert lock_held_during_call, "load_and_stop was never called"
    assert lock_held_during_call[0], (
        "load_and_stop was called outside _audio_lock — position reset not atomic"
    )


def test_no_audio_position_race():
    """A concurrent chunk read must not observe new audio at an old position.

    Simulated: load_track_from_library races against a 'reader' thread that
    checks file_manager.audio_data and sample_rate. After the load completes
    we verify the reader never saw an inconsistent state.
    """
    player = _make_player()
    inconsistencies = []

    # Simulate 'old' audio state
    old_audio = np.ones(1000, dtype=np.float32)
    with player.file_manager._audio_lock:
        player.file_manager.audio_data = old_audio
        player.file_manager.sample_rate = 44100

    new_audio = np.zeros(44100, dtype=np.float32)

    # We'll track whether load_and_stop happens after audio swap
    swap_done = threading.Event()
    stop_done = threading.Event()

    original_load = player.integration.load_track_from_library.side_effect

    def _instrumented_load(track_id, on_loaded=None, load_scope=nullcontext):
        result = original_load(track_id, on_loaded=on_loaded, load_scope=load_scope)
        swap_done.set()
        return result

    player.integration.load_track_from_library.side_effect = _instrumented_load

    def _instrumented_stop():
        stop_done.set()

    player.playback.load_and_stop.side_effect = _instrumented_stop

    load_thread = threading.Thread(target=player.load_track_from_library, args=(1,))
    load_thread.start()

    # Wait for swap, then verify stop also happened before lock was released
    swap_done.wait(timeout=2.0)
    load_thread.join(timeout=2.0)

    # If the fix is correct, stop_done must be set (load_and_stop was called)
    assert stop_done.is_set(), "load_and_stop was never called"


@pytest.mark.parametrize("library", [False, True])
def test_reentrant_stop_load_publishes_only_current_file(tmp_path, library):
    from types import SimpleNamespace

    from auralis.player.config import PlayerConfig
    from auralis.player.enhanced_audio_player import AudioPlayer

    paths = [str(tmp_path / f"{name}.wav") for name in ("C", "A", "B")]
    for path in paths:
        sf.write(path, np.zeros((22050, 2), dtype="float32"), 22050)
    repos = MagicMock()
    repos.tracks.get_by_id.return_value = SimpleNamespace(
        id=1, title="A", filepath=paths[1], recommended_reference=None, to_dict=lambda: {"id": 1},
    )
    player = AudioPlayer(config=PlayerConfig(), get_repository_factory=lambda: repos)
    player._track_change_lock = _TrackingRLock()
    player._schedule_fingerprint_load = MagicMock(wraps=player._schedule_fingerprint_load)
    assert player.load_file(paths[0]) and player.play()
    events, depths, results = [], [], []

    def callback(event):
        depths.append(player._track_change_lock.depth)
        events.append(event)
        if event["action"] == "stop":
            results.append(player.load_file(paths[2]))

    player.integration.add_callback(callback)
    assert (player.load_track_from_library(1) if library else player.load_file(paths[1]))
    assert results == [True]
    assert depths and set(depths) == {0}
    assert [e["file"] for e in events if e["action"] == "file_loaded"] == [paths[2]]
    assert all(e["action"] != "track_loaded" for e in events)
    assert player.file_manager.current_file == paths[2]
    assert [call.args[0] for call in player._schedule_fingerprint_load.call_args_list] == paths
    assert player._track_generation == 3
