"""Play identity crosses validation, rate limiting and the task boundary for both modes."""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "auralis-web" / "backend"))

from core.play_request import request_fields
from core.stream_lifecycle import send_stream_start
from core.stream_notifications import send_error
from routers import system
from ws_handlers import playback_commands
from ws_handlers.context import StreamState

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("mode", ["normal", "enhanced"])
async def test_rejection_identifies_the_play_across_the_endpoint(monkeypatch, mode):
    ws = Mock(send_text=AsyncMock())
    message = {"type": f"play_{mode}", "data": {"track_id": 7, "request_id": "attempt-3"}}
    ws.receive = AsyncMock(side_effect=[
        {"type": "websocket.receive", "text": json.dumps(message)},
        {"type": "websocket.disconnect", "code": 1000},
    ])
    monkeypatch.setattr(system.ws_connection, "setup_connection", AsyncMock(return_value=("key", Mock(), Mock())))
    monkeypatch.setattr(system.ws_connection, "teardown_connection", AsyncMock())
    monkeypatch.setattr(system._rate_limiter, "check_rate_limit", Mock(return_value=(False, "wait")))
    await system.websocket_endpoint(ws, Mock())
    error = json.loads(ws.send_text.await_args.args[0])
    assert error["error"] == "rate_limit_exceeded"
    assert error["command"] == message["type"]
    assert error["request_id"] == "attempt-3"


@pytest.mark.parametrize("mode", ["normal", "enhanced"])
@pytest.mark.parametrize("attempt", ["attempt-2", None, "x" * 129])
async def test_play_replies_inherit_only_their_attempt(mode, attempt):
    ws = Mock(send_text=AsyncMock())
    controller = Mock(_safe_send=AsyncMock(return_value=True))
    state = StreamState(active_tasks={}, active_tasks_lock=asyncio.Lock(), pause_events={}, flow_events={})

    async def stream(*args, **kwargs):
        await send_stream_start(controller, ws, 7, "adaptive", 1.0, 44100, 2, 1, 15.0, 8.0)
        await send_error(controller, ws, 7, "failed")

    deps = Mock(stream_normal=stream, stream_audio=stream)
    deps.get_enhancement_settings.return_value = {"enabled": True, "preset": "adaptive", "intensity": 1.0}
    handler = getattr(playback_commands, f"handle_play_{mode}")
    data = {"track_id": 0}
    if attempt is not None:
        data["request_id"] = attempt
    message = {"type": f"play_{mode}", "data": data}
    expected = attempt if attempt == "attempt-2" else None
    await handler(ws, message, state, deps)
    rejection = json.loads(ws.send_text.await_args.args[0])
    assert rejection["error"] == "invalid_track_id"
    assert rejection.get("request_id") == expected

    data["track_id"] = 7
    await handler(ws, message, state, deps)
    assert request_fields() == {}
    await asyncio.gather(*state.active_tasks.values())
    frames = [call.args[1] for call in controller._safe_send.await_args_list]
    assert [frame["type"] for frame in frames] == ["audio_stream_start", "audio_stream_error"]
    assert [frame["data"].get("request_id") for frame in frames] == [expected, expected]
