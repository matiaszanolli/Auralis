"""GET /api/playlists/{id} serializes and encodes its track list off the event loop (#6455).

A playlist may hold 50,000 tracks and the detail route is not paged ("play playlist" needs every
track), so the per-track to_dict(), the PlaylistDetailResponse validation and the JSON encoding
(about a second of CPU at 20,000 tracks) ran on the event loop, stalling WebSocket audio sends and
heartbeats. They now run in one worker thread and the route returns the encoded body.
"""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from routers.playlists import create_playlists_router  # noqa: E402

from auralis.library.database import LibraryDatabase  # noqa: E402
from auralis.library.models import Track  # noqa: E402


@pytest.fixture
def api(tmp_path):
    db = LibraryDatabase(database_path=str(tmp_path / "library.db"))
    repos = db.repositories
    manager = Mock()
    manager.broadcast = AsyncMock()
    app = FastAPI()
    app.include_router(create_playlists_router(lambda: repos, manager))
    playlist = repos.playlists.create("Mix")
    session = db.get_session()
    try:
        tracks = [Track(title=f"T{i}", filepath=f"/m/{i}.flac", filepath_key=f"/m/{i}.flac") for i in range(3)]
        session.add_all(tracks)
        session.commit()
        track_ids = [t.id for t in tracks]
    finally:
        session.close()
    for track_id in reversed(track_ids):
        repos.playlists.add_track(playlist.id, track_id)
    yield TestClient(app), playlist.id, track_ids
    db.engine.dispose()


def _on_event_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def test_track_serialization_runs_off_the_event_loop(api):
    client, playlist_id, track_ids = api
    calls_on_loop: list[bool] = []
    real_to_dict = Track.to_dict

    def recording_to_dict(self):
        calls_on_loop.append(_on_event_loop())
        return real_to_dict(self)

    with patch.object(Track, "to_dict", recording_to_dict):
        response = client.get(f"/api/playlists/{playlist_id}")

    assert response.status_code == 200
    assert calls_on_loop == [False] * len(track_ids)


def test_the_body_keeps_the_schema_order_and_hides_filepath(api):
    client, playlist_id, track_ids = api

    response = client.get(f"/api/playlists/{playlist_id}")

    assert response.headers["content-type"] == "application/json"
    body = json.loads(response.content)
    assert body["id"] == playlist_id
    assert [track["id"] for track in body["tracks"]] == list(reversed(track_ids))
    assert all("filepath" not in track for track in body["tracks"])  # #3205, via the response model


def test_a_missing_playlist_is_still_a_404(api):
    client, _, _ = api

    assert client.get("/api/playlists/9999").status_code == 404
