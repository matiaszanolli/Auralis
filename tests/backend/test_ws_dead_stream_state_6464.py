"""The WebSocket stream state carries no write-only registries (#6464).

``active_track_ids`` fed a play-command dedup that #4726 removed, and ``WSDeps.broadcast_manager``
fed a mastering_recommendation broadcast that moved to RecommendationService. Both were still
written (and torn down at every stream exit) but never read.
"""

import asyncio
import inspect
from dataclasses import fields

from routers import system_streams
from ws_handlers.context import StreamState, WSDeps
from ws_handlers.stream_cancel import attach_stream


def test_stream_state_and_deps_have_no_dead_fields():
    assert "active_track_ids" not in {f.name for f in fields(StreamState)}
    assert "broadcast_manager" not in {f.name for f in fields(WSDeps)}
    assert not hasattr(system_streams, "_active_streaming_track_ids")


def test_attach_stream_needs_no_track_id():
    assert list(inspect.signature(attach_stream).parameters) == ["state", "ws_id", "start"]


async def test_a_stream_registers_and_detaches_without_the_registry():
    from ws_handlers.stream_cancel import detach_stream

    state = StreamState(active_tasks={}, active_tasks_lock=asyncio.Lock(), pause_events={}, flow_events={})
    started = asyncio.Event()

    async def stream():
        started.set()
        await asyncio.sleep(3600)

    await attach_stream(state, "ws-1", stream)
    await started.wait()
    async with state.active_tasks_lock:
        task, _ = detach_stream(state, "ws-1", clear_settings=True, pop_cancel_event=True)

    assert task is not None and state.active_tasks == {} and state.pause_events == {}
    task.cancel()
