"""PlaylistListResponse shares the paging envelope instead of re-declaring it (#6482)."""

import sys
from pathlib import Path

_BACKEND = str(Path(__file__).resolve().parents[2] / "auralis-web" / "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from routers.playlists_models import PlaylistListResponse  # noqa: E402
from schemas import PaginatedResponse  # noqa: E402


def test_playlist_list_extends_the_shared_envelope():
    assert issubclass(PlaylistListResponse, PaginatedResponse)
    own = set(PlaylistListResponse.__annotations__)
    assert own == {"playlists"}


def test_wire_keys_are_unchanged():
    body = PlaylistListResponse(playlists=[], total=0, limit=50, offset=0, has_more=False)
    assert set(body.model_dump()) == {"playlists", "total", "limit", "offset", "has_more"}
    schema = PlaylistListResponse.model_json_schema()
    assert set(schema["required"]) == {"total", "limit", "offset", "has_more"}
