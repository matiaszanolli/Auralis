"""A renderer's WS pause/resume report reaches PlayerState through PlaybackService (#6725).

Before #6725 the WS handlers only gated the stream and replied to the sender, so
``PlayerState.is_playing`` stayed True after a pause and the position ticker kept
advancing. With a PlaybackService behind ``WSDeps.get_playback_service`` the report
drives the engine and ``set_playing``, and the event is broadcast to every client
(the sender included) instead of being sent to the sender alone.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

_BACKEND = Path(__file__).resolve().parents[2] / "auralis-web" / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from services.playback_service import PlaybackService
from ws_handlers import playback_control


def _deps() -> tuple[SimpleNamespace, MagicMock, MagicMock, MagicMock]:
    player = MagicMock()
    state_manager = MagicMock()
    state_manager.set_playing = AsyncMock(return_value=None)
    connection_manager = MagicMock()
    connection_manager.broadcast = AsyncMock()
    service = PlaybackService(player, state_manager, connection_manager)
    return SimpleNamespace(get_playback_service=lambda: service), player, state_manager, connection_manager


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(playback_control, "safe_send_text", mock)
    return mock


@pytest.mark.asyncio
async def test_pause_report_pauses_the_engine_and_player_state(sent: AsyncMock) -> None:
    deps, player, state_manager, connection_manager = _deps()

    await playback_control.handle_pause(object(), deps)  # type: ignore[arg-type]

    player.pause.assert_called_once_with()
    state_manager.set_playing.assert_awaited_once_with(False, broadcast=False)
    message = connection_manager.broadcast.await_args.args[0]
    assert message["type"] == "playback_paused"
    assert message["data"]["state"] == "paused"
    sent.assert_not_awaited()


@pytest.mark.asyncio
async def test_resume_report_is_announced_as_a_resume_not_a_start(sent: AsyncMock) -> None:
    deps, player, state_manager, connection_manager = _deps()

    await playback_control.handle_resume(object(), deps)  # type: ignore[arg-type]

    player.play.assert_called_once_with()
    state_manager.set_playing.assert_awaited_once_with(True, broadcast=False)
    message = connection_manager.broadcast.await_args.args[0]
    assert message["type"] == "playback_resumed"
    assert message["data"]["state"] == "playing"
    sent.assert_not_awaited()


@pytest.mark.asyncio
async def test_without_a_player_the_report_is_acknowledged_to_the_sender(sent: AsyncMock) -> None:
    deps = SimpleNamespace(get_playback_service=lambda: None)
    websocket = object()

    await playback_control.handle_pause(websocket, deps)  # type: ignore[arg-type]

    assert sent.await_args.args[0] is websocket
    assert sent.await_args.args[1]["type"] == "playback_paused"
