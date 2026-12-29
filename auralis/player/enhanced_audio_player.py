"""
Auralis Audio Player
~~~~~~~~~~~~~~~~~~~~

Real-time audio player with advanced DSP processing and library integration

Refactored from monolithic design into 5 focused components:
- PlaybackController: State machine (PLAYING, PAUSED, STOPPED, etc.)
- AudioFileManager: File I/O and audio data access
- QueueController: Queue and playlist management
- GaplessPlaybackEngine: Prebuffering and seamless transitions
- IntegrationManager: Library, callbacks, statistics

EnhancedAudioPlayer is the facade the backend drives; it owns these components.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import math
import threading
from collections.abc import Callable
from typing import Any

from ..analysis.fingerprint.fingerprint_service import FingerprintService
from ..utils.logging import info, warning
from .audio_file_manager import AudioFileManager
from .config import PlayerConfig
from .fingerprint_loader_mixin import PlayerFingerprintLoaderMixin
from .gapless_playback_engine import GaplessPlaybackEngine
from .integration_manager import IntegrationManager
from .playback_controller import PlaybackController, PlaybackState
from .player_callbacks_mixin import PlayerCallbacksMixin
from .player_file_loading_mixin import PlayerFileLoadingMixin
from .player_queue_navigation_mixin import PlayerQueueNavigationMixin
from .player_streaming_mixin import PlayerStreamingMixin
from .queue_controller import QueueController
from .realtime import RealtimeProcessor
_ADVANCE_JOIN_TIMEOUT_S = 2.0  # grace for the auto-advance thread to exit (#6642)


class AudioPlayer(
    PlayerFileLoadingMixin,
    PlayerQueueNavigationMixin,
    PlayerStreamingMixin,
    PlayerCallbacksMixin,
    PlayerFingerprintLoaderMixin,
):
    """
    Real-time audio player with advanced DSP and library integration.

    Facade coordinating the 5 components listed in the module docstring above,
    plus DSP profiles, gapless prebuffering, and RepositoryFactory-backed
    library integration.

    File loading, queue navigation, streaming/auto-advance,
    callbacks/introspection and fingerprint-scheduling are mixed in (see the imports
    above) rather than composed as separate objects, so existing code/tests
    that read or patch attributes like ``player._track_generation`` or
    ``player.position`` directly continue to work unchanged (#4249). This
    class itself keeps only ``__init__``, transport (play/pause/stop/seek),
    and cleanup — every method here or in a mixin touches ``_audio_lock``
    with the exact same acquisition order/scope as before the split.
    """

    def __init__(
        self,
        config: PlayerConfig | None = None,
        get_repository_factory: Callable[[], Any] | None = None,
    ) -> None:
        """
        Initialize the enhanced audio player with components.

        Args:
            config: Player configuration (PlayerConfig)
            get_repository_factory: Callable that returns RepositoryFactory instance (REQUIRED)
        """
        if config is None:
            config = PlayerConfig()

        # Validate required parameter
        if get_repository_factory is None:
            raise ValueError("get_repository_factory is required")

        self.config = config
        self.get_repository_factory = get_repository_factory

        # Initialize components
        self.playback = PlaybackController()
        self.file_manager = AudioFileManager(config.sample_rate)
        self.queue = QueueController(get_repository_factory)
        self.processor = RealtimeProcessor(config)
        self.gapless = GaplessPlaybackEngine(self.file_manager, self.queue)
        # Every queue edit — including the backend's, which go straight to
        # QueueController — re-validates the prebuffered next track (#5508).
        # #5583: on_queue_changed keeps the buffer when the edit left the
        # next track untouched (invalidate_prebuffer alone cleared it after
        # every edit and nothing re-armed it, forcing the blocking-decode
        # fallback on the next transition) and re-arms prebuffering when it
        # did change.
        self.queue.set_change_listener(self.gapless.on_queue_changed)
        self.integration = IntegrationManager(
            self.playback,
            self.file_manager,
            self.queue,
            self.processor,
            get_repository_factory,
        )

        # Fingerprinting service for adaptive mastering
        self.fingerprint_service = FingerprintService()
        self._current_fingerprint: dict[str, Any] | None = None
        # Protects _current_fingerprint against a background loader writing
        # concurrently with the playback thread reading it for adaptive DSP
        # parameters (fixes #2491).
        self._fingerprint_lock = threading.Lock()
        # Monotonic counter incremented on each track load; fingerprint
        # callbacks check their generation matches before applying (#3445).
        self._track_generation: int = 0

        # Control flags
        self.auto_advance = True
        self._auto_advancing = threading.Event()
        self._advance_generation = 0  # Monotonic counter for compare-and-clear (#3350)
        self._stop_requested = threading.Event()  # Prevents auto-advance after stop() (#3296)
        # #5240: the pause analogue of `_stop_requested`. next_track()/
        # previous_track() resume playback after a blocking transition; this
        # lets a pause() issued mid-transition override that resume. Set in
        # pause(), cleared in play(), checked before and after the resume.
        self._pause_requested = threading.Event()
        # #3694: the most recently spawned auto-advance thread, so cleanup()
        # can join it (an in-flight advance past its _stop_requested check
        # could otherwise call load_file() after cleanup() returns).
        self._advance_thread: threading.Thread | None = None
        # #3727: set by cleanup() before the join, so a thread outliving its timeout aborts too.
        self._cleanup_in_progress = threading.Event()
        self._track_change_lock = threading.RLock()  # outermost; see track_change.py (#6531)

        info("Enhanced AudioPlayer initialized (refactored architecture, RepositoryFactory support enabled, fingerprinting enabled)")

    # ========== Playback Control (delegates to PlaybackController) ==========

    def play(self) -> bool:
        """Start playback"""
        # The loaded test and the transition share one _audio_lock hold, so a cleanup() clearing
        # the audio in between cannot leave PLAYING with nothing loaded (#6528); notifications are
        # deferred past the lock (#3781).
        with self.playback.defer_notifications(), self.file_manager._audio_lock:
            if not self.file_manager.is_loaded():
                warning("No audio file loaded")
                return False
            started = self.playback.play()
        # #3669: clear the flags only AFTER play() succeeds: clearing first let a concurrent stop()
        # land in between, leaving PLAYING with _stop_requested set and auto-advance suppressed.
        if started:
            self._stop_requested.clear()
            self._pause_requested.clear()
        return started

    def pause(self) -> bool:
        """Pause playback"""
        # #5240: record the explicit pause so an in-flight resume
        # (next_track()/previous_track()) honors it.
        # #5588: set the flag BEFORE the transition, like stop(), so play()'s
        # clear wins every interleaving. A pause() that fails KEEPS it (#6309):
        # mid-skip the state is briefly STOPPED, and clearing it there dropped
        # the user's pause. It cannot go stale: only a navigation resume reads
        # it, and the only other way into PLAYING, play(), clears it.
        self._pause_requested.set()
        return self.playback.pause()

    def stop(self) -> bool:
        """Stop playback"""
        self._stop_requested.set()
        self._auto_advancing.clear()
        # Acquire _audio_lock first to match seek() lock ordering and prevent
        # race with get_audio_chunk() which holds _audio_lock and calls
        # playback.read_and_advance_if_playing() (issue #6889).
        with self.playback.defer_notifications(), self.file_manager._audio_lock:
            return self.playback.stop()

    def seek(self, position_seconds: float) -> bool:
        """
        Seek to a position in seconds.

        Args:
            position_seconds: Target position in seconds

        Returns:
            bool: True if successful
        """
        # NaN slips through the min/max clamp below (every comparison is False)
        # and int(nan) raises; inf is clamped there (#6130, #6312).
        if math.isnan(position_seconds):
            return False
        # #3713: hold `_audio_lock` across the ENTIRE seek: a gapless swap to a
        # shorter track mid-seek left the clamp on the old length (position past
        # the end -> silence + auto-advance). Nesting `_audio_lock ->
        # PlaybackController._lock` matches `get_audio_chunk`, so no inversion.
        #
        # #3781: `defer_notifications()` is the OUTER context manager (exits
        # last) so `playback.seek()`'s notify — which re-enters `_audio_lock`
        # via `IntegrationManager._on_playback_state_change` — fires only
        # after `_audio_lock` is released below, closing the deadlock against
        # `get_playback_info()`'s opposite `_position_lock` -> `_audio_lock`
        # order.
        with self.playback.defer_notifications(), self.file_manager._audio_lock:
            if not self.file_manager.is_loaded():
                warning("No audio file loaded")
                return False
            max_samples = self.file_manager.get_total_samples()
            sample_rate = self.file_manager.sample_rate
            # Clamp as a float before int(): int(inf) raised OverflowError (#6130).
            position_samples = int(min(max(position_seconds * sample_rate, 0.0), float(max_samples)))
            return self.playback.seek(position_samples, max_samples)

    @property
    def state(self) -> PlaybackState:
        """Get current playback state"""
        return self.playback.state

    def is_playing(self) -> bool:
        """Check if currently playing"""
        return self.playback.is_playing()

    # ========== Position ==========
    # test_no_direct_attribute_bypass inspects `type(player).__dict__["position"]`
    # directly (no MRO walk), so this property must live on this class itself.

    @property
    def position(self) -> int:
        """Get current position in samples"""
        return self.playback.position

    @position.setter
    def position(self, value: int) -> None:
        """Set position in samples — thread-safe via PlaybackController.seek()"""
        # Hold _audio_lock across the read-then-seek (#4141), like
        # AudioPlayer.seek(): a gapless transition between get_total_samples()
        # and playback.seek() could otherwise swap in a shorter track and leave
        # max_samples stale, seeking past the new track's end. RLock so the
        # nested get_total_samples() acquisition is safe.
        # #3781: defer_notifications() outer so seek()'s notify fires after
        # _audio_lock releases (see AudioPlayer.seek() for full rationale).
        with self.playback.defer_notifications(), self.file_manager._audio_lock:
            max_samples = self.file_manager.get_total_samples()
            self.playback.seek(value, max_samples)

    # ========== Cleanup ==========

    def cleanup(self) -> None:
        """Clean up resources"""
        # #3727: signal in-flight advance threads BEFORE stop() so the
        # _auto_advance_next early-bail (after the _stop_requested
        # check) sees the cleanup signal. Combined with the join below
        # this closes the timeout-path window left by #3694 alone.
        self._cleanup_in_progress.set()
        # #3438: bump the fingerprint generation counter so any in-flight
        # `_load_fingerprint_for_file` thread (spawned by the most recent
        # track load, still running because they're daemon threads) will
        # fail its `self._track_generation != generation` staleness check
        # under `_fingerprint_lock` and discard rather than write into the
        # freshly-cleaned processor. The existing #3719 lock discipline
        # handles the write-side; the cleanup-time bump just guarantees
        # there's always a newer generation to compare against post-stop.
        with self._fingerprint_lock:
            self._track_generation += 1
        self.stop()
        # #3694: wait for any in-flight auto-advance thread to finish before
        # clearing audio_data. _stop_requested was set by stop() above, but
        # an advance thread already past that gate can still call load_file()
        # and re-populate audio_data after clear_all(). Daemon=True saves us
        # at process exit, but tests that reuse the player (or assert on
        # post-cleanup state) need a deterministic barrier.
        # #4227: read _advance_thread under _audio_lock (it is written under the same lock in
        # PlayerStreamingMixin.get_audio_chunk()). A raw read can tear under free-threaded 3.14+,
        # skipping the join so an in-flight advance thread survives cleanup. Join outside the
        # lock so a slow thread can't deadlock against a writer holding _audio_lock.
        with self.file_manager._audio_lock:
            advance_thread = self._advance_thread
        if advance_thread is not None and advance_thread.is_alive():
            advance_thread.join(timeout=_ADVANCE_JOIN_TIMEOUT_S)
            if advance_thread.is_alive():
                warning("Auto-advance thread did not exit within cleanup timeout")
        self.file_manager.close()  # clears, and refuses a swap still in flight (#6528)
        self.gapless.cleanup()
        self.integration.cleanup()
        # Dispose the fingerprint service's self-created engine pool (#4501).
        try:
            self.fingerprint_service.close()
        except Exception:
            pass
        info("AudioPlayer cleanup completed")
