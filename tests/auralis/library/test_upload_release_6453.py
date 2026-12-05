"""Removing a track frees the upload file it owns, so the upload quota can be released (#6453).

POST /api/files/upload stops accepting files once ``uploads_dir()`` holds MAX_UPLOAD_DIR_BYTES, but
nothing ever deleted from that directory: track deletion, the prunes and the library reset removed
rows only. Every removal path now unlinks a removed track's file when it lies in the uploads
directory, after the transaction commits.
"""

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[3] / "auralis-web" / "backend"))

from auralis.library.data_dir import uploads_dir  # noqa: E402
from auralis.library.repositories.track_deletion import delete_tracks_by_ids  # noqa: E402
from routers.files_upload_budget import UploadBudget  # noqa: E402


@pytest.fixture
def uploads(tmp_path, monkeypatch):
    monkeypatch.setenv("AURALIS_DATA_DIR", str(tmp_path / "data"))
    directory = uploads_dir()
    directory.mkdir(parents=True)
    return directory


def _add(db, path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * 1000)
    track = db.tracks.add({
        "title": path.stem, "filepath": str(path), "duration": 1.0,
        "sample_rate": 44100, "channels": 2, "format": "WAV",
    })
    assert track is not None
    return int(track.id)


def test_deleting_an_uploaded_track_unlinks_its_file_and_frees_the_quota(library_database, uploads):
    uploaded = uploads / "a.wav"
    track_id = _add(library_database, uploaded)
    budget = lambda: UploadBudget(10_000, 1500, uploads)  # noqa: E731 - a fresh request each time
    assert asyncio.run(budget().admit_storage(1000)) is False

    assert library_database.tracks.delete(track_id) is True

    assert not uploaded.exists()
    assert asyncio.run(budget().admit_storage(1000)) is True


@pytest.mark.usefixtures("uploads")
def test_a_track_outside_the_uploads_directory_keeps_its_file(library_database, tmp_path):
    own_file = tmp_path / "Music" / "song.wav"
    track_id = _add(library_database, own_file)

    assert library_database.tracks.delete(track_id) is True

    assert own_file.exists()


def test_library_reset_unlinks_the_uploads_its_tracks_own(library_database, uploads, tmp_path):
    first, second = uploads / "a.wav", uploads / "b.wav"
    unowned = uploads / "not-a-track.wav"
    unowned.write_bytes(b"\0")
    own_file = tmp_path / "Music" / "song.wav"
    for path in (first, second, own_file):
        _add(library_database, path)

    library_database.repositories.reset_library()

    assert not first.exists() and not second.exists()
    assert own_file.exists()
    assert unowned.exists()  # no row released it


def test_a_rolled_back_removal_keeps_the_file(library_database, uploads):
    uploaded = uploads / "a.wav"
    track_id = _add(library_database, uploaded)

    with library_database.SessionLocal() as session:
        assert delete_tracks_by_ids(session, [track_id]) == 1
        session.rollback()
        session.commit()  # a later commit in the same session must not unlink it either

    assert uploaded.exists()
    assert library_database.tracks.get_by_id(track_id) is not None
