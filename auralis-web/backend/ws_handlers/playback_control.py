"""
WebSocket Playback Control Handlers
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Handlers for the client's transport and flow-control messages: pause, resume,
stop, buffer_full, buffer_ready.

pause and resume are reports, not commands (#6725). The renderer owns pause:
its engine holds and the stream paces itself through buffer_full/buffer_ready,
so these handlers never gate the stream. A gate with no matching resume once
stalled playback mid-track (#5514). They record the transition through
PlaybackService (PlayerState, its position ticker and the shadow engine).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import logging

from core.audio_stream_controller import ws_id as _ws_id
from core.stream_protocol import safe_send_text
from fastapi import WebSocket
from services.playback_event_sequencer import playback_event_sequencer

from core.stream_gates import FlowGate
from core.task_cancellation import await_cancelled_task

from .context import StreamState, WSDeps
from .stream_cancel import detach_stream, signal_cancel

logger = logging.getLogger(__name__)


async def _report_transport(
    websocket: WebSocket, deps: WSDeps | None, *, playing: bool, event: str, state_name: str
) -> None:
    """Record a renderer pause/resume; without a PlaybackService, still acknowledge the sender."""
    get_service = deps.get_playback_service if deps is not None else None
    service = get_service() if get_service is not None else None
    if service is not None:
        # Broadcasts `event` with its transport seq to every client, this one included.
        await (service.play(resumed=True) if playing else service.pause())
        return
    async with playback_event_sequencer.transition_lock:
        event_seq = playback_event_sequencer.next_transport_seq()
    await safe_send_text(websocket, {"type": event, "data": {"state": state_name, "seq": event_seq}})


async def handle_pause(websocket: WebSocket, deps: WSDeps | None = None) -> None:
    logger.info("Received pause report via WebSocket")
    await _report_transport(websocket, deps, playing=False, event="playback_paused", state_name="paused")


async def handle_resume(websocket: WebSocket, deps: WSDeps | None = None) -> None:
    logger.info("Received resume report via WebSocket")
    await _report_transport(websocket, deps, playing=True, event="playback_resumed", state_name="playing")


async def handle_buffer_full(websocket: WebSocket, state: StreamState) -> None:
    ws_id = _ws_id(websocket)
    flow_evt = state.flow_events.get(ws_id)
    if isinstance(flow_evt, FlowGate):
        flow_evt.note_full()  # also counted, so a re-assertion holds the bounded gate (#6553)
    elif flow_evt is not None:
        flow_evt.clear()
    if flow_evt is not None:
        logger.debug("Flow control: paused (buffer_full)")


async def handle_buffer_ready(websocket: WebSocket, state: StreamState) -> None:
    ws_id = _ws_id(websocket)
    flow_evt = state.flow_events.get(ws_id)
    if isinstance(flow_evt, FlowGate):
        flow_evt.note_ready()
    elif flow_evt is not None:
        flow_evt.set()
    if flow_evt is not None:
        logger.debug("Flow control: resumed (buffer_ready)")


async def handle_stop(websocket: WebSocket, state: StreamState) -> None:
    logger.info("Received stop command via WebSocket")
    ws_id = _ws_id(websocket)
    # Not routed through playback_commands._cancel_prior_task: a stop also clears the settings
    # snapshot and awaits outside the process-wide transition lock (#4704, #5319). The pop and the
    # cancel-token step are the shared stream_cancel helpers (#6292).
    async with playback_event_sequencer.transition_lock:
        async with state.active_tasks_lock:
            task, cancel_event = detach_stream(state, ws_id, clear_settings=True, pop_cancel_event=True)
        task = signal_cancel(task, cancel_event)
        event_seq = playback_event_sequencer.next_transport_seq()
    # #5319: await the cancelled task's teardown OUTSIDE transition_lock. That
    # lock is process-wide — every WS connection's pause/resume/stop and the
    # REST PlaybackService contend on it — and the teardown is unbounded
    # (stream_enhanced's `to_thread(processor.close)` queues on IO_EXECUTOR).
    # The stop's position in the transport order is fixed by the seq drawn
    # above; the dying task draws no seq of its own, so nothing needs the lock
    # past this point. Still awaited before `playback_stopped` is sent, so the
    # old stream has quiesced on this socket by the time the client hears it.
    if task is not None:
        await await_cancelled_task(task, logger)
        logger.info("Cancelled active streaming task")
    await safe_send_text(
        websocket,
        {"type": "playback_stopped", "data": {"state": "stopped", "seq": event_seq}},
    )
