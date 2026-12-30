"""
The WS seek command handler (#6269).

Split out of playback_commands.py (#6269); handle_seek is a separate
command from the two play handlers and shares only the prior-task
cancellation helper, which it imports back.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import logging
from typing import Any

from core.audio_stream_controller import ws_id as _ws_id
from core.stream_protocol import safe_send_text
from fastapi import WebSocket
from schemas import DEFAULT_INTENSITY, DEFAULT_PRESET  # single source of truth (#4424, #4600)
from schemas.request_bounds import TRACK_ID_ERROR, is_valid_track_id
from websocket.message_validation import send_error_response

from .context import StreamState, WSDeps
from .enhancement_params import is_finite_position, resolve_enhancement_params, seek_fallbacks, settings_revision
from .playback_commands import _cancel_prior_task
from .stream_cancel import attach_stream

logger = logging.getLogger(__name__)

async def handle_seek(
    websocket: WebSocket, message: dict[str, Any], state: StreamState, deps: WSDeps
) -> None:
    data = message.get("data") or {}  # `data: null` is a malformed frame, not a crash (#5973)
    track_id = data.get("track_id")
    position = data.get("position", 0)

    # Validate before launching any background task (#2393)
    if not is_valid_track_id(track_id):
        logger.warning(f"Invalid track_id in seek: {track_id!r}")
        await send_error_response(websocket, "invalid_track_id", TRACK_ID_ERROR, command="seek")
        return

    if not is_finite_position(position):  # a huge JSON int overflowed isfinite() (#6505)
        logger.warning(f"Invalid seek position: {position!r}")
        await send_error_response(
            websocket, "invalid_seek_position", "position must be a non-negative number", command="seek",
        )
        return

    # A valid client preset is authoritative, as for play_enhanced (#4677).
    #
    # Fallback order, for whatever the payload does not supply: THIS
    # connection's own active stream settings — recorded by
    # handle_play_enhanced — before the process-global enhancement_settings
    # dict (#4742). That global is shared by every connection, so a second
    # connection's play_enhanced used to silently retarget this connection's
    # seek; the global is consulted only when this connection has no recorded
    # stream yet (e.g. a seek arriving before any play_enhanced).
    #
    # Unlike play_enhanced, an unresolvable preset defaults here instead of
    # erroring. Refusing to scrub over a bad preset value ends playback at the
    # seek point, which is the same trade #4600 already settled for intensity
    # on streaming commands: degrade, do not reject.
    ws_id = _ws_id(websocket)
    stream_settings = state.active_stream_settings.get(ws_id)
    global_settings = (
        deps.get_enhancement_settings() if deps.get_enhancement_settings is not None else None
    )

    revision = settings_revision()
    preset, intensity = resolve_enhancement_params(data, *seek_fallbacks(stream_settings, global_settings))
    if preset is None:
        preset = DEFAULT_PRESET
    if intensity is None:
        intensity = DEFAULT_INTENSITY

    logger.info(f"Received seek: track_id={track_id}, position={position}s, preset={preset}")

    # Drain the prior owner before replacing its stream and connection-local settings.
    await _cancel_prior_task(ws_id, state)

    await safe_send_text(websocket, {
        "type": "seek_started",
        "data": {"track_id": track_id, "position": position},
    })

    # #5075 (regression of #4742): unlike preset/intensity above, `enabled`
    # must always come from the LIVE enhancement_settings dict, not this
    # connection's stream_settings snapshot. The enhanced loop selected below
    # re-checks the live global on every chunk (the #2866 guard in
    # stream_seek.py) — resolving a stale `enabled=True` snapshot here while
    # the live global has since been toggled False starts an enhanced
    # stream that breaks on chunk 0 and delivers silent zero-length audio.
    # preset/intensity don't have this problem: nothing re-checks them
    # mid-stream, so the per-connection snapshot from #4742 stays correct
    # until a subsequent seek or Settings change replaces it.
    enhancement_enabled = True
    if deps.get_enhancement_settings is not None:
        enhancement_enabled = deps.get_enhancement_settings().get("enabled", True)

    if enhancement_enabled:
        state.active_stream_settings[ws_id] = {
            "preset": preset, "intensity": intensity, "enabled": True, "settings_rev": revision,
        }

    await attach_stream(state, ws_id, lambda: deps.stream_from_position(
        websocket,
        deps.get_repository_factory,
        deps.get_enhancement_settings,
        track_id=track_id,
        preset=preset,
        intensity=intensity,
        position=position,
        enhancement_enabled=enhancement_enabled,
        ws_id=ws_id,
    ))
    logger.info(f"Started seek streaming task for track {track_id} at {position}s")
