"""
Artwork Router
~~~~~~~~~~~~~~

Handles album artwork operations: retrieval, extraction, and deletion.

Endpoints: GET and DELETE /api/albums/{album_id}/artwork, POST .../artwork/extract.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import asyncio
import logging
import mimetypes
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, Response

from auralis.utils.artwork_security import MAX_ARTWORK_DIMENSION
from .dependencies import with_error_handling
from . import artwork_thumbnails
from .errors import NotFoundError
from .artwork_models import ArtworkDeleteResponse, ArtworkDownloadResponse, ArtworkExtractResponse
from .artwork_thumbnails import _get_or_create_thumbnail
from .artwork_deps import _ArtworkDeps, _deps, _repo_deps
from .artwork_manage import (
    delete_album_artwork,
    download_album_artwork,
    extract_album_artwork,
)

logger = logging.getLogger(__name__)


# NOTE: GET /api/albums/{album_id}/artwork has no response_model on purpose —
# it returns raw image bytes (FileResponse/Response), not JSON. Same for the
# other binary routes in this codebase; only the JSON routes below are typed.


# ============================================================================
# DEPENDENCY WIRING (#4670)
#
# create_artwork_router() used to be a 330-line closure: every handler below
# was nested inside it purely to reach connection_manager/get_repository_factory
# via closure capture, which made a handler impossible to import or call
# without first building the whole router. Handlers are now module level; they
# reach the same callables through FastAPI Depends() instead.
#
# Factory calls can coexist in one process (the live app plus throwaway test
# apps), so each router publishes its own deps through a request ContextVar.
# The module-level holder is only the fallback for direct handler calls where
# no router-level dependency ran (#5262).
#
# A handler's Depends() default is only consulted when FastAPI itself
# invokes it for a real request; a direct unit-test call passes the
# service/dependency explicitly as a keyword argument and never touches
# _ArtworkDeps at all -- that's the seam #4670 asked for.
# ============================================================================


def _contained_artwork_path(album_id: int, artwork_dir: Path, artwork_path: str) -> Path:
    """The artwork file, resolved and confined to ``artwork_dir`` BEFORE the existence check, so a
    traversal is refused, not probed. Blocking (mkdir, resolve, exists): run it in a thread (#6494)."""
    artwork_dir.mkdir(parents=True, exist_ok=True)
    allowed_dir = artwork_dir.resolve()  # handles symlinks in the base path
    try:
        requested_path = Path(artwork_path).resolve(strict=False)  # non-strict: validate a missing file too
    except (OSError, RuntimeError, ValueError) as e:
        logger.warning(f"Invalid artwork path for album {album_id}: {Path(artwork_path).name} - {e}")
        raise HTTPException(status_code=403, detail="Access denied: invalid path")
    if not requested_path.is_relative_to(allowed_dir):
        logger.warning(
            f"Path traversal attempt blocked for album {album_id}: "
            f"requested={requested_path}, allowed_dir={allowed_dir}"
        )
        raise HTTPException(status_code=403, detail="Access denied: path outside artwork directory")
    if not requested_path.exists():
        raise NotFoundError("Artwork")
    return requested_path


@with_error_handling("get artwork")
async def get_album_artwork(
    album_id: Annotated[int, PathParam(ge=1)],
    request: Request,
    size: int | None = Query(
        None,
        ge=16,
        le=MAX_ARTWORK_DIMENSION,
        description=(
            "Optional max dimension (px) for a downscaled thumbnail. Snaps "
            "up to a cache bucket; omit for the full-resolution image (#4447)."
        ),
    ),
    repos: Any = Depends(_repo_deps.get_repos),
) -> Response:
    """
    Get album artwork file (with path traversal protection).

    Args:
        album_id: Album ID
        size: Optional max dimension for a downscaled thumbnail variant.

    Returns:
        FileResponse: Artwork image file (or a size-appropriate thumbnail).

    Raises:
        HTTPException: If the library is not available, album/artwork not found,
                     or path validation fails
    """
    # One column, not get_by_id's whole graph (#5896).
    album_exists, artwork_path = await asyncio.to_thread(repos.albums.get_artwork_path, album_id)

    if not album_exists:
        raise NotFoundError("Album")

    if not artwork_path:
        raise NotFoundError("Artwork")

    # Security: the path must sit in the artwork directory (shared with the purge path, #4532)
    artwork_dir, thumb_dir = artwork_thumbnails._artwork_dirs()
    requested_path = await asyncio.to_thread(_contained_artwork_path, album_id, artwork_dir, artwork_path)

    # Detect MIME type from file extension first, then fall back to magic bytes
    # so that PNG files with unrecognized/missing extensions are not served
    # as image/jpeg (fixes #2510).
    media_type, _ = mimetypes.guess_file_type(requested_path)
    if not media_type or not media_type.startswith("image/"):
        # Read the first 12 bytes to identify the format via magic bytes
        def _read_header() -> bytes:
            try:
                with open(requested_path, "rb") as _f:
                    return _f.read(12)
            except OSError:
                return b""
        header = await asyncio.to_thread(_read_header)
        if header[:8] == b"\x89PNG\r\n\x1a\n":
            media_type = "image/png"
        elif header[:3] == b"\xff\xd8\xff":
            media_type = "image/jpeg"
        elif header[:4] == b"RIFF" and header[8:12] == b"WEBP":
            media_type = "image/webp"
        elif header[:4] in (b"GIF8", b"GIF9"):
            media_type = "image/gif"
        else:
            media_type = "image/jpeg"  # safest fallback for browsers

    # If a thumbnail size was requested, serve a downscaled variant instead
    # of the full-resolution bitmap (#4447). On any failure we fall back to
    # the original, so a broken/unsupported image never 500s the request.
    serve_path = requested_path
    serve_media_type = media_type
    if size is not None:
        thumbnail = await asyncio.to_thread(
            _get_or_create_thumbnail, requested_path, size, media_type, thumb_dir
        )
        if thumbnail is not None:
            serve_path, serve_media_type = thumbnail

    # Build ETag from the SERVED file's stat for conditional caching (#2864).
    stat = await asyncio.to_thread(serve_path.stat)
    etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'

    # If client already has this version, return 304 (no body).
    if_none_match = request.headers.get("if-none-match")
    if if_none_match and if_none_match == etag:
        return Response(
            status_code=304,
            headers={
                "ETag": etag,
                "Cache-Control": "public, no-cache",
            },
        )

    # Return artwork file with ETag for conditional caching.
    # no-cache = always revalidate, but 304 avoids re-download
    # when content hasn't changed.
    return FileResponse(
        str(serve_path),
        media_type=serve_media_type,
        headers={
            "ETag": etag,
            "Cache-Control": "public, no-cache",
        },
    )


def create_artwork_router(
    connection_manager: Any,
    get_repository_factory: Callable[[], Any]
) -> APIRouter:
    """
    Factory function to create artwork router with dependencies.

    Args:
        connection_manager: WebSocket connection manager for broadcasts
        get_repository_factory: Callable that returns RepositoryFactory instance

    Returns:
        APIRouter: Configured router instance

    Note:
    """
    deps = _ArtworkDeps(connection_manager)

    router = APIRouter(
        tags=["artwork"],
        dependencies=[
            Depends(_repo_deps.bind(get_repository_factory)),
            Depends(_deps.bind(deps)),
        ],
    )

    # GET stays first: it is the only route on the bare `/artwork` path, and the
    # `/artwork/extract` + `/artwork/download` literals below must keep their
    # original relative order for path matching to be unchanged.
    router.add_api_route(
        "/api/albums/{album_id}/artwork", get_album_artwork, methods=["GET"],
        response_class=Response,
        responses={
            200: {"content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ("image/jpeg", "image/png", "image/webp", "image/gif")
            }},
            304: {"description": "Not modified"},
        },
    )
    router.add_api_route(
        "/api/albums/{album_id}/artwork/extract", extract_album_artwork,
        methods=["POST"], response_model=ArtworkExtractResponse,
    )
    router.add_api_route(
        "/api/albums/{album_id}/artwork", delete_album_artwork,
        methods=["DELETE"], response_model=ArtworkDeleteResponse,
    )
    router.add_api_route(
        "/api/albums/{album_id}/artwork/download", download_album_artwork,
        methods=["POST"], response_model=ArtworkDownloadResponse,
    )

    return router
