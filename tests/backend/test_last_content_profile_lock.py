"""Regression tests for the unsynchronized _last_content_profiles write (#4341).

The chunk render wrote the module-global _last_content_profiles[preset] with
no lock, from asyncio.to_thread workers across concurrent streams. The visualizer endpoint
(get_last_content_profile) reads the same dict from the event-loop thread.
Both sites are now guarded by a dedicated module-level _last_content_profiles_lock.
"""

import shutil
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from auralis.io.saver import save as save_audio


def _create_test_audio(duration_seconds: float, sample_rate: int = 44100) -> np.ndarray:
    num_samples = int(duration_seconds * sample_rate)
    t = np.linspace(0, duration_seconds, num_samples, endpoint=False)
    audio = np.sin(2 * np.pi * 440 * t)
    return np.column_stack([audio, audio])


@pytest.fixture(autouse=True)
def _isolated_profiles():
    """Start every test from an empty module-global dict and restore it after.

    The dict outlives a test: a 'punchy' entry stored by one test was still
    there when the concurrent test's reader ran before its own writer, and
    read as a partial value (#6709)."""
    import core.chunk_content_profile as ccp

    with ccp._last_content_profiles_lock:
        saved = dict(ccp._last_content_profiles)
        ccp._last_content_profiles.clear()
    yield
    with ccp._last_content_profiles_lock:
        ccp._last_content_profiles.clear()
        ccp._last_content_profiles.update(saved)


class TestLockExists:
    def test_last_content_profiles_lock_is_a_threading_lock(self):
        import core.chunk_content_profile as ccp

        assert isinstance(ccp._last_content_profiles_lock, type(threading.Lock()))


class TestReadWriteGuarded:
    def test_get_last_content_profile_returns_none_for_unknown_preset(self):
        import core.chunk_content_profile as ccp

        assert ccp.get_last_content_profile("nonexistent-preset-xyz") is None

    def test_get_last_content_profile_returns_stored_dict(self):
        import core.chunk_content_profile as ccp

        with ccp._last_content_profiles_lock:
            ccp._last_content_profiles["punchy"] = {"loudness": -14.0}

        assert ccp.get_last_content_profile("PUNCHY") == {"loudness": -14.0}

    def test_concurrent_writes_and_reads_raise_nothing(self):
        """Mirrors the issue's test plan: concurrently invoke writes across
        two presets and read via get_last_content_profile; assert no
        exception and no partially-updated/cross-preset value."""
        import core.chunk_content_profile as ccp

        stop = threading.Event()
        errors: list[BaseException] = []

        def _writer(preset: str, profile: dict):
            while not stop.is_set():
                try:
                    with ccp._last_content_profiles_lock:
                        ccp._last_content_profiles[preset] = profile
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)
                    return

        def _reader(preset: str, expected_keys: set):
            for _ in range(500):
                try:
                    value = ccp.get_last_content_profile(preset)
                    if value is not None:
                        assert set(value.keys()) == expected_keys, (
                            f"cross-preset/partial value observed for {preset}: {value}"
                        )
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)
                    return

        profile_a = {"loudness": -14.0, "preset": "adaptive"}
        profile_b = {"loudness": -9.0, "preset": "punchy"}

        threads = [
            threading.Thread(target=_writer, args=("adaptive", profile_a)),
            threading.Thread(target=_writer, args=("punchy", profile_b)),
            threading.Thread(target=_reader, args=("adaptive", set(profile_a.keys()))),
            threading.Thread(target=_reader, args=("punchy", set(profile_b.keys()))),
        ]
        for t in threads:
            t.start()
        # Let readers run their fixed iteration count, then stop writers.
        threads[2].join(timeout=10)
        threads[3].join(timeout=10)
        stop.set()
        threads[0].join(timeout=10)
        threads[1].join(timeout=10)

        assert not errors, f"concurrent access raised: {errors}"


class TestEndToEndWriteSite:
    """The live render path (process_chunk -> render_chunk) populates the profile the
    /api/processing/parameters endpoint reads (#6468). It used to be written only by
    get_wav_chunk_path, which nothing in production called, so live playback left it empty."""

    @pytest.fixture
    def temp_audio_dir(self):
        temp_dir = Path(tempfile.mkdtemp())
        yield temp_dir
        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_process_chunk_populates_last_content_profile(self, temp_audio_dir, monkeypatch):
        import core.chunked_processor as cp
        import core.chunk_content_profile as ccp

        monkeypatch.setattr(ccp, "_last_content_profiles", {})
        audio = _create_test_audio(2.0)
        filepath = temp_audio_dir / "test_audio.wav"
        save_audio(str(filepath), audio, 44100, subtype='PCM_16')

        processor = cp.ChunkedAudioProcessor(
            track_id=1, filepath=str(filepath), preset="adaptive", intensity=1.0
        )
        processor.process_chunk(0)

        stored = ccp.get_last_content_profile("adaptive")
        assert isinstance(stored, dict) and stored
        assert stored == processor.processor.last_content_profile

    def test_a_dsp_fallback_does_not_publish_a_profile(self, monkeypatch):
        import core.chunk_content_profile as ccp
        from core.chunk_render_miss import render_chunk
        from unittest.mock import Mock

        monkeypatch.setattr(ccp, "_last_content_profiles", {})
        processor = Mock()
        processor.preset = "adaptive"
        processor.processor.last_content_profile = {"genre": "rock"}
        processor._dsp_fallback = "non-finite"
        processor._process_chunk_core.return_value = np.zeros((4410, 2), dtype=np.float32)
        processor._cancel_event = None
        processor._smooth_level_transition.side_effect = lambda chunk, _i: chunk

        render_chunk(processor, 0)

        assert ccp.get_last_content_profile("adaptive") is None
