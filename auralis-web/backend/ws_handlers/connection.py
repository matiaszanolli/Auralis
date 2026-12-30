"""
WebSocket Connection Lifecycle & Dispatch
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Connection setup/teardown and per-message-type dispatch for the `/ws`
endpoint, extracted from routers/system.py so `websocket_endpoint` stays a
thin wrapper (#4074).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import asyncio
import json
import logging
from typing import Any
from collections.abc import Callable

from fastapi import WebSocket

from core.audio_stream_controller import ws_id as _ws_id
from core.stream_protocol import is_websocket_connected, safe_send_text
from core.task_cancellation import await_cancelled_task
from helpers import spawn_background_task
from schemas import DEFAULT_INTENSITY, DEFAULT_PRESET
from websocket.websocket_protocol import HeartbeatManager
from websocket.rate_limiter import WebSocketRateLimiter

from . import messages as msg_handlers
from . import playback_commands, playback_control, seek_command
from .context import StreamState, WSDeps
from .stream_cancel import detach_stream, signal_cancel

logger = logging.getLogger(__name__)


async def run_heartbeat_loop(
    websocket: WebSocket,
    heartbeat: HeartbeatManager,
    connection_id: str,
) -> None:
    """Send pings and evict stale connections.

    Two independent cadences, deliberately decoupled (#4843): pings go out
    every ``interval_seconds``, but staleness is checked at the ``pending
    pong + timeout_seconds`` deadline. The loop previously slept one full
    interval and then checked, so ``elapsed`` at check time was always
    ≈ ``interval_seconds`` — ``30 > 10`` was unconditionally true and
    ``timeout_seconds`` could not influence detection latency at all.
    Tuning it down bought nothing unless ``interval_seconds`` came down too.

    Sleeping to whichever deadline comes first (rather than polling on a
    fixed short tick) keeps an idle connection at exactly one wake-up per
    interval, so accuracy costs no extra wake-ups in the common case.
    """
    loop = asyncio.get_running_loop()
    next_ping_at = loop.time() + heartbeat.interval_seconds
    # is_stale() compares with a strict `>`, so waking exactly ON the
    # deadline can read as not-yet-stale and cost an extra zero-delay pass.
    # Wake a hair after it instead.
    DEADLINE_EPSILON = 0.01
    MAX_CONSECUTIVE_PING_FAILURES = 3
    failed_pings = 0

    while True:
        until_stale = heartbeat.seconds_until_stale(connection_id)
        delay = next_ping_at - loop.time()
        if until_stale is not None:
            delay = min(delay, until_stale + DEADLINE_EPSILON)
        # Never busy-spin: a deadline already in the past yields 0, and the
        # check below runs immediately.
        await asyncio.sleep(max(0.0, delay))

        if heartbeat.is_stale(connection_id):
            logger.warning(f"WebSocket {connection_id} stale — closing")
            try:
                await websocket.close(code=1001, reason="Heartbeat timeout")
            except RuntimeError:
                pass  # Already closing: the eviction is moot, not a task failure (#5077)
            return

        # Woke for the timeout deadline, not the ping deadline — the pong
        # is still outstanding but not yet late. Re-evaluate rather than
        # sending an extra ping ahead of schedule.
        if loop.time() < next_ping_at:
            continue
        # safe_send_text pre-checks the connection state and classifies
        # failures (#3870): a bare send_text() on a just-disconnected
        # socket raises RuntimeError("Cannot call 'send' once a close
        # message has been sent."), and the old blanket `except Exception:
        # return` swallowed that indistinguishably from a genuine encoder
        # or payload error. safe_send_text logs a real close at debug and
        # anything else at warning, so genuine bugs stay visible.
        if not await safe_send_text(websocket, {"type": "ping"}):
            # A dead socket ends the loop. A live one that refused a ping is retried on the next
            # interval, a few times, rather than losing staleness detection for good (#5077).
            failed_pings += 1
            if not is_websocket_connected(websocket) or failed_pings >= MAX_CONSECUTIVE_PING_FAILURES:
                return
            next_ping_at += heartbeat.interval_seconds
            continue
        failed_pings = 0
        heartbeat.mark_ping(connection_id)
        # Fixed cadence from the scheduled time, not from now, so a slow
        # send does not let the ping interval drift outward over a long
        # session.
        next_ping_at += heartbeat.interval_seconds


async def setup_connection(
    websocket: WebSocket,
    manager: Any,
    get_enhancement_settings: Callable[[], dict[str, Any]] | None,
    get_state_manager: Callable[..., Any] | None,
) -> tuple[str, HeartbeatManager, asyncio.Task[None]]:
    """Accept the connection, start the heartbeat loop, and push initial
    sync frames (enhancement settings, player state) to the client."""
    # Origin check is delegated entirely to ConnectionManager.connect
    # (websocket/connection_manager.py) — see #3524 / BE-NEW-66. Single authoritative
    # origin policy lives in websocket/connection_manager.py.
    #
    # #4703: connect() RAISES WebSocketOriginRejected on a denied handshake
    # (it used to `return` after close(1008), and this call ignored the
    # result). Deliberately not caught here: propagating out of this function
    # before the heartbeat task is spawned below is what makes the rejection
    # cost nothing — no connection id, no 30 s-sleeping heartbeat task, no
    # swallowed initial pushes, no teardown pass. websocket_endpoint catches
    # it and returns; its `finally` is already guarded by None checks that
    # both hold here.
    await manager.connect(websocket)
    heartbeat_task = None
    try:
        connection_id = _ws_id(websocket)
        heartbeat = HeartbeatManager()
        heartbeat_task = spawn_background_task(
            run_heartbeat_loop(websocket, heartbeat, connection_id),
            name=f"ws_heartbeat_{connection_id}",
        )

        # Immediately send current enhancement settings so a reconnecting
        # frontend syncs its Redux store without waiting for the next
        # broadcast (fixes #2507).
        if get_enhancement_settings is not None:
            try:
                _settings = get_enhancement_settings()
                await websocket.send_text(json.dumps({
                    "type": "enhancement_settings_changed",
                    "data": {
                        "enabled": _settings.get("enabled", True),
                        "preset": _settings.get("preset", DEFAULT_PRESET),
                        "intensity": _settings.get("intensity", DEFAULT_INTENSITY),
                    }
                }))
            except Exception:
                # Best-effort: don't fail the connection (#4368 — was a bare
                # pass, hiding genuine send failures from debugging).
                logger.debug("Initial enhancement-settings push failed", exc_info=True)

        # Push full player state on connect so reconnecting clients sync
        # their Redux store immediately (fixes #2606). Queue is excluded
        # (#5960) — it travels via queue_changed instead.
        if get_state_manager is not None:
            try:
                _state_mgr = get_state_manager()
                if _state_mgr is not None:
                    _state = _state_mgr.get_state()
                    await websocket.send_text(json.dumps({
                        "type": "player_state",
                        "data": _state.model_dump(exclude={"queue"}),
                    }))
            except Exception:
                # Best-effort: don't fail the connection (#4368 — was a bare
                # pass, hiding genuine send failures from debugging).
                logger.debug("Initial player-state push failed", exc_info=True)
    except BaseException:
        # Ownership passes to the endpoint only on a successful return.
        try:
            if heartbeat_task is not None:
                await _stop_heartbeat(heartbeat_task)
        finally:
            await manager.disconnect(websocket)
        raise

    return connection_id, heartbeat, heartbeat_task


async def dispatch_message(
    websocket: WebSocket,
    message: dict[str, Any],
    state: StreamState,
    deps: WSDeps,
    heartbeat: HeartbeatManager,
    connection_id: str,
) -> None:
    """Route one parsed WS message to its handler by `type`."""
    msg_type = message.get("type")

    if msg_type == "ping":
        await msg_handlers.handle_ping(websocket, heartbeat, connection_id)
    elif msg_type == "pong":
        msg_handlers.handle_pong(heartbeat, connection_id)
    elif msg_type == "heartbeat":
        msg_handlers.handle_heartbeat(heartbeat, connection_id)
    elif msg_type == "play_enhanced":
        await playback_commands.handle_play_enhanced(websocket, message, state, deps)
    elif msg_type == "play_normal":
        await playback_commands.handle_play_normal(websocket, message, state, deps)
    elif msg_type == "pause":
        await playback_control.handle_pause(websocket, deps)
    elif msg_type == "resume":
        await playback_control.handle_resume(websocket, deps)
    elif msg_type == "buffer_full":
        await playback_control.handle_buffer_full(websocket, state)
    elif msg_type == "buffer_ready":
        await playback_control.handle_buffer_ready(websocket, state)
    elif msg_type == "stop":
        await playback_control.handle_stop(websocket, state)
    elif msg_type == "seek":
        await seek_command.handle_seek(websocket, message, state, deps)
    else:
        await msg_handlers.handle_unknown(websocket, message)


async def _stop_heartbeat(heartbeat_task: asyncio.Task[None]) -> None:
    """Cancel the heartbeat and wait for it; the caller's own cancellation still propagates (#6461)."""
    heartbeat_task.cancel()
    try:
        await await_cancelled_task(heartbeat_task, logger)
    except Exception:
        logger.warning("Heartbeat cleanup failed", exc_info=True)


async def _stop_stream(state: StreamState, ws_id: str) -> None:
    """Cancel the connection's streaming task, if any, and wait for it to release its resources.

    Idempotent pop under lock (#2425). At disconnect no successor registers into the registries,
    so the shared helper clears them all at once (#4704, #6292).
    """
    try:
        async with state.active_tasks_lock:
            task, cancel_event = detach_stream(state, ws_id, clear_settings=True, pop_cancel_event=True)
        live = signal_cancel(task, cancel_event)
        if live is None:
            return
        logger.info(f"Cancelling streaming task on disconnect for ws {ws_id}")
        await await_cancelled_task(live, logger)
    except Exception:
        logger.warning("Streaming-task cleanup failed", exc_info=True)


async def _release_connection(
    websocket: WebSocket, ws_id: str, manager: Any, rate_limiter: WebSocketRateLimiter
) -> None:
    """Drop the connection's rate-limiter bucket and registry entry; each step guarded."""
    try:
        rate_limiter.cleanup(websocket)
    except Exception:
        logger.warning("Rate-limiter cleanup failed", exc_info=True)
        # Best-effort second pass keyed on the ws_id, so the bucket doesn't leak
        # forever if cleanup() keeps failing (fixes #3906 / BE-MW-17).
        try:
            rate_limiter.force_cleanup(ws_id)
        except Exception:
            logger.warning("Rate-limiter fallback cleanup also failed", exc_info=True)
    try:
        await manager.disconnect(websocket)
    except Exception:
        logger.warning("manager.disconnect failed", exc_info=True)


async def teardown_connection(
    websocket: WebSocket,
    heartbeat_task: asyncio.Task[None],
    state: StreamState,
    manager: Any,
    rate_limiter: WebSocketRateLimiter,
) -> None:
    """Always clean up on disconnect.

    The heartbeat and stream waits re-raise a cancellation aimed at this task (#6461), so the
    release step sits in ``finally``: ``manager.disconnect`` still runs when teardown is
    cancelled, and a failure in one step cannot skip a later one (#3521 / BE-NEW-63).

    Deliberately not routed through ``_cancel_prior_task`` (#4704): a disconnect clears every
    registry and settings snapshot, where a play or seek leaves a successor's in place.
    """
    ws_id = _ws_id(websocket)
    try:
        try:
            await _stop_heartbeat(heartbeat_task)
        finally:
            await _stop_stream(state, ws_id)
    finally:
        await _release_connection(websocket, ws_id, manager, rate_limiter)
