"""Malformed .25d cache files are misses, not exceptions (#6390)."""

from pathlib import Path

import pytest

from auralis.analysis.fingerprint.fingerprint_storage import FingerprintStorage


@pytest.fixture
def audio(tmp_path):
    path = tmp_path / "track.wav"
    path.write_bytes(b"fake audio")
    return path


@pytest.fixture
def cache_dir(tmp_path, monkeypatch):
    cache = tmp_path / "fingerprints"
    cache.mkdir()
    monkeypatch.setattr(FingerprintStorage, "_get_cache_dir", staticmethod(lambda: cache))
    return cache


@pytest.mark.parametrize(
    "payload",
    [
        b"\xff\xfe\x00\x80",
        b"[1, 2]",
        b"null",
        b'"just a string"',
    ],
)
def test_malformed_entries_make_load_none_and_is_valid_false(payload, audio, cache_dir):
    cache_key = FingerprintStorage._get_cache_key(audio)
    (cache_dir / f"{cache_key}.25d").write_bytes(payload)

    assert FingerprintStorage.load(audio) is None
    assert FingerprintStorage.is_valid(audio) is False
