#!/usr/bin/env python3

"""
Stream pause/flow gates
~~~~~~~~~~~~~~~~~~~~~~~

Per-WebSocket events the streaming pumps wait on between chunks. They live in
``core`` rather than ``routers.system`` because the pumps are the consumers:
three of them used to import the registries from the router module at call
time, which put a router import inside the audio path and made each pump a
copy of the same four-line gate (#5761). ``routers.system`` now imports the
registries from here and hands them to the WebSocket handlers through
``StreamState``.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import asyncio
import logging
import threading

from fastapi import WebSocket

from . import audio_stream_controller as _asc

logger = logging.getLogger(__name__)

#: Upper bound on how long a chunk pump may park on the client's flow gate
#: (#5863). The client's ``buffer_ready`` was evaluated only when the next
#: chunk arrived — but after ``buffer_full`` this very wait is what stops
#: the chunks, so a lost resume signal parked the stream forever. A bound
#: turns an unbounded truncation into a bounded stall plus a log line.
FLOW_GATE_TIMEOUT_S = 30.0


class FlowGate(asyncio.Event):
    """A stream's flow event that remembers the client's buffer_full signals (#6553).

    The #5863 bound forces one chunk past an unanswered ``buffer_full`` in case
    the client's ``buffer_ready`` was lost. A client that is merely paused never
    drains, so it never sends ``buffer_ready``; the bound then fed it one chunk
    per timeout until its PCM ring overflowed and dropped audio. The client now
    re-asserts ``buffer_full`` for a chunk that lands above its pause mark, and
    the gate stops forcing once it has heard that since its last forced chunk.
    """

    def __init__(self) -> None:
        super().__init__()
        self.full_signals = 0
        self.forced_at: int | None = None  # full_signals when a timeout last forced a chunk

    def note_full(self) -> None:
        self.clear()
        self.full_signals += 1

    def note_ready(self) -> None:
        self.forced_at = None  # a new flow-pause episode starts with one forced chunk again
        self.set()

    def may_force_after_timeout(self) -> bool:
        """Force a chunk only if the client has not re-asserted buffer_full since the last forced one."""
        if self.forced_at is not None and self.full_signals > self.forced_at:
            return False
        self.forced_at = self.full_signals
        return True

# Per-WebSocket pause events: when clear, streaming loops sleep; when set, they proceed.
# This avoids destroying the streaming task on pause (#2106).
stream_pause_events: dict[str, asyncio.Event] = {}

# Per-WebSocket flow control events: when clear, backend stops sending chunks
# (frontend buffer is full); when set, backend continues streaming.
# Separate from pause events — pause is user-initiated, flow is buffer-driven.
stream_flow_events: dict[str, asyncio.Event] = {}

# Per-WebSocket cooperative-cancel signal for in-flight chunk DSP (#4815). The stream entry
# points create one threading.Event per active stream and set()/pop() it here;
# _cancel_prior_task / handle_stop set() it before cancelling so an abandoned chunk's executor
# thread can bail out early instead of running to completion unreferenced.
stream_chunk_cancel_events: dict[str, threading.Event] = {}


async def wait_for_stream_gates(websocket: WebSocket) -> None:
    """Block until this connection is neither paused nor flow-controlled.

    The flow gate is bounded (#5863): on timeout, log and resume rather
    than park the stream forever — the client's drain watch or its next
    flow signal re-syncs the buffer state. A client that re-asserted
    buffer_full after the last forced chunk is alive and full (paused), so
    the gate keeps waiting for its buffer_ready instead (#6553). The pause gate is unbounded,
    and since #6725 nothing closes it: the WS pause/resume handlers are reports that
    never gate the stream, so the renderer's own engine and the flow gate do the pausing.
    """
    key = _asc.ws_id(websocket)
    pause_evt = stream_pause_events.get(key)
    if pause_evt is not None:
        await pause_evt.wait()
    flow_evt = stream_flow_events.get(key)
    if flow_evt is not None:
        if flow_evt.is_set():
            return
        while True:
            try:
                await asyncio.wait_for(flow_evt.wait(), timeout=FLOW_GATE_TIMEOUT_S)
                return
            except TimeoutError:
                if flow_evt.is_set():
                    return  # buffer_ready landed as the wait timed out: not a forced chunk
                if isinstance(flow_evt, FlowGate) and not flow_evt.may_force_after_timeout():
                    continue  # the client said 'still full' after our last forced chunk
                logger.warning(
                    f"Stream flow gate for {key} did not clear within "
                    f"{FLOW_GATE_TIMEOUT_S}s (lost buffer_ready?); resuming delivery (#5863)"
                )
                return
