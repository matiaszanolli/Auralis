"""The closed string sets are declared once and imported (#6483).

The repeat-mode set was spelled in PlayerState, RepeatModeRequest, QueueInfoResponse and the
outbound payloads, and the payload re-typed the playback states PlaybackState already defines.
Each copy was self-consistent, so a new mode edited in one place passed mypy while another
model rejected (or emitted) a value the rest did not know.
"""

import re
import sys
from pathlib import Path
from typing import get_args, get_type_hints

_BACKEND = Path(__file__).resolve().parents[2] / "auralis-web" / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from player_state import PlaybackState, PlayerState  # noqa: E402
from routers.player_models import QueueInfoResponse, RepeatModeRequest  # noqa: E402
from schemas import REPEAT_MODES, RepeatMode  # noqa: E402
from websocket.outbound.player import PlayerStatePayload  # noqa: E402
from websocket.outbound.queue import RepeatModeChangedPayload  # noqa: E402

# Any ordering of the three values, quoted either way, anywhere in backend source.
_REPEAT_SET = re.compile(
    r"""["'](?:off|all|one)["']\s*,\s*["'](?:off|all|one)["']\s*,\s*["'](?:off|all|one)["']"""
)
_PLAYBACK_SET = re.compile(r"""["']playing["']\s*,\s*["']paused["']\s*,\s*["']stopped["']""")


def _backend_sources() -> list[Path]:
    return [
        p for p in _BACKEND.rglob("*.py")
        if not {"tests", "__pycache__", ".venv", "node_modules"} & set(p.relative_to(_BACKEND).parts)
    ]


def test_the_repeat_mode_set_is_spelled_once_in_backend_code():
    spelled = [
        (p.relative_to(_BACKEND).as_posix(), m.group(0))
        for p in _backend_sources() for m in _REPEAT_SET.finditer(p.read_text())
    ]
    assert [path for path, _ in spelled] == ["schemas/player.py"], spelled


def test_the_playback_state_set_is_not_re_declared_as_a_literal():
    spelled = [p.relative_to(_BACKEND).as_posix() for p in _backend_sources() if _PLAYBACK_SET.search(p.read_text())]
    assert spelled == []


def test_every_model_uses_the_one_definition():
    assert get_args(RepeatMode) == ("off", "all", "one")
    assert REPEAT_MODES == get_args(RepeatMode)
    assert PlayerState.model_fields["repeat_mode"].annotation == RepeatMode
    assert RepeatModeRequest.model_fields["mode"].annotation == RepeatMode
    assert QueueInfoResponse.model_fields["repeat_mode"].annotation == RepeatMode | None
    assert get_type_hints(RepeatModeChangedPayload)["repeat_mode"] == RepeatMode
    assert get_type_hints(PlayerStatePayload)["repeat_mode"] == RepeatMode


def test_the_payload_state_is_the_playback_state_enum():
    assert get_type_hints(PlayerStatePayload)["state"] is PlaybackState
    assert {s.value for s in PlaybackState} == {"playing", "paused", "stopped", "loading", "error"}
