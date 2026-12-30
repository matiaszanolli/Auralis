"""A single-flight follower stops polling once its stream has ended (#6491).

A stream that misses a chunk another stream is rendering parks an executor thread in
``wait_for_leader``, which polls only the stream's ``chunk_cancel_event``. A chunk wait that
hits CHUNK_PROCESS_TIMEOUT ends the stream normally, and nothing set that event, so the
abandoned follower polled until its leader finished: a leader that never does (a stalled
mount) parked one stream-pool thread per timed-out follower.
"""

import asyncio
import sys
import threading
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web/backend"))

from core import chunk_streaming  # noqa: E402
from core.audio_stream_controller import AudioStreamController  # noqa: E402
from core.chunk_single_flight import chunk_flights  # noqa: E402
from core.chunk_stream_state import ChunkCancelledError  # noqa: E402
from core.stream_enhanced_lifecycle import StreamFlavour, run_enhanced_stream  # noqa: E402

KEY = "track-1-chunk-3"


def _processor(cancel_event: threading.Event) -> MagicMock:
    p = MagicMock()
    p.total_chunks = 9
    p.duration = 90.0
    p._cancel_event = cancel_event
    p._path_cache.cache_key = MagicMock(return_value=KEY)
    p._lookup_cached_chunk = lambda idx: None
    return p


def _controller(built: list) -> AudioStreamController:
    controller = AudioStreamController()
    controller._get_repository_factory = lambda: MagicMock()

    def processor_class(*, cancel_event, **kwargs):
        built.append(_processor(cancel_event))
        return built[-1]

    controller.chunked_processor_class = processor_class
    return controller


async def _run_stream(controller, body) -> None:
    flavour = StreamFlavour(stopped_log="stopped", failed_log="failed")
    ws = AsyncMock()
    ws.client_state.name = "CONNECTED"
    with patch(
        "core.stream_enhanced_lifecycle.resolve_and_validate_track",
        new=AsyncMock(return_value=(MagicMock(), "/fake/track.wav")),
    ):
        await run_enhanced_stream(
            controller, 1, "adaptive", 1.0, ws,
            flavour=flavour, validate_file_path=MagicMock(), body=body,
        )


def _start_follower(processor, outcome: list) -> threading.Thread:
    def target():
        try:
            chunk_streaming.process_chunk(processor, 3)
            outcome.append("returned")
        except ChunkCancelledError:
            outcome.append("abandoned")
        except BaseException as exc:  # noqa: BLE001 - surfaced to the asserting thread
            outcome.append(exc)

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    return thread


@pytest.mark.asyncio
async def test_a_follower_exits_after_the_stream_ends_normally():
    """The pump's timeout branch breaks out and the body returns: no exception, no cancel."""
    built: list = []
    outcome: list = []
    leader = chunk_flights.claim(KEY)  # another stream's render that never finishes
    assert leader.leader
    holder: dict = {}

    async def body(stream, filepath):
        follower = _start_follower(_processor(stream.chunk_cancel_event), outcome)
        holder["thread"], holder["event"] = follower, stream.chunk_cancel_event
        await asyncio.sleep(0.3)  # long enough to be parked in wait_for_leader (it polls every 0.1s)
        assert follower.is_alive() and not stream.chunk_cancel_event.is_set()  # the stream is live

    try:
        await _run_stream(_controller(built), body)
        holder["thread"].join(timeout=3)

        assert holder["event"].is_set()
        assert not holder["thread"].is_alive(), "the follower is still polling for the leader"
        assert outcome == ["abandoned"]
    finally:
        chunk_flights.release(leader)


@pytest.mark.asyncio
async def test_a_follower_exits_after_the_stream_fails():
    built: list = []
    outcome: list = []
    leader = chunk_flights.claim(KEY)
    holder: dict = {}

    async def body(stream, filepath):
        holder["thread"] = _start_follower(_processor(stream.chunk_cancel_event), outcome)
        holder["event"] = stream.chunk_cancel_event
        raise RuntimeError("the stream body failed")

    try:
        await _run_stream(_controller(built), body)
        holder["thread"].join(timeout=3)

        assert holder["event"].is_set()
        assert not holder["thread"].is_alive()
        assert outcome == ["abandoned"]
    finally:
        chunk_flights.release(leader)


@pytest.mark.asyncio
async def test_the_stream_releases_its_permit_and_its_flight_map_drains():
    built: list = []

    async def body(stream, filepath):
        return None

    controller = _controller(built)
    before = controller._stream_semaphore._value
    await _run_stream(controller, body)

    assert controller._stream_semaphore._value == before
    assert chunk_flights.in_flight() == 0
