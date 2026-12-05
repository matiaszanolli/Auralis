"""
AudioFileManager - Handles audio file I/O operations

Responsibilities:
- Loading audio files (target and reference)
- Managing loaded audio data
- Providing audio chunks for playback
- Tracking the loaded file's native sample rate (``self.sample_rate``
  follows the file; no resampling — consumers that need rate-derived
  timing read it per chunk, #5729)
"""

import threading
from pathlib import Path
from typing import Callable, cast

import numpy as np

from ..io.loader import load
from ..utils.logging import error, info
from .lock_held_hooks import lock_held_hook
from auralis.dsp.constants import DEFAULT_SAMPLE_RATE


class AudioFileManager:
    """
    Manages audio file loading and data access.

    Decoupled from playback state, queue management, and processing.
    Only handles file I/O and audio data storage.
    """

    def __init__(self, sample_rate: int = DEFAULT_SAMPLE_RATE):
        self.sample_rate = sample_rate

        # Guards audio_data against concurrent read (playback thread) / write
        # (gapless prebuffer thread) races that cause IndexError on transition (#2423).
        self._audio_lock = threading.RLock()
        # Set by close() (player cleanup): no swap installs audio afterwards (#6528).
        self.closed = False

        # Audio data
        self.audio_data: np.ndarray | None = None
        self.current_file: str | None = None

        # Reference audio
        self.reference_data: np.ndarray | None = None
        self.reference_file: str | None = None

    def load_file(self, file_path: str, on_loaded: Callable[[], object] | None = None) -> bool:
        """
        Load an audio file for playback.

        Args:
            file_path: Path to the audio file
            on_loaded: Optional callback run inside the same ``_audio_lock``
                critical section as the buffer swap. Callers use it to reset
                playback state atomically with the new audio — without it, a
                concurrent ``get_audio_chunk()`` could observe the new track
                at the old position (#5581). Must not fire notifications
                outside a ``defer_notifications()`` scope opened by the caller, before this
                call: callbacks running under ``_audio_lock`` are the AB-BA deadlock that
                exists to prevent (#3781); a violation raises ``LockHeldNotificationError``
                instead of hanging (#6085).

        Returns:
            bool: True if successful
        """
        try:
            if not Path(file_path).exists():
                error(f"File not found: {file_path}")
                return False

            # Load outside the lock (I/O may be slow); then swap atomically.
            audio_data, loaded_sample_rate = load(file_path, "target")
            with self._audio_lock:
                if self.closed:  # cleanup() ran during the decode (#6528)
                    return False
                self.audio_data = audio_data
                self.current_file = file_path
                self.sample_rate = loaded_sample_rate
                if on_loaded is not None:
                    with lock_held_hook("on_loaded"):
                        on_loaded()

            info(f"Loaded audio file: {file_path}")
            info(f"Duration: {self.get_duration():.1f}s")
            info(f"Sample rate: {self.sample_rate} Hz")
            info(f"Channels: {self.get_channel_count()}")

            return True

        except Exception as e:
            error(f"Failed to load file {file_path}: {e}")
            return False

    def load_reference(self, file_path: str) -> np.ndarray | None:
        """
        Load a reference file for mastering.

        Args:
            file_path: Path to the reference audio file

        Returns:
            The loaded reference audio data, or None on failure.
        """
        try:
            if not Path(file_path).exists():
                error(f"Reference file not found: {file_path}")
                return None

            # Load outside the lock (I/O may be slow); then swap atomically.
            reference_data, ref_sample_rate = load(file_path, "reference")
            with self._audio_lock:
                self.reference_data = reference_data
                self.reference_file = file_path

            info(f"Reference loaded: {file_path}")
            info(f"Reference duration: {len(reference_data) / ref_sample_rate:.1f}s")

            # Return the local copy — avoids TOCTOU race reading self.reference_data
            # after releasing the lock (#3302).
            return reference_data

        except Exception as e:
            error(f"Failed to load reference {file_path}: {e}")
            return None

    def get_audio_chunk(
        self,
        start_position: int,
        chunk_size: int
    ) -> np.ndarray:
        """
        Get a chunk of audio data for playback.

        Args:
            start_position: Starting position in samples
            chunk_size: Number of samples to retrieve

        Returns:
            Audio chunk as numpy array (stereo, float32)
        """
        with self._audio_lock:
            # Hold the lock for the entire read-slice so the gapless engine
            # cannot replace audio_data between the len() check and the slice
            # (fixes the IndexError race described in #2423).
            if self.audio_data is None:
                return np.zeros((chunk_size, 2), dtype=np.float32)

            # Extract chunk
            end = min(start_position + chunk_size, len(self.audio_data))
            chunk = self.audio_data[start_position:end].copy()

        # Ensure stereo format
        if len(chunk.shape) == 1:
            chunk = np.column_stack([chunk, chunk])
        elif chunk.shape[1] == 1:
            chunk = np.column_stack([chunk[:, 0], chunk[:, 0]])

        # Pad if necessary
        if len(chunk) < chunk_size:
            padding = np.zeros((chunk_size - len(chunk), 2), dtype=np.float32)
            chunk = np.vstack([chunk, padding])

        return chunk

    def get_duration(self) -> float:
        """Get current audio duration in seconds"""
        with self._audio_lock:
            if self.audio_data is None:
                return 0.0
            return len(self.audio_data) / self.sample_rate

    def get_state_snapshot(self) -> tuple[bool, int, float, int]:
        """Atomically snapshot the parts of state needed for position reporting.

        Returns ``(is_loaded, sample_rate, duration_seconds, total_samples)``
        in a single ``_audio_lock`` critical section so callers don't race
        with `load_file()` / `clear_audio()` between reads (#3474).

        Without this helper, a reader doing
        ``if audio_data is None: ...; sr = sample_rate; dur = get_duration()``
        could see ``audio_data`` go None between the check and the later
        reads, producing inconsistent state or ZeroDivisionError.
        """
        with self._audio_lock:
            if self.audio_data is None:
                return (False, self.sample_rate, 0.0, 0)
            total = len(self.audio_data)
            return (True, self.sample_rate, total / self.sample_rate, total)

    def get_total_samples(self) -> int:
        """Get total number of samples in current audio"""
        with self._audio_lock:
            if self.audio_data is None:
                return 0
            return len(self.audio_data)

    def get_channel_count(self) -> int:
        """Get number of audio channels"""
        with self._audio_lock:
            if self.audio_data is None:
                return 0
            if len(self.audio_data.shape) == 1:
                return 1
            return cast(int, self.audio_data.shape[1])

    def is_loaded(self) -> bool:
        """Check if audio file is loaded"""
        with self._audio_lock:
            return self.audio_data is not None

    def clear_audio(self) -> None:
        """Clear loaded audio data"""
        with self._audio_lock:
            self.audio_data = None
            self.current_file = None

    def clear_reference(self) -> None:
        """Clear loaded reference data"""
        with self._audio_lock:
            self.reference_data = None
            self.reference_file = None

    def clear_all(self) -> None:
        """Clear all loaded audio"""
        self.clear_audio()
        self.clear_reference()

    def close(self) -> None:
        """Clear everything and refuse any later swap, in one hold of ``_audio_lock`` (#6528).

        AudioPlayer.cleanup() polled its abort flag once and then cleared the audio, so a load or
        advance from another thread that was past the poll, mid-decode, installed its buffer after
        the clear. Every swap checks ``closed`` inside this same lock and bails.

        A gapless advance refused here has already committed its queue step, and that is left as
        is on purpose: the queue lives only in this player, nothing persists or restores it, and
        close() runs only from the backend's shutdown and startup-rollback teardown
        (``config/startup/rollback.py``), after which the player is discarded. Undoing the step
        would need a shuffle-aware inverse of ``advance_if_next_matches`` for a state nobody reads.
        """
        with self._audio_lock:
            self.closed = True
            self.clear_all()
