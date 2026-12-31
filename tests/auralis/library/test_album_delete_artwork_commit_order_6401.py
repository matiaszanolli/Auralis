"""delete_artwork() unlinks the file only after the DB clear commits (#6401)."""

import pytest
from auralis.library.artwork import ArtworkExtractor
from auralis.library.models import Album


def _seed(album_repository, tmp_path):
    artwork = tmp_path / "album_1_cover.jpg"
    artwork.write_bytes(b"cover")
    album_repository.artwork_extractor = ArtworkExtractor(str(tmp_path))
    with album_repository._session_scope() as session:
        album = Album(title="Commit Order", artwork_path=str(artwork))
        session.add(album)
        session.commit()
        return album.id, artwork


def test_failed_commit_keeps_artwork_file_and_path(album_repository, tmp_path, monkeypatch):
    album_id, artwork = _seed(album_repository, tmp_path)
    real_factory = album_repository.session_factory

    def failing_factory():
        session = real_factory()
        session.commit = lambda: (_ for _ in ()).throw(RuntimeError("database locked"))
        return session

    monkeypatch.setattr(album_repository, "session_factory", failing_factory)

    with pytest.raises(RuntimeError, match="database locked"):
        album_repository.delete_artwork(album_id)

    assert artwork.exists()
    with real_factory() as session:
        assert session.get(Album, album_id).artwork_path == str(artwork)


def test_successful_delete_removes_file_after_commit(album_repository, tmp_path):
    album_id, artwork = _seed(album_repository, tmp_path)

    assert album_repository.delete_artwork(album_id) is True

    assert not artwork.exists()
    assert album_repository.get_by_id(album_id).artwork_path is None
