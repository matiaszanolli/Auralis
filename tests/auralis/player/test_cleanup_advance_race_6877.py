"""cleanup() racing an in-flight auto-advance cannot swap or touch closed state (#6877).

#6127 checked ``abort`` after the blocking decode, before the queue commit. A
cleanup() landing in the window after that poll (pre-commit or pre-swap) still
let the advance install audio and run ``on_swap``'s position reset, then let
``next_track`` schedule a fingerprint on a closed service. The swap re-checks
the abort predicate under ``_audio_lock``, ``on_swap`` and ``next_track`` bail
out on the cleanup flag, and ``_auto_advance_next`` does not report a finish
for an advance aborted by cleanup.
"""

import threading
from unittest.mock import MagicMock

import numpy as np

from auralis.player.enhanced_audio_player import AudioPlayer
from auralis.player.playback_controller import PlaybackController, PlaybackState


def test_abort_after_commit_prevents_install_and_on_swap(gapless_playback_engine):
    engine = gapless_playback_engine
    engine.queue = MagicMock()
    engine.queue.peek_next_track.return_value = {"id": 2, "file_path": "/next.wav"}
    engine.queue.advance_if_next_matches.return_value = True
    engine._load_track_audio = MagicMock(
        return_value=(np.ones(2048, dtype=np.float32), 44100)
    )
    poll_count = 0

    def cleanup_starts_after_commit_poll():
        nonlocal poll_count
        poll_count += 1
        return poll_count > 1

    swaps = []

    advanced = engine.advance_with_prebuffer(
        on_swap=lambda: swaps.append(True),
        abort=cleanup_starts_after_commit_poll,
    )

    assert advanced is False
    assert poll_count == 2
    assert swaps == []
    assert engine.file_manager.audio_data is None


def _cleanup_during_swap_player():
    player = AudioPlayer.__new__(AudioPlayer)
    player.playback = MagicMock()
    player.file_manager = MagicMock()
    player.file_manager._audio_lock = threading.RLock()
    player.file_manager.current_file = "/next.flac"
    player.file_manager.get_total_samples.return_value = 100
    player.integration = MagicMock()
    player._schedule_fingerprint_load = MagicMock()
    player._sync_current_track_from_queue = MagicMock()
    player._stop_requested = threading.Event()
    player._pause_requested = threading.Event()
    player._cleanup_in_progress = threading.Event()

    def fake_advance(on_swap=None, abort=None):
        player._cleanup_in_progress.set()
        if on_swap is not None:
            with player.file_manager._audio_lock:
                on_swap()
        return True

    player.gapless = MagicMock()
    player.gapless.advance_with_prebuffer.side_effect = fake_advance
    return player


def test_next_track_skips_post_swap_work_when_cleanup_started():
    player = _cleanup_during_swap_player()

    assert player.next_track() is False

    player.playback.seek.assert_not_called()
    player.integration.record_track_completion.assert_not_called()
    player._sync_current_track_from_queue.assert_not_called()
    player._schedule_fingerprint_load.assert_not_called()
    player.playback.play.assert_not_called()


def test_auto_advance_aborted_by_cleanup_does_not_announce_finish():
    player = AudioPlayer.__new__(AudioPlayer)
    player.playback = PlaybackController()
    player.playback.state = PlaybackState.PLAYING
    player.file_manager = MagicMock()
    player.file_manager._audio_lock = threading.RLock()
    player.integration = MagicMock()
    player._advance_generation = 0
    player._auto_advancing = threading.Event()
    player._auto_advancing.set()
    player._stop_requested = threading.Event()
    player._cleanup_in_progress = threading.Event()

    def cleanup_during_advance(completed: bool = False) -> bool:
        player._cleanup_in_progress.set()
        return False

    player.next_track = MagicMock(side_effect=cleanup_during_advance)

    player._auto_advance_next(0)

    player.next_track.assert_called_once_with(completed=True)
    player.integration._notify_callbacks.assert_not_called()
    assert player.playback.state is not PlaybackState.STOPPED
