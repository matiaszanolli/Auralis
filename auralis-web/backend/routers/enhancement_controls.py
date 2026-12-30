"""
Enhancement toggle / preset / intensity / status handlers (split from enhancement.py, #5831).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import logging
from fastapi import Depends
from typing import Any
from websocket.outbound.enhancement import settings_snapshot
from websocket.outbound_messages import broadcast_typed
from ws_handlers.enhancement_params import note_settings_change
import asyncio

from .enhancement_updates import ordered_update
from .dependencies import with_error_handling
from .enhancement_deps import _get_connection_manager, _get_enhancement_settings, _get_repository_factory
from .enhancement_models import SetIntensityRequest, SetPresetRequest, ToggleEnhancementRequest

logger = logging.getLogger(__name__)


async def _persist_enhancement_setting(repos: Any, fields: dict[str, Any]) -> None:
    """Write a live enhancement-setting change through to the DB (#4587) —
    the runtime-to-DB half of keeping the Settings dialog and the
    Enhancement Panel in sync. ``fields`` uses ``UserSettings`` column names
    (``auto_enhance``/``default_preset``/``enhancement_intensity``), not the
    runtime dict's shorter ``enabled``/``preset``/``intensity`` keys.

    Tolerant of failure, same as ``settings.py``'s ``_notify_scanner()``: the
    runtime change these callers already applied is the primary effect and
    must not be undone by a DB hiccup — a failed persist just means the
    change won't survive the next restart, which is the pre-fix behaviour,
    not a new regression.
    """
    try:
        await asyncio.to_thread(repos.settings.update_settings, fields)
    except Exception as exc:
        logger.warning(f"Failed to persist enhancement setting {fields}: {exc}")


@with_error_handling("toggle enhancement")
@ordered_update
async def toggle_enhancement(
    body: ToggleEnhancementRequest,
    enhancement_settings: dict[str, Any] = Depends(_get_enhancement_settings),
    connection_manager: Any = Depends(_get_connection_manager),
    repos: Any = Depends(_get_repository_factory),
) -> dict[str, Any]:
    """
    Enable or disable real-time audio enhancement.

    The client re-issues its stream after this returns, and that stream renders
    the upcoming chunks with the new settings (#5908).

    Args:
        enabled: Boolean to enable/disable enhancement

    Returns:
        dict: Status message and current settings

    Raises:
        HTTPException: If toggling fails
    """
    enabled = body.enabled
    if repos is not None and enhancement_settings.get("enabled") != enabled:
        await _persist_enhancement_setting(repos, {"auto_enhance": enabled})
    enhancement_settings["enabled"] = enabled
    snapshot = settings_snapshot(enhancement_settings, publish=True)
    await broadcast_typed(connection_manager, "enhancement_settings_changed", snapshot)
    return {"message": f"Enhancement {'enabled' if enabled else 'disabled'}", "settings": snapshot}


@with_error_handling("change preset")
@ordered_update
async def set_enhancement_preset(
    body: SetPresetRequest,
    enhancement_settings: dict[str, Any] = Depends(_get_enhancement_settings),
    connection_manager: Any = Depends(_get_connection_manager),
    repos: Any = Depends(_get_repository_factory),
) -> dict[str, Any]:
    """
    Change the enhancement preset.

    Args:
        preset: Preset name (only 'adaptive' is valid; see schemas.VALID_PRESETS)

    Returns:
        dict: Status message and current settings

    Raises:
        HTTPException: If preset is invalid or change fails
    """
    preset = body.preset
    if repos is not None and enhancement_settings.get("preset") != preset:
        await _persist_enhancement_setting(repos, {"default_preset": preset})
    enhancement_settings["preset"] = preset
    note_settings_change(enhancement_settings["preset"], enhancement_settings["intensity"])
    snapshot = settings_snapshot(enhancement_settings, publish=True)
    await broadcast_typed(connection_manager, "enhancement_settings_changed", snapshot)
    return {"message": f"Preset changed to {preset}", "settings": snapshot}


@with_error_handling("set intensity")
@ordered_update
async def set_enhancement_intensity(
    body: SetIntensityRequest,
    enhancement_settings: dict[str, Any] = Depends(_get_enhancement_settings),
    connection_manager: Any = Depends(_get_connection_manager),
    repos: Any = Depends(_get_repository_factory),
) -> dict[str, Any]:
    """
    Adjust the enhancement intensity.

    Args:
        body: JSON body with a finite intensity between 0.0 and 1.0; anything else is
            rejected with 422 by SetIntensityRequest, not clamped (#4600)

    Returns:
        dict: Status message and current settings

    Raises:
        HTTPException: If intensity change fails
    """
    intensity = body.intensity
    if repos is not None and enhancement_settings.get("intensity") != intensity:
        await _persist_enhancement_setting(repos, {"enhancement_intensity": intensity})
    enhancement_settings["intensity"] = intensity
    note_settings_change(enhancement_settings["preset"], enhancement_settings["intensity"])
    snapshot = settings_snapshot(enhancement_settings, publish=True)
    await broadcast_typed(connection_manager, "enhancement_settings_changed", snapshot)
    return {"message": f"Intensity set to {intensity}", "settings": snapshot}


@with_error_handling("get enhancement status")
async def get_enhancement_status(
    enhancement_settings: dict[str, Any] = Depends(_get_enhancement_settings),
) -> dict[str, Any]:
    """
    Get current enhancement settings.

    Returns:
        dict: Current enhancement settings (enabled, preset, intensity)
    """
    return dict(settings_snapshot(enhancement_settings))
