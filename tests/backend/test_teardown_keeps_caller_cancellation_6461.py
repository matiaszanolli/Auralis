"""Tearing a connection down must not swallow the teardown task's own cancellation (#6461).

``teardown_connection`` cancelled the heartbeat and the stream task and awaited each behind a bare
``except CancelledError: pass``. A second cancel aimed at the teardown itself (a shutdown that
cancels the endpoint again) surfaces at the same ``await`` and was dropped, so the handler ran on
as if nothing had asked it to stop. Both waits now go through ``await_cancelled_task``, with the
release step in ``finally`` so ``manager.disconnect`` still runs. ``FingerprintQueue.stop``
had the same shape (C3-06).
"""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

_BACKEND = str(Path(__file__).resolve().parents[2] / "auralis-web" / "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from analysis.fingerprint_queue import FingerprintQueue  # noqa: E402
from core.audio_stream_controller import ws_id as _ws_id  # noqa: E402
from ws_handlers.connection import setup_connection, teardown_connection  # noqa: E402
from ws_handlers.context import StreamState  # noqa: E402

pytestmark = pytest.mark.asyncio


class _SlowToUnwind:
    """A task that needs the test's say-so to finish handling its own cancellation."""

    def __init__(self) -> None:
        self.release = asyncio.Event()
        self.cancelled = asyncio.Event()
        self.task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            self.cancelled.set()
            # Absorb any further cancel (teardown cancels the awaited task too) until released.
            while not self.release.is_set():
                try:
                    await self.release.wait()
                except asyncio.CancelledError:
                    continue
            raise


def _state() -> StreamState:
    return StreamState(
        active_tasks={},
        active_tasks_lock=asyncio.Lock(),
        pause_events={},
        flow_events={},
    )


async def _cancel_while_waiting(waiter: asyncio.Task, slow: _SlowToUnwind) -> None:
    await slow.cancelled.wait()  # teardown is now parked on the cancelled task
    waiter.cancel()
    await asyncio.sleep(0)
    slow.release.set()


@pytest.mark.parametrize("site", ["heartbeat", "stream"])
async def test_cancelling_teardown_propagates_and_still_disconnects(site):
    ws = MagicMock()
    state = _state()
    manager = MagicMock()
    manager.disconnect = AsyncMock()
    limiter = MagicMock()

    slow = _SlowToUnwind()
    idle = asyncio.create_task(asyncio.sleep(3600))
    if site == "heartbeat":
        heartbeat = slow.task
        state.active_tasks[_ws_id(ws)] = idle
    else:
        heartbeat = idle
        state.active_tasks[_ws_id(ws)] = slow.task

    waiter = asyncio.create_task(teardown_connection(ws, heartbeat, state, manager, limiter))
    await _cancel_while_waiting(waiter, slow)

    with pytest.raises(asyncio.CancelledError):
        await waiter
    manager.disconnect.assert_awaited_once_with(ws)
    limiter.cleanup.assert_called_once_with(ws)
    assert state.active_tasks == {}
    if site == "heartbeat":
        assert idle.cancelled()
    idle.cancel()


async def test_ordinary_disconnect_runs_every_step():
    ws = MagicMock()
    state = _state()
    manager = MagicMock()
    manager.disconnect = AsyncMock()
    limiter = MagicMock()
    heartbeat = asyncio.create_task(asyncio.sleep(3600))
    stream = asyncio.create_task(asyncio.sleep(3600))
    state.active_tasks[_ws_id(ws)] = stream

    await teardown_connection(ws, heartbeat, state, manager, limiter)

    assert heartbeat.cancelled() and stream.cancelled()
    assert state.active_tasks == {}
    manager.disconnect.assert_awaited_once_with(ws)


async def test_fingerprint_queue_stop_propagates_its_callers_cancellation():
    queue = FingerprintQueue(MagicMock(), lambda _track_id: None)
    slow = _SlowToUnwind()
    queue._worker_task = slow.task
    queue.enqueue(7)

    waiter = asyncio.create_task(queue.stop())
    await _cancel_while_waiting(waiter, slow)

    with pytest.raises(asyncio.CancelledError):
        await waiter
    assert queue._worker_task is None
    # Pending work was dropped even on the cancelled path: 7 is no longer "already queued".
    assert queue.enqueue(7) is True


async def test_fingerprint_queue_stop_completes_normally():
    queue = FingerprintQueue(MagicMock(), lambda _track_id: None)
    queue._worker_task = asyncio.create_task(asyncio.sleep(3600))
    await queue.stop()
    assert queue._worker_task is None


async def test_cancel_initial_sync_unregisters_socket():
    manager = AsyncMock()
    ws = AsyncMock()
    sending = asyncio.Event()

    async def stalled_send(_text):
        sending.set()
        await asyncio.Event().wait()

    ws.send_text.side_effect = stalled_send
    task = asyncio.create_task(setup_connection(ws, manager, dict, None))
    await asyncio.wait_for(sending.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    manager.disconnect.assert_awaited_once_with(ws)
    assert all(t.get_name() != f"ws_heartbeat_{_ws_id(ws)}" for t in asyncio.all_tasks())
