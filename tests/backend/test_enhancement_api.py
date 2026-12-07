"""
Tests for Enhancement Router
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Tests for the enhancement settings API endpoints.

Coverage:
- POST /api/player/enhancement/toggle - Enable/disable enhancement
- POST /api/player/enhancement/preset - Change preset
- POST /api/player/enhancement/intensity - Adjust intensity
- GET /api/player/enhancement/status - Get current settings
- GET /api/processing/parameters - Get processing parameters

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import sys
from pathlib import Path

import pytest

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))


class TestToggleEnhancement:
    """Test POST /api/player/enhancement/toggle"""

    def test_toggle_enhancement_enable(self, client):
        """Test enabling enhancement"""
        # `enabled` is a JSON body field (ToggleEnhancementRequest), not a query
        # param: #2485 moved every enhancement mutation endpoint off query
        # strings onto Pydantic bodies. Sent as `?enabled=true` the required
        # body is simply absent, so the request 422s on "body: Field required"
        # and the handler never runs (#5089 -- previously masked by the
        # Origin-check 403, which rejected this POST before validation).
        response = client.post("/api/player/enhancement/toggle", json={"enabled": True})

        assert response.status_code == 200
        data = response.json()
        assert "settings" in data
        assert data["settings"]["enabled"] is True
        assert "message" in data

    def test_toggle_enhancement_disable(self, client):
        """Test disabling enhancement"""
        # JSON body, not a query param -- see test_toggle_enhancement_enable.
        response = client.post("/api/player/enhancement/toggle", json={"enabled": False})

        assert response.status_code == 200
        data = response.json()
        assert data["settings"]["enabled"] is False

    def test_toggle_enhancement_missing_parameter(self, client):
        """Test toggle without enabled parameter"""
        response = client.post("/api/player/enhancement/toggle")

        # Should return 422 (validation error)
        assert response.status_code == 422

    def test_toggle_enhancement_invalid_type(self, client):
        """Test toggle with invalid boolean value"""
        # Must go in the body to actually exercise boolean coercion: as
        # `?enabled=invalid` this 422'd on the missing body instead, making the
        # test indistinguishable from test_toggle_enhancement_missing_parameter
        # above and blind to the field's type constraint (#5089).
        response = client.post("/api/player/enhancement/toggle", json={"enabled": "invalid"})

        assert response.status_code == 422
        assert response.json()["errors"][0]["field"] == "body.enabled"


class TestSetEnhancementPreset:
    """Test POST /api/player/enhancement/preset"""

    def test_set_preset_valid(self, client):
        """Test setting valid preset"""
        # JSON body (SetPresetRequest), not a query param -- see
        # test_toggle_enhancement_enable re: #2485. /api/player/enhancement/*
        # carries no RateLimitMiddleware rule, so no reset_rate_limits needed
        # (only /api/files/upload, /api/processing, /api/library/scan and
        # /api/similarity are limited).
        #
        # 'adaptive' is the only preset now (VALID_PRESETS/
        # EnhancementPresetLiteral narrowed from five presets down to one --
        # 'gentle'/'warm'/'bright'/'punchy' are no longer valid input at all).
        response = client.post("/api/player/enhancement/preset", json={"preset": "adaptive"})

        assert response.status_code == 200
        data = response.json()
        assert data["settings"]["preset"] == "adaptive"

    def test_set_preset_case_insensitive(self, client):
        """Test that preset names are case-insensitive"""
        # SetPresetRequest.lowercase_preset is a mode="before" validator, so the
        # canonical Literal still enforces the closed set after lowering.
        response = client.post("/api/player/enhancement/preset", json={"preset": "ADAPTIVE"})

        assert response.status_code == 200
        data = response.json()
        assert data["settings"]["preset"] == "adaptive"

    def test_set_preset_invalid(self, client):
        """Test setting invalid preset"""
        response = client.post(
            "/api/player/enhancement/preset", json={"preset": "invalid_preset"}
        )

        # 422, not 400: the preset constraint is `EnhancementPresetLiteral`
        # (#4424 made it the single source of truth in schemas/), so an
        # unknown value is rejected by Pydantic during request validation and
        # surfaces through config/app.py's RequestValidationError handler as
        # {"detail": "Validation error", "errors": [...]}. The handler never
        # runs, so there is no hand-rolled 400 "Invalid preset" to assert on --
        # that phrasing predates the Literal (#5089).
        assert response.status_code == 422
        error = response.json()["errors"][0]
        assert error["field"] == "body.preset"
        # The Literal now has one member, so Pydantic's message is singular
        # ("Input should be 'adaptive'") rather than an enumeration.
        assert "'adaptive'" in error["message"]

    def test_set_preset_missing_parameter(self, client):
        """Test preset change without preset parameter"""
        response = client.post("/api/player/enhancement/preset")

        assert response.status_code == 422


class TestSetEnhancementIntensity:
    """Test POST /api/player/enhancement/intensity"""

    def test_set_intensity_valid(self, client):
        """Test setting valid intensity values"""
        for intensity in [0.0, 0.5, 1.0]:
            response = client.post("/api/player/enhancement/intensity", json={"intensity": intensity})

            assert response.status_code == 200
            data = response.json()
            assert data["settings"]["intensity"] == intensity

    def test_set_intensity_boundary_values(self, client):
        """Test intensity at exact boundaries"""
        # Test minimum
        response = client.post("/api/player/enhancement/intensity", json={"intensity": 0.0})
        assert response.status_code == 200

        # Test maximum
        response = client.post("/api/player/enhancement/intensity", json={"intensity": 1.0})
        assert response.status_code == 200

    def test_set_intensity_below_minimum(self, client):
        """Intensity below 0.0 is rejected, not silently clamped (#4600).

        This endpoint used to clamp and return 200 carrying a value the caller
        never sent, while PUT /api/settings 422'd the identical input. Both now
        share EnhancementIntensity.
        """
        response = client.post("/api/player/enhancement/intensity", json={"intensity": -0.1})

        assert response.status_code == 422

    def test_set_intensity_above_maximum(self, client):
        """Intensity above 1.0 is rejected, not silently clamped (#4600)."""
        response = client.post("/api/player/enhancement/intensity", json={"intensity": 1.1})

        assert response.status_code == 422

    def test_set_intensity_rejects_non_finite(self, client):
        """NaN was the sharp case: the old clamp turned it into 1.0 (#4600)."""
        for body in ('{"intensity": NaN}', '{"intensity": Infinity}'):
            response = client.post(
                "/api/player/enhancement/intensity",
                content=body,
                headers={"Content-Type": "application/json"},
            )
            assert response.status_code == 422, body

    def test_set_intensity_missing_parameter(self, client):
        """Test intensity change without body"""
        response = client.post("/api/player/enhancement/intensity")

        assert response.status_code == 422

    def test_set_intensity_invalid_type(self, client):
        """Test intensity with non-numeric value"""
        response = client.post("/api/player/enhancement/intensity", json={"intensity": "invalid"})

        assert response.status_code == 422


class TestGetEnhancementStatus:
    """Test GET /api/player/enhancement/status"""

    def test_get_enhancement_status(self, client):
        """Test getting current enhancement status"""
        response = client.get("/api/player/enhancement/status")

        assert response.status_code == 200
        data = response.json()
        assert "enabled" in data
        assert "preset" in data
        assert "intensity" in data
        assert isinstance(data["enabled"], bool)
        assert isinstance(data["preset"], str)
        assert isinstance(data["intensity"], (int, float))

    def test_get_enhancement_status_accepts_get_only(self, client):
        """Test that status endpoint only accepts GET"""
        response = client.post("/api/player/enhancement/status")
        assert response.status_code == 405  # Method Not Allowed


class TestGetProcessingParameters:
    """Test GET /api/processing/parameters"""

    def test_get_processing_parameters_returns_defaults(self, client):
        """Test that endpoint returns default values when no track processed"""
        response = client.get("/api/processing/parameters")

        assert response.status_code == 200
        data = response.json()

        # Check all required fields present
        assert "spectral_balance" in data
        assert "dynamic_range" in data
        assert "energy_level" not in data  # the axis was removed: nothing read it (#6123)
        assert "target_lufs" in data
        assert "peak_target_db" not in data  # reporting-only, no stage read it (#6650)
        assert "bass_boost" in data
        assert "air_boost" in data
        assert "compression_amount" in data
        assert "expansion_amount" not in data  # the expansion stage and its params are gone (#5561, #6650)
        assert "stereo_width" in data

    def test_processing_parameters_field_types(self, client):
        """Test that all fields have correct types"""
        response = client.get("/api/processing/parameters")
        data = response.json()

        # All values should be numeric
        for key, value in data.items():
            assert isinstance(value, (int, float)), f"{key} should be numeric"

    def test_processing_parameters_value_ranges(self, client):
        """Test that coordinate values are in valid range"""
        response = client.get("/api/processing/parameters")
        data = response.json()

        # Coordinates should be 0-1
        assert 0.0 <= data["spectral_balance"] <= 1.0
        assert 0.0 <= data["dynamic_range"] <= 1.0

    def test_processing_parameters_accepts_get_only(self, client):
        """Test that endpoint only accepts GET requests"""
        response = client.post("/api/processing/parameters")
        assert response.status_code == 405  # Method Not Allowed


class TestClearProcessingCacheRemoved:
    """POST /api/player/enhancement/cache/clear was removed (fixes #3835 /
    BE-PE-2). It operated on `processing_cache`, a dict nothing in the
    codebase ever wrote to — the endpoint always reported "0 items removed"
    regardless of real cache state, an actively misleading API surface. The
    real invalidation path (streamlined cache manager) already runs from
    set_enhancement_intensity/set_enhancement_preset; see #2504.
    """

    def test_clear_cache_endpoint_no_longer_exists(self, client):
        """The dead endpoint must not resolve to any API route. 404 in dev
        mode; 405 when main.py's StaticFiles catch-all mount is active
        (production-like test config) and "handles" the unmatched path as a
        potential static GET, rejecting the POST method — either way, no
        enhancement-router handler runs."""
        response = client.post("/api/player/enhancement/cache/clear")
        assert response.status_code in (404, 405)


class TestEnhancementIntegration:
    """Integration tests for enhancement endpoints"""

    def test_workflow_enable_change_preset_adjust_intensity(self, client):
        """Test complete workflow: enable → change preset → adjust intensity"""
        # All three take JSON bodies, not query params (#2485 / #5089) -- see
        # test_toggle_enhancement_enable.
        # 1. Enable enhancement
        response = client.post("/api/player/enhancement/toggle", json={"enabled": True})
        assert response.status_code == 200

        # 2. Change preset ('adaptive' is the only valid one)
        response = client.post("/api/player/enhancement/preset", json={"preset": "adaptive"})
        assert response.status_code == 200

        # 3. Adjust intensity
        response = client.post("/api/player/enhancement/intensity", json={"intensity": 0.7})
        assert response.status_code == 200

        # 4. Verify final state
        response = client.get("/api/player/enhancement/status")
        assert response.status_code == 200
        data = response.json()
        assert data["enabled"] is True
        assert data["preset"] == "adaptive"
        assert data["intensity"] == 0.7

    def test_multiple_preset_changes(self, client):
        """Repeated preset-set calls are idempotent.

        There is only one valid preset now ('adaptive'), so this can no
        longer cycle through several distinct values -- it instead pins that
        setting the same, only preset repeatedly stays correct and stable.
        """
        for _ in range(5):
            response = client.post("/api/player/enhancement/preset", json={"preset": "adaptive"})
            assert response.status_code == 200
            assert response.json()["settings"]["preset"] == "adaptive"
