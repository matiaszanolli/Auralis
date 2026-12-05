"""
Library Fingerprint Status Router
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Fingerprint-domain endpoints: queue status and per-track retrieval.

Endpoints:
- GET /api/library/fingerprints/status         - Fingerprinting progress
- GET /api/tracks/{track_id}/fingerprint       - 25D fingerprint for a track

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import asyncio
from typing import Annotated, Any
from collections.abc import Callable

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field

from auralis.analysis.fingerprint.schema import DIMENSION_NAMES

from player_state import track_album_title, track_artist_names
from schemas import FingerprintVectorResponse

from .dependencies import with_error_handling
from .errors import NotFoundError
from .fingerprint_projection import project_fingerprint
from .repo_deps import RepositoryFactoryDeps
from .similarity_common import missing_fingerprint_detail

_repo_deps = RepositoryFactoryDeps("fingerprint_status")


class FingerprintingStatusResponse(BaseModel):
    """Library-wide fingerprinting progress, with a display-ready status line."""
    total_tracks: int = Field(description="Total tracks in the library")
    fingerprinted_tracks: int = Field(description="Tracks with a fingerprint")
    pending_tracks: int = Field(description="Tracks still missing a fingerprint")
    progress_percent: float = Field(description="Coverage percentage (0–100)")
    status: str = Field(description="Human-readable progress line")
    estimated_remaining_seconds: int = Field(
        description="Rough ETA at 30 s/track; 0 when nothing is pending"
    )


class TrackFingerprintResponse(BaseModel):
    """The 25D fingerprint for one track, with its display metadata.

    A track without a fingerprint yields 404 (and is queued for background
    generation), so `fingerprint` is always populated on a 200.
    """
    track_id: int = Field(description="Track database ID")
    track_title: str = Field(description="Track title (tracks.title is NOT NULL)")
    artists: list[str] = Field(default_factory=list, description="Every artist, as in TrackResponse (#6508)")
    artist: str = Field(default="", description="Joined artist names; empty when there is none")
    album: str | None = Field(default=None, description="Album title; null when there is none")
    fingerprint: FingerprintVectorResponse = Field(description="The 25 fingerprint dimensions")


@with_error_handling("get fingerprinting status")
async def get_fingerprinting_status(repos: Any = Depends(_repo_deps.get_repos)) -> dict[str, Any]:
    """Get fingerprinting progress for library."""
    stats = await asyncio.to_thread(repos.fingerprint_stats.get_fingerprint_stats)

    total_tracks = stats['total']
    fingerprinted_count = stats['current']  # usable rows; outdated are pending (#5891)
    pending_count = stats['pending']  # the one definition enqueue-all also reads (#6451)
    progress_percent = stats['progress_percent']

    if total_tracks == 0:
        status = "No tracks in library"
    elif fingerprinted_count == total_tracks:
        status = "✅ All tracks fingerprinted"
    elif fingerprinted_count == 0:
        status = "⏳ Waiting to start fingerprinting..."
    else:
        status = f"🔄 Fingerprinting in progress ({fingerprinted_count}/{total_tracks})"

    return {
        "total_tracks": total_tracks,
        "fingerprinted_tracks": fingerprinted_count,
        "pending_tracks": pending_count,
        "progress_percent": progress_percent,
        "status": status,
        "estimated_remaining_seconds": int(pending_count * 30) if pending_count > 0 else 0,
    }


@with_error_handling("get track fingerprint")
async def get_track_fingerprint(
    track_id: Annotated[int, Path(ge=1)],
    repos: Any = Depends(_repo_deps.get_repos),
) -> dict[str, Any]:
    """Get the 25D audio fingerprint for a specific track.

    Used by the Album Character Pane. Queues the track for background
    fingerprinting if no fingerprint is available yet.
    """
    track = await asyncio.to_thread(repos.tracks.get_by_id, track_id)
    if not track:
        raise NotFoundError("Track", track_id)

    fp = await asyncio.to_thread(repos.fingerprints.get_by_track_id, track_id)
    if not fp:
        # Polled by the album character pane: the shared helper enqueues and words the 404,
        # and nothing here logs per request at INFO (#6458).
        raise NotFoundError("Fingerprint", detail=await missing_fingerprint_detail(track_id))

    return {
        "track_id": track_id,
        "track_title": track.title,
        "artists": (artist_names := track_artist_names(track)),
        "artist": ", ".join(artist_names),
        "album": track_album_title(track),
        "fingerprint": project_fingerprint({name: getattr(fp, name) for name in DIMENSION_NAMES}),
    }


def create_fingerprint_status_router(
    get_repository_factory: Callable[[], Any],
) -> APIRouter:
    """Factory: fingerprint-status routes."""
    router = APIRouter(tags=["library"], dependencies=[Depends(_repo_deps.bind(get_repository_factory))])
    router.add_api_route(
        "/api/library/fingerprints/status",
        get_fingerprinting_status,
        methods=["GET"],
        response_model=FingerprintingStatusResponse,
    )
    router.add_api_route(
        "/api/tracks/{track_id}/fingerprint",
        get_track_fingerprint,
        methods=["GET"],
        response_model=TrackFingerprintResponse,
    )
    return router
