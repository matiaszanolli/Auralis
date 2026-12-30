"""
Enhancement payloads — wire payload contracts for backend WebSocket broadcasts (#6269).

Part of the ``websocket/outbound/`` payload split of ``outbound_messages.py``;
:func:`websocket.outbound_messages.broadcast_typed` and its overloads remain
the single broadcast entry point that ties these TypedDicts to their message
discriminators.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from typing import Any, TypedDict

from player_state import SERVER_INSTANCE_ID
from schemas import DEFAULT_INTENSITY, DEFAULT_PRESET

from schemas import EnhancementPresetLiteral as EnhancementPreset

class EnhancementSettingsChangedPayload(TypedDict):
    enabled: bool
    preset: EnhancementPreset
    intensity: float
    revision: int
    server_instance_id: str


_revision = 0


def settings_snapshot(settings: dict[str, Any], *, publish: bool = False) -> EnhancementSettingsChangedPayload:
    """Detach each REST/WS payload from the shared mutable runtime settings."""
    global _revision
    if publish:
        _revision += 1
    return {
        "enabled": settings.get("enabled", True),
        "preset": settings.get("preset", DEFAULT_PRESET),
        "intensity": settings.get("intensity", DEFAULT_INTENSITY),
        "revision": _revision,
        "server_instance_id": SERVER_INSTANCE_ID,
    }
