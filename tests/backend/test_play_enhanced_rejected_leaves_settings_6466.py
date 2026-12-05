"""A play_enhanced the server refuses must not move the shared enhancement settings (#6466).

The accepted preset/intensity were written into the process-wide dict before the
``enabled``/``force`` gate that rejects the command, so a refused command still changed what REST
and other connections' fallbacks read.
"""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

_BACKEND = str(Path(__file__).resolve().parents[2] / "auralis-web" / "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from ws_handlers.context import StreamState  # noqa: E402
from ws_handlers.playback_commands import handle_play_enhanced  # noqa: E402

pytestmark = pytest.mark.asyncio


def _state() -> StreamState:
    return StreamState(
        active_tasks={},
        active_tasks_lock=asyncio.Lock(),
        active_track_ids={},
        pause_events={},
        flow_events={},
    )


def _ws() -> MagicMock:
    ws = MagicMock()
    ws.send_text = AsyncMock()
    ws.client_state = MagicMock()
    ws.client_state.name = "CONNECTED"
    return ws


async def _play(settings: dict, **payload):
    deps = MagicMock()
    deps.get_enhancement_settings = lambda: settings
    deps.stream_audio = AsyncMock()
    ws = _ws()
    message = {"type": "play_enhanced", "data": {"track_id": 1, **payload}}
    await handle_play_enhanced(ws, message, _state(), deps)
    return ws


async def test_rejected_command_leaves_settings_unchanged():
    settings = {"enabled": False, "preset": "adaptive", "intensity": 0.25}

    ws = await _play(settings, intensity=0.9)

    assert settings == {"enabled": False, "preset": "adaptive", "intensity": 0.25}
    frame = json.loads(ws.send_text.await_args.args[0])
    assert frame["data"]["code"] == "ENHANCEMENT_DISABLED"


async def test_accepted_command_updates_settings():
    settings = {"enabled": True, "preset": "adaptive", "intensity": 0.25}

    await _play(settings, intensity=0.9)

    assert settings["intensity"] == 0.9


async def test_forced_command_on_disabled_enhancement_is_accepted_and_recorded():
    settings = {"enabled": False, "preset": "adaptive", "intensity": 0.25}

    await _play(settings, intensity=0.9, force=True)

    assert settings["intensity"] == 0.9
