"""The fingerprint loaders share one duration probe (#6393)."""

from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from auralis.analysis.fingerprint import windowed_loading, windows
from auralis.analysis.fingerprint.fingerprint_service import FingerprintService
from auralis.analysis.fingerprint.schema import DIMENSION_NAMES


def test_probe_duration_s_reads_a_wav_header(tmp_path):
    import soundfile as sf

    path = tmp_path / "one_second.wav"
    sf.write(str(path), np.zeros(44100, dtype=np.float32), 44100)

    assert windows.probe_duration_s(path) == pytest.approx(1.0, abs=1e-3)


def test_probe_duration_s_reads_an_ffmpeg_container_header(tmp_path, monkeypatch):
    path = tmp_path / "track.mp3"
    path.write_bytes(b"fake mp3")
    monkeypatch.setattr(
        "auralis.io.loaders.ffmpeg_probe._probe_audio",
        lambda p: {"duration": 42.5, "sample_rate": 44100},
    )

    assert windows.probe_duration_s(path) == pytest.approx(42.5)


def test_both_window_loaders_use_the_shared_probe(tmp_path, monkeypatch):
    calls = []

    def fake_probe(path):
        calls.append(path)
        return 120.0

    monkeypatch.setattr(windowed_loading, "probe_duration_s", fake_probe)
    monkeypatch.setattr(
        windowed_loading, "_decode_window", lambda *a, **k: np.zeros((1, 8), dtype=np.float32)
    )
    monkeypatch.setattr(windowed_loading, "decode_probes", lambda *a, **k: [])
    monkeypatch.setattr(
        "auralis.io.loaders.ffmpeg_probe._probe_audio",
        lambda p: (_ for _ in ()).throw(AssertionError("inline ffprobe still called")),
    )
    path = tmp_path / "track.mp3"

    windowed_loading.load_ffmpeg_windows(path)

    assert calls == [path]


def test_librosa_window_loader_uses_the_shared_probe(tmp_path, monkeypatch):
    import librosa

    calls = []

    def fake_probe(path):
        calls.append(path)
        return 120.0

    monkeypatch.setattr(windowed_loading, "probe_duration_s", fake_probe)
    monkeypatch.setattr(windowed_loading, "decode_probes", lambda *a, **k: [])
    monkeypatch.setattr(
        librosa,
        "load",
        lambda *a, **k: (np.zeros((1, 8), dtype=np.float32), 22050),
    )
    path = tmp_path / "track.wav"

    windowed_loading.load_librosa_windows(path)

    assert calls == [path]


def test_get_or_compute_preloaded_audio_uses_last_axis_duration(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "auralis.analysis.fingerprint.fingerprint_service.FingerprintStorage",
        MagicMock(),
    )
    service = FingerprintService.__new__(FingerprintService)
    service._load_from_database = MagicMock(return_value=None)
    service._load_from_file_cache = MagicMock(return_value=None)
    service._save_to_database = MagicMock()
    fingerprint = {name: 0.5 for name in DIMENSION_NAMES}
    service._compute_fingerprint = MagicMock(return_value=fingerprint)
    audio = np.zeros((2, 44100), dtype=np.float32)

    service.get_or_compute(tmp_path / "track.wav", audio=audio, sr=44100)

    saved = service._compute_fingerprint.return_value
    assert saved["_metadata"] == {"sample_rate": 44100, "duration": pytest.approx(1.0)}
