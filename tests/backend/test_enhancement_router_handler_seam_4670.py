"""
Regression tests for the enhancement router's closure-to-module-level
extraction (#4670).

create_enhancement_router() used to be a ~380-line closure -- every handler
was a nested `async def` reachable only by constructing the whole router
with its full dependency graph. Handlers are now module-level `async def`
functions with FastAPI Depends() defaults; a caller that wants to unit-test
one directly just passes the dependency explicitly as a keyword argument,
bypassing Depends() (and _EnhancementDeps, and the router) entirely.
These tests exist to prove that seam is real, not just that it types.
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from routers.enhancement import (  # noqa: E402
    get_enhancement_status,
    set_enhancement_intensity,
    set_enhancement_preset,
    toggle_enhancement,
)
from routers.enhancement_models import (  # noqa: E402
    SetIntensityRequest,
    SetPresetRequest,
    ToggleEnhancementRequest,
)

pytestmark = pytest.mark.asyncio


def _connection_manager():
    cm = MagicMock()
    cm.broadcast = AsyncMock()
    return cm


async def test_get_enhancement_status_callable_with_a_bare_settings_dict():
    """No router, no _EnhancementDeps, no app -- just the handler and a dict."""
    settings = {"enabled": True, "preset": "adaptive", "intensity": 0.5}

    result = await get_enhancement_status(enhancement_settings=settings)

    assert {key: result[key] for key in settings} == settings
    assert result["revision"] >= 0 and result["server_instance_id"]


async def test_toggle_enhancement_callable_with_bare_stubs():
    settings = {"enabled": False, "preset": "adaptive", "intensity": 1.0}
    cm = _connection_manager()

    result = await toggle_enhancement(
        ToggleEnhancementRequest(enabled=True),
        enhancement_settings=settings,
        connection_manager=cm,
    )

    # The runtime settings dict is shared by reference and mutated in place
    # (#4409) -- the extraction must not have turned it into a copy.
    assert settings["enabled"] is True
    assert result["settings"] == cm.broadcast.await_args[0][0]["data"]
    assert result["settings"] is not settings
    cm.broadcast.assert_awaited_once()
    assert cm.broadcast.await_args[0][0]["type"] == "enhancement_settings_changed"


async def test_set_enhancement_preset_callable_with_bare_stubs():
    # 'adaptive' is the only valid preset (#5332), so the change starts from an
    # unseeded preset.
    settings = {"enabled": True, "preset": None, "intensity": 0.7}
    cm = _connection_manager()

    result = await set_enhancement_preset(
        SetPresetRequest(preset="ADAPTIVE"),  # lowercased by the request model
        enhancement_settings=settings,
        connection_manager=cm,
    )

    assert settings["preset"] == "adaptive"
    assert result["message"] == "Preset changed to adaptive"
    assert cm.broadcast.await_args[0][0]["data"]["preset"] == "adaptive"


async def test_set_preset_request_rejects_a_retired_preset():
    """The request model is the boundary: a retired preset never reaches the
    handler, whatever its casing."""
    from pydantic import ValidationError

    for retired in ("warm", "WARM"):
        with pytest.raises(ValidationError):
            SetPresetRequest(preset=retired)


async def test_set_enhancement_intensity_callable_with_bare_stubs():
    """The handler mutates the shared settings dict and broadcasts."""
    settings = {"enabled": True, "preset": "adaptive", "intensity": 1.0}
    cm = _connection_manager()

    result = await set_enhancement_intensity(
        SetIntensityRequest(intensity=0.25),
        enhancement_settings=settings,
        connection_manager=cm,
    )

    assert settings["intensity"] == 0.25
    assert result["settings"] == cm.broadcast.await_args[0][0]["data"]
    assert result["settings"] is not settings
    assert cm.broadcast.await_args[0][0]["data"]["intensity"] == 0.25
