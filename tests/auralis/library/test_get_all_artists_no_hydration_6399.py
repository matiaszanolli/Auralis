"""get_all_artists() returns scalar artist rows without hydrating tracks (#6399)."""

import pytest
from sqlalchemy.orm.exc import DetachedInstanceError


def test_get_all_artists_loads_no_relationship_collections(
    artist_repository, track_repository, tmp_path
):
    track_file = tmp_path / "t.flac"
    track_file.write_bytes(b"\0")
    track = track_repository.add({
        "title": "T",
        "filepath": str(track_file),
        "duration": 1.0,
        "sample_rate": 44100,
        "channels": 2,
        "format": "FLAC",
        "artists": ["Untouched Artist"],
        "album": "Untouched Album",
    })
    assert track is not None

    artists = artist_repository.get_all_artists()

    artist = next(a for a in artists if a.name == "Untouched Artist")
    assert artist.id is not None
    assert "tracks" not in vars(artist)
    assert "albums" not in vars(artist)
    with pytest.raises(DetachedInstanceError):
        _ = artist.tracks
