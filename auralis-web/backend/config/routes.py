"""
Router Configuration and Registration

Imports all router factories and registers them with the FastAPI application.
Handles dependency injection for each router via lambdas.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import logging
from typing import Any
from collections.abc import Callable

from fastapi import APIRouter, FastAPI
from routers.albums import create_albums_router
from routers.artists import create_artists_router
from routers.artwork import create_artwork_router
from routers.enhancement import create_enhancement_router
from routers.files import create_files_router
from routers.library import create_library_router
from routers.tracks import create_tracks_router
from routers.library_scan import create_library_scan_router
from routers.fingerprint_status import create_fingerprint_status_router
from routers.metadata import create_metadata_router
from routers.player import create_player_router
from routers.playlists import create_playlists_router
from routers.settings import create_settings_router

# Import router factories
from routers.system import create_system_router
from routers.health import create_health_router

# NOTE: cache_streamlined and similarity router factories are imported locally
# inside their own try/except blocks below (matching processing_api), not at
# module level — their `include_router()` calls are
# already guarded so a broken transitive dependency degrades gracefully
# (fixes #2324), but a module-level import here would raise before that
# protection is ever reached, hard-crashing startup anyway (#3907).

logger = logging.getLogger(__name__)


_Lookup = Callable[[str], Callable[[], Any]]


def setup_routers(app: FastAPI, deps: dict[str, Any]) -> None:
    """Register route families in match order. Components become available during lifespan."""
    components = deps.get("globals", {})
    settings = deps.get("enhancement_settings", {})
    manager = deps.get("manager")

    def get_component(key: str) -> Callable[[], Any]:
        return lambda: components.get(key)

    if deps.get("HAS_PROCESSING"):
        _processing(app, get_component, settings)
    _system(app, get_component, settings, manager, deps.get("HAS_AURALIS", False))
    _library(app, get_component, manager, components)
    _player(app, get_component, manager, deps.get("create_track_info_fn"))
    if deps.get("HAS_STREAMLINED_CACHE"):
        _cache(app, get_component, manager)
    if deps.get("HAS_SIMILARITY"):
        _similarity(app, get_component)
    logger.info("All routers configured and registered")


def _processing(app: FastAPI, get_component: _Lookup, enhancement_settings: dict[str, Any]) -> None:
    try:
        from routers.processing_api import create_processing_router
        processing_router = create_processing_router(
            get_component('processing_engine'),
            get_enhancement_settings=lambda: enhancement_settings,
        )
        app.include_router(processing_router)
    except Exception as e:
        # Catch all exceptions (not just ImportError) so syntax errors or
        # missing transitive deps degrade gracefully rather than crashing
        # startup (fixes #2324).
        logger.warning(f"⚠️  Processing API router not available: {e}", exc_info=True)


def _system(app: FastAPI, get_component: _Lookup, enhancement_settings: dict[str, Any], manager: Any, available: bool) -> None:
    # Health and version routes (extracted from system router in #4074)
    health_router: APIRouter = create_health_router(
        HAS_AURALIS=available,
        get_library_database=get_component('library_database'),
        get_player_state_manager=get_component('player_state_manager'),
    )
    app.include_router(health_router)

    # WebSocket system router
    # Issue #2740: Pass get_state_manager so reconnecting WebSocket clients
    # receive a full player state snapshot immediately on connect.
    system_router: APIRouter = create_system_router(
        manager=manager,
        get_processing_engine=get_component('processing_engine'),
        get_repository_factory=get_component('repository_factory'),
        get_enhancement_settings=lambda: enhancement_settings,
        get_state_manager=get_component('player_state_manager'),
        get_audio_player=get_component('audio_player'),
    )
    app.include_router(system_router)

    # Create and include settings router (GET/PUT /api/settings, scan-folders management)
    # #4587: get_enhancement_settings/connection_manager let a settings save
    # re-seed the live enhancement_settings dict and broadcast the change,
    # instead of only taking effect at the next backend restart.
    settings_router: APIRouter = create_settings_router(
        get_settings_repo=get_component('settings_repository'),
        get_auto_scanner=get_component('auto_scanner'),
        get_enhancement_settings=lambda: enhancement_settings,
        connection_manager=manager,
        get_library_database=get_component('library_database'),
    )
    app.include_router(settings_router)

    # Create and include files router (scan, upload, formats)
    files_router: APIRouter = create_files_router(
        get_repository_factory=get_component('repository_factory')
    )
    app.include_router(files_router)

    # Create and include enhancement router
    enhancement_router: APIRouter = create_enhancement_router(
        get_enhancement_settings=lambda: enhancement_settings,
        connection_manager=manager,
        get_player_state_manager=get_component('player_state_manager'),
        get_repository_factory=get_component('repository_factory'),
    )
    app.include_router(enhancement_router)

    # Create and include artwork router
    artwork_router: APIRouter = create_artwork_router(
        connection_manager=manager,
        get_repository_factory=get_component('repository_factory')
    )
    app.include_router(artwork_router)

    # Create and include playlists router (with Phase 2 RepositoryFactory support)
    playlists_router: APIRouter = create_playlists_router(
        get_repository_factory=get_component('repository_factory'),
        connection_manager=manager
    )
    app.include_router(playlists_router)


def _library(app: FastAPI, get_component: _Lookup, manager: Any, globals_dict: dict[str, Any]) -> None:
    # Create and include library router (stats, browse, reset)
    library_router: APIRouter = create_library_router(
        get_repository_factory=get_component('repository_factory'),
        get_cache_manager=get_component('streamlined_cache'),
        # Reset pauses/restarts all background workers (#4111). resolve_worker
        # looks workers up by the shared BACKGROUND_WORKER_KEYS in the
        # component registry.
        resolve_worker=lambda key: globals_dict.get(key),
        # #4816: the reset also takes exclusive access to the scan-slot
        # registry, which no worker key covers — a manual scan is a transient
        # LibraryScanner, invisible to stop_background_workers().
        get_library_database=get_component('library_database'),
    )
    app.include_router(library_router)

    # Track-domain routes (listing, favorites, lyrics)
    tracks_router: APIRouter = create_tracks_router(
        get_repository_factory=get_component('repository_factory'),
    )
    app.include_router(tracks_router)

    # Scan route with async progress broadcast
    library_scan_router: APIRouter = create_library_scan_router(
        get_library_database=get_component('library_database'),
        connection_manager=manager,
    )
    app.include_router(library_scan_router)

    # Fingerprint status routes
    fingerprint_status_router: APIRouter = create_fingerprint_status_router(
        get_repository_factory=get_component('repository_factory'),
    )
    app.include_router(fingerprint_status_router)

    # Create and include metadata router
    metadata_router: APIRouter = create_metadata_router(
        get_repository_factory=get_component('repository_factory'),
        broadcast_manager=manager
    )
    app.include_router(metadata_router)

    # Create and include albums router
    albums_router: APIRouter = create_albums_router(
        get_repository_factory=get_component('repository_factory')
    )
    app.include_router(albums_router)

    # Create and include artists router
    artists_router: APIRouter = create_artists_router(
        get_repository_factory=get_component('repository_factory')
    )
    app.include_router(artists_router)


def _player(app: FastAPI, get_component: _Lookup, manager: Any, create_track_info_fn: Any) -> None:
    # Create and include player router
    player_router: APIRouter = create_player_router(
        get_library_database=get_component('library_database'),
        get_audio_player=get_component('audio_player'),
        get_player_state_manager=get_component('player_state_manager'),
        connection_manager=manager,
        create_track_info_fn=create_track_info_fn,
    )
    app.include_router(player_router)


def _cache(app: FastAPI, get_component: _Lookup, manager: Any) -> None:
    try:
        from routers.cache_streamlined import create_streamlined_cache_router
        cache_router: APIRouter = create_streamlined_cache_router(
            get_cache_manager=get_component('streamlined_cache'),
            broadcast_manager=manager
        )
        app.include_router(cache_router)
        logger.info("✅ Streamlined cache router registered")
    except Exception as e:
        logger.warning(f"⚠️  Failed to register streamlined cache router: {e}", exc_info=True)


def _similarity(app: FastAPI, get_component: _Lookup) -> None:
    try:
        from routers.similarity import create_similarity_router
        app.include_router(create_similarity_router(
            get_similarity_system=get_component('similarity_system'),
            get_graph_builder=get_component('graph_builder'),
            get_repository_factory=get_component('repository_factory')
        ))
    except Exception as e:
        logger.warning(f"⚠️  Failed to register similarity search router: {e}", exc_info=True)
    try:
        from routers.similarity_graph import create_similarity_graph_router
        app.include_router(create_similarity_graph_router(
            get_graph_builder=get_component('graph_builder')
        ))
    except Exception as e:
        logger.warning(f"⚠️  Failed to register similarity graph router: {e}", exc_info=True)
    try:
        from routers.fingerprint_queue import create_fingerprint_queue_router
        app.include_router(create_fingerprint_queue_router(
            get_repository_factory=get_component('repository_factory')
        ))
    except Exception as e:
        logger.warning(f"⚠️  Failed to register fingerprint-queue router: {e}", exc_info=True)
    logger.info("✅ Similarity router family registration attempted (search, graph, fingerprint-queue)")
