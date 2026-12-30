"""
Playlist list / read / create / update / delete handlers (split from playlists.py, #5831).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from fastapi import Depends, Path, Response
from auralis.library.repositories.playlist_ordering_mixin import order_revision
from typing import Annotated, Any
from websocket.outbound_messages import broadcast_typed
import asyncio

from .dependencies import with_error_handling
from .errors import BadRequestError, InternalServerError, NotFoundError
from .pagination import limit_query, offset_query, paginated
from .playlists_deps import _get_connection_manager, _repo_deps
from .playlists_models import CreatePlaylistRequest, PlaylistDetailResponse, UpdatePlaylistRequest
from .serializers_library import serialize_playlist, serialize_playlists


@with_error_handling("get playlists")
async def get_playlists(
    limit: int = limit_query("Number of playlists to return"),
    offset: int = offset_query("Number of playlists to skip"),
    repos: Any = Depends(_repo_deps.get_repos),
) -> dict[str, Any]:
    """
    Get a paginated list of playlists.

    Args:
        limit: Maximum number of playlists to return (1-200)
        offset: Number of playlists to skip

    Returns:
        dict: Page of playlists plus total/offset/limit/has_more

    Raises:
        HTTPException: If the library is not available or query fails

    Note:
        #4554: this endpoint previously accepted no query parameters and
        returned every playlist with every one of its tracks eagerly
        loaded, so it was an unbounded read of the whole playlist-to-track
        association table. It now matches the limit/offset convention (and
        the 200 cap) used by /api/albums, /api/artists and
        /api/library/tracks, and `total` is a real COUNT rather than the
        length of the page.
    """
    playlists, total = await asyncio.to_thread(
        repos.playlists.get_all, limit=limit, offset=offset
    )
    return paginated("playlists", serialize_playlists(playlists), total, offset, limit)


def _encoded_playlist_detail(repos: Any, playlist_id: int) -> bytes | None:
    """Load, serialize, validate and JSON-encode one playlist with all its tracks; None if absent."""
    playlist = repos.playlists.get_by_id(playlist_id)
    if not playlist:
        return None
    playlist_dict = serialize_playlist(playlist)
    playlist_dict['tracks'] = [track.to_dict() for track in playlist.tracks]
    playlist_dict['revision'] = order_revision(track.id for track in playlist.tracks)
    return PlaylistDetailResponse.model_validate(playlist_dict).model_dump_json(by_alias=True).encode()


@with_error_handling("get playlist")
async def get_playlist(
    playlist_id: Annotated[int, Path(ge=1)],
    repos: Any = Depends(_repo_deps.get_repos),
) -> Response:
    """
    Get playlist by ID with all tracks.

    A playlist can grow beyond one batch of 50,000 tracks, and "play
    playlist" needs every one, so the body is not paged. Instead the per-track
    to_dict(), the PlaylistDetailResponse validation and the JSON encoding, about
    a second of CPU at 20,000 tracks, all run in a worker thread; returning
    the encoded Response skips FastAPI's second pass on the event loop (#6455).
    `response_model` stays on the route for the OpenAPI schema.

    Raises:
        HTTPException: If the library is not available or playlist not found
    """
    body = await asyncio.to_thread(_encoded_playlist_detail, repos, playlist_id)
    if body is None:
        raise NotFoundError("Playlist")
    return Response(content=body, media_type="application/json")


@with_error_handling("create playlist")
async def create_playlist(
    request: CreatePlaylistRequest,
    repos: Any = Depends(_repo_deps.get_repos),
    connection_manager: Any = Depends(_get_connection_manager),
) -> dict[str, Any]:
    """
    Create a new playlist.

    Args:
        request: Playlist creation data (name, description, track_ids)

    Returns:
        dict: Success message and created playlist data

    Raises:
        HTTPException: If the library is not available or creation fails
    """
    playlist = await asyncio.to_thread(
        repos.playlists.create,
        name=request.name,
        description=request.description,
        track_ids=request.track_ids if request.track_ids else None
    )

    if not playlist:
        # The request already validated; the repository returns None only when the
        # write failed (locked database, constraint error): a server fault, not a
        # bad request (#5940).
        raise InternalServerError("create playlist")

    # Broadcast playlist created event
    await broadcast_typed(
        connection_manager,
        "playlist_created",
        {
            "playlist_id": playlist.id,
            "name": playlist.name,
        },
    )

    return {
        "message": f"Playlist '{request.name}' created",
        "playlist": serialize_playlist(playlist)
    }


@with_error_handling("update playlist")
async def update_playlist(
    playlist_id: Annotated[int, Path(ge=1)],
    request: UpdatePlaylistRequest,
    repos: Any = Depends(_repo_deps.get_repos),
    connection_manager: Any = Depends(_get_connection_manager),
) -> dict[str, Any]:
    """
    Update playlist name or description.

    Args:
        playlist_id: Playlist ID
        request: Update data (name and/or description)

    Returns:
        dict: Success message

    Raises:
        HTTPException: If the library is not available, no data provided, or update fails
    """
    # Build update data dictionary
    update_data = {}
    if request.name is not None:
        update_data['name'] = request.name
    if request.description is not None:
        update_data['description'] = request.description

    if not update_data:
        raise BadRequestError("No update data provided")

    success = await asyncio.to_thread(repos.playlists.update, playlist_id, update_data)

    if not success:
        raise NotFoundError("Playlist", detail="Playlist not found or update failed")

    # Broadcast playlist updated event
    await broadcast_typed(
        connection_manager,
        "playlist_updated",
        {
            "playlist_id": playlist_id,
            "action": "renamed",
        },
    )

    return {"message": "Playlist updated successfully"}


@with_error_handling("delete playlist")
async def delete_playlist(
    playlist_id: Annotated[int, Path(ge=1)],
    repos: Any = Depends(_repo_deps.get_repos),
    connection_manager: Any = Depends(_get_connection_manager),
) -> dict[str, Any]:
    """
    Delete a playlist.

    Args:
        playlist_id: Playlist ID

    Returns:
        dict: Success message

    Raises:
        HTTPException: If the library is not available or playlist not found
    """
    # Idempotent DELETE per RFC 7231 §4.3.5 — a repeat call after a
    # successful delete should NOT 404 (#4734, matching the
    # routers/artwork.py precedent from #3563). Only 404 when the
    # playlist itself doesn't exist; if `delete()` still returns False
    # (e.g. a concurrent delete raced us between the check and the
    # call) that's also success from the client's idempotency
    # perspective.
    playlist = await asyncio.to_thread(repos.playlists.get_by_id, playlist_id)
    if playlist is None:
        raise NotFoundError("Playlist")
    deleted = await asyncio.to_thread(repos.playlists.delete, playlist_id)
    if not deleted:
        # False is both "a concurrent delete beat us" (success to a DELETE) and a
        # failed write (locked database, IntegrityError); only the first leaves
        # the playlist gone (#5940).
        still_there = await asyncio.to_thread(repos.playlists.get_by_id, playlist_id)
        if still_there is not None:
            raise InternalServerError("delete playlist")

    # Broadcast playlist deleted event
    await broadcast_typed(
        connection_manager,
        "playlist_deleted",
        {"playlist_id": playlist_id},
    )

    return {"message": "Playlist deleted successfully"}
