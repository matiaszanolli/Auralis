"""
Regression tests: bidirectional enhancement-settings sync (#4587)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Two independent desyncs, fixed together since they're the same "runtime dict
vs. persisted UserSettings" gap in opposite directions:

1. Settings -> runtime: PUT /api/settings (and POST /api/settings/reset)
   wrote to the DB but never re-seeded the live `enhancement_settings` dict
   or broadcast the change, so a Settings-dialog save only took effect at
   the next backend restart.
2. Runtime -> Settings: the enhancement router's toggle/preset/intensity
   endpoints mutated the runtime dict but never persisted, so an
   Enhancement Panel change was silently reverted by the next startup's
   `seed_enhancement_settings()` re-seed from the untouched DB row.

Mirrors the fixture patterns already established in
test_settings_router.py (direction 1) and test_preset_intensity_prewarm_4425.py
(direction 2) rather than inventing new ones.

'adaptive' is the only valid preset since c195ac80 (#5332). A preset *change*
therefore starts from an unseeded runtime preset (None) in these tests: that
still drives every "the value moved" branch, which is what these regressions
guard. Retired presets ('warm', ...) appear only as rejected input.
"""

import asyncio
import json
import threading
import sys
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

_BACKEND = str(Path(__file__).resolve().parent.parent.parent / "auralis-web" / "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from routers.enhancement import create_enhancement_router  # noqa: E402
from routers.settings import create_settings_router  # noqa: E402

# ============================================================================
# Direction 1: PUT /api/settings / POST /api/settings/reset -> runtime dict
# ============================================================================

_DEFAULT_SETTINGS = {
    "id": 1,
    "scan_folders": [],
    "file_types": ["mp3", "flac"],
    "auto_scan": False,
    "scan_interval": 3600,
    "volume": 0.8,
    "output_device": "default",
    "bit_depth": 16,
    "sample_rate": 44100,
    "theme": "dark",
    "language": "en",
    "show_visualizations": True,
    "mini_player_on_close": False,
    "default_preset": "adaptive",
    "auto_enhance": False,
    "enhancement_intensity": 1.0,
    "cache_size": 1024,
    "max_concurrent_scans": 4,
    "enable_analytics": False,
    "debug_mode": False,
    "created_at": None,
    "updated_at": None,
}


class _FakeSettingsRow:
    """Mimics the real UserSettings ORM object closely enough for
    seed_enhancement_settings(), which reads plain attributes via getattr()."""

    def __init__(self, data: dict) -> None:
        self._data = data
        for key, value in data.items():
            setattr(self, key, value)
        folders = data.get('scan_folders')
        self.scan_folders = json.dumps(folders) if folders else None

    def to_dict(self) -> dict:
        return dict(self._data)


class _FakeSettingsRepo:
    def __init__(self, initial: dict | None = None) -> None:
        self._current = dict(initial or _DEFAULT_SETTINGS)
        self.updated_with: dict | None = None

    def get_settings(self) -> _FakeSettingsRow:
        return _FakeSettingsRow(dict(self._current))

    def update_settings(self, payload: dict) -> _FakeSettingsRow:
        settings, _previous = self.update_settings_with_previous_folders(payload)
        return settings

    def update_settings_with_previous_folders(
        self, payload: dict
    ) -> tuple[_FakeSettingsRow, list[str]]:
        # What PUT /api/settings calls since #5334: the write plus the scan
        # folders stored just before it.
        previous = list(self._current.get('scan_folders') or [])
        self.updated_with = payload
        self._current = {**self._current, **payload}
        return _FakeSettingsRow(dict(self._current)), previous

    def reset_to_defaults_with_previous_folders(self) -> tuple[_FakeSettingsRow, list[str]]:
        previous = list(self._current.get('scan_folders') or [])
        self._current = dict(_DEFAULT_SETTINGS)
        return _FakeSettingsRow(dict(self._current)), previous


@pytest.fixture()
def settings_sync_client():
    """A settings-router client wired with a live enhancement_settings dict
    and a mock connection manager, so the sync half can be asserted on.

    The runtime preset starts unseeded (None) so a synced 'adaptive' is
    distinguishable from the starting value."""
    repo = _FakeSettingsRepo()
    enhancement_settings = {"enabled": False, "preset": None, "intensity": 1.0}
    connection_manager = Mock()
    connection_manager.broadcast = AsyncMock()

    app = FastAPI()
    app.include_router(create_settings_router(
        get_settings_repo=lambda: repo,
        get_enhancement_settings=lambda: enhancement_settings,
        connection_manager=connection_manager,
    ))
    tc = TestClient(app)
    tc._repo = repo  # type: ignore[attr-defined]
    tc._enhancement_settings = enhancement_settings  # type: ignore[attr-defined]
    tc._connection_manager = connection_manager  # type: ignore[attr-defined]
    return tc


class TestSettingsPutSyncsRuntimeDict:
    def test_preset_change_reaches_the_live_session_without_restart(self, settings_sync_client):
        """The exact scenario in the issue: a Default Preset save must affect
        playback in THIS session, not just the next backend start."""
        resp = settings_sync_client.put("/api/settings", json={"default_preset": "adaptive"})

        assert resp.status_code == 200
        assert settings_sync_client._enhancement_settings["preset"] == "adaptive"

    def test_intensity_and_auto_enhance_also_sync(self, settings_sync_client):
        resp = settings_sync_client.put(
            "/api/settings",
            json={"enhancement_intensity": 0.5, "auto_enhance": True},
        )

        assert resp.status_code == 200
        assert settings_sync_client._enhancement_settings["intensity"] == 0.5
        assert settings_sync_client._enhancement_settings["enabled"] is True

    def test_enhancement_change_broadcasts_to_live_clients(self, settings_sync_client):
        settings_sync_client.put("/api/settings", json={"default_preset": "adaptive"})

        settings_sync_client._connection_manager.broadcast.assert_awaited_once()
        message = settings_sync_client._connection_manager.broadcast.await_args.args[0]
        assert message["type"] == "enhancement_settings_changed"
        assert message["data"]["preset"] == "adaptive"

    def test_retired_preset_is_rejected_without_resync_or_broadcast(self, settings_sync_client):
        """A retired preset 422s at the request model, so neither the runtime
        dict nor live clients may see it."""
        before = dict(settings_sync_client._enhancement_settings)

        resp = settings_sync_client.put("/api/settings", json={"default_preset": "warm"})

        assert resp.status_code == 422
        assert settings_sync_client._enhancement_settings == before
        settings_sync_client._connection_manager.broadcast.assert_not_awaited()

    def test_unrelated_field_does_not_touch_enhancement_settings_or_broadcast(
        self, settings_sync_client
    ):
        """A theme/volume-only save has no reason to re-seed or notify
        enhancement consumers — asserts the guard, not just the absence of
        a crash."""
        before = dict(settings_sync_client._enhancement_settings)

        resp = settings_sync_client.put("/api/settings", json={"theme": "light"})

        assert resp.status_code == 200
        assert settings_sync_client._enhancement_settings == before
        settings_sync_client._connection_manager.broadcast.assert_not_awaited()

    def test_reset_always_resyncs_even_though_it_takes_no_payload(self, settings_sync_client):
        """A reset has no `updates` dict to key a guard on — the
        re-seed must fire unconditionally, not only when some tracked field
        set happens to be present."""
        settings_sync_client._enhancement_settings["intensity"] = 0.2
        settings_sync_client._enhancement_settings["enabled"] = True

        resp = settings_sync_client.post("/api/settings/reset")

        assert resp.status_code == 200
        # a reset -> UserSettings() column defaults, per _FakeSettingsRow.
        assert settings_sync_client._enhancement_settings["preset"] == "adaptive"
        assert settings_sync_client._enhancement_settings["intensity"] == 1.0
        assert settings_sync_client._enhancement_settings["enabled"] is False
        settings_sync_client._connection_manager.broadcast.assert_awaited_once()

    def test_works_with_no_enhancement_wiring_given(self):
        """Backward compatibility: omitting get_enhancement_settings/
        connection_manager (the pre-#4587 call shape) must not raise."""
        repo = _FakeSettingsRepo()
        app = FastAPI()
        app.include_router(create_settings_router(get_settings_repo=lambda: repo))
        tc = TestClient(app)

        resp = tc.put("/api/settings", json={"default_preset": "adaptive"})

        assert resp.status_code == 200

    def test_broadcast_failure_does_not_fail_the_request(self, settings_sync_client):
        """Mirrors _notify_scanner()'s tolerance: a WS hiccup must not turn a
        successful DB write into a 500."""
        settings_sync_client._connection_manager.broadcast.side_effect = RuntimeError("boom")

        resp = settings_sync_client.put("/api/settings", json={"default_preset": "adaptive"})

        assert resp.status_code == 200
        assert settings_sync_client._enhancement_settings["preset"] == "adaptive"


# ============================================================================
# Direction 2: enhancement endpoints -> persisted UserSettings
# ============================================================================


class _FakeRepositoryFactory:
    """Records every write so tests can assert what (and how often) reached
    the DB — the same records-what-reached-it pattern as _FakeSettingsRepo."""

    def __init__(self) -> None:
        self.settings = Mock()
        self.settings.update_settings = Mock()


def _build_enhancement_client(enhancement_settings: dict, repos=None, manager=None) -> TestClient:
    connection_manager = manager or Mock()
    connection_manager.broadcast = AsyncMock()
    router = create_enhancement_router(
        get_enhancement_settings=lambda: enhancement_settings,
        connection_manager=connection_manager,
        get_repository_factory=(lambda: repos) if repos is not None else None,
    )
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


class TestEnhancementEndpointsPersist:
    def test_preset_change_persists_to_settings_repository(self):
        settings = {"enabled": True, "preset": None, "intensity": 1.0}
        repos = _FakeRepositoryFactory()
        client = _build_enhancement_client(settings, repos)

        resp = client.post("/api/player/enhancement/preset", json={"preset": "adaptive"})

        assert resp.status_code == 200
        repos.settings.update_settings.assert_called_once_with({"default_preset": "adaptive"})

    def test_intensity_change_persists_to_settings_repository(self):
        settings = {"enabled": True, "preset": "adaptive", "intensity": 1.0}
        repos = _FakeRepositoryFactory()
        client = _build_enhancement_client(settings, repos)

        resp = client.post("/api/player/enhancement/intensity", json={"intensity": 0.6})

        assert resp.status_code == 200
        repos.settings.update_settings.assert_called_once_with({"enhancement_intensity": 0.6})

    def test_toggle_persists_to_settings_repository(self):
        settings = {"enabled": False, "preset": "adaptive", "intensity": 1.0}
        repos = _FakeRepositoryFactory()
        client = _build_enhancement_client(settings, repos)

        resp = client.post("/api/player/enhancement/toggle", json={"enabled": True})

        assert resp.status_code == 200
        repos.settings.update_settings.assert_called_once_with({"auto_enhance": True})

    def test_unchanged_preset_does_not_trigger_a_redundant_write(self):
        """Matches the pre-warm guard's own "avoid redundant work when a
        client re-POSTs the same value" principle (#4425's fix note) —
        applied here to persistence instead of pre-warming."""
        settings = {"enabled": True, "preset": "adaptive", "intensity": 1.0}
        repos = _FakeRepositoryFactory()
        client = _build_enhancement_client(settings, repos)

        resp = client.post("/api/player/enhancement/preset", json={"preset": "adaptive"})

        assert resp.status_code == 200
        repos.settings.update_settings.assert_not_called()

    def test_retired_preset_is_rejected_without_touching_runtime_or_db(self):
        settings = {"enabled": True, "preset": "adaptive", "intensity": 1.0}
        repos = _FakeRepositoryFactory()
        client = _build_enhancement_client(settings, repos)

        resp = client.post("/api/player/enhancement/preset", json={"preset": "warm"})

        assert resp.status_code == 422
        assert settings["preset"] == "adaptive"
        repos.settings.update_settings.assert_not_called()

    def test_persist_failure_does_not_fail_the_request(self):
        """The runtime change (this endpoint's primary effect) must survive
        a DB hiccup — mirrors settings.py's own broadcast-failure tolerance."""
        settings = {"enabled": True, "preset": None, "intensity": 1.0}
        repos = _FakeRepositoryFactory()
        repos.settings.update_settings.side_effect = RuntimeError("db is down")
        client = _build_enhancement_client(settings, repos)

        resp = client.post("/api/player/enhancement/preset", json={"preset": "adaptive"})

        assert resp.status_code == 200
        assert settings["preset"] == "adaptive"
        repos.settings.update_settings.assert_called_once()

    def test_no_repository_factory_given_skips_persistence_without_error(self):
        """Backward compatibility: the pre-#4587 call shape (no
        get_repository_factory) must keep working exactly as before."""
        settings = {"enabled": True, "preset": None, "intensity": 1.0}
        client = _build_enhancement_client(settings, repos=None)

        resp = client.post("/api/player/enhancement/preset", json={"preset": "adaptive"})

        assert resp.status_code == 200
        assert settings["preset"] == "adaptive"


# ============================================================================
# End-to-end: a value written by direction 2 survives a fresh startup seed —
# proves the round trip, not just each direction in isolation.
# ============================================================================


class TestRoundTrip:
    def test_preset_set_via_enhancement_endpoint_survives_a_fresh_seed(self):
        """POST /api/player/enhancement/preset, then run
        seed_enhancement_settings() against the persisted row exactly as
        config/startup.py does on the next process start, and assert the
        value written by direction 2 is what direction-1's seed reads back —
        the acceptance criterion from the issue's Test Plan."""
        from helpers import seed_enhancement_settings

        # The row starts without a preset, so only direction 2's write can put
        # 'adaptive' there for the seed to read back.
        repo = _FakeSettingsRepo({**_DEFAULT_SETTINGS, "default_preset": None})

        class _FactoryOverDbRepo:
            def __init__(self, settings_repo):
                self.settings = settings_repo

        repos = _FactoryOverDbRepo(repo)
        settings = {"enabled": True, "preset": None, "intensity": 1.0}
        client = _build_enhancement_client(settings, repos)

        resp = client.post("/api/player/enhancement/preset", json={"preset": "adaptive"})
        assert resp.status_code == 200
        assert repo.updated_with == {"default_preset": "adaptive"}

        # Simulate the next backend startup's one-time seed.
        fresh_runtime_dict = {"enabled": True, "preset": None, "intensity": 1.0}
        seed_enhancement_settings(fresh_runtime_dict, repo.get_settings())

        assert fresh_runtime_dict["preset"] == "adaptive"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint,field,column,first,last", [
    ("intensity", "intensity", "enhancement_intensity", 0.2, 0.8),
    ("toggle", "enabled", "auto_enhance", False, True),
])
async def test_serialized_saves_and_versioned_publication(endpoint, field, column, first, last):
    from httpx import ASGITransport, AsyncClient

    started, release = threading.Event(), threading.Event()
    writes = []

    def persist(payload):
        if payload[column] == first:
            started.set()
            assert release.wait(5)
        writes.append(payload[column])

    settings = {"enabled": True, "intensity": 1.0, "preset": "adaptive"}
    manager, repos = Mock(), _FakeRepositoryFactory()
    repos.settings.update_settings.side_effect = persist
    app = _build_enhancement_client(settings, repos, manager).app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        url = f"/api/player/enhancement/{endpoint}"
        earlier = asyncio.create_task(client.post(url, json={field: first}))
        assert await asyncio.to_thread(started.wait, 3)
        later = asyncio.create_task(client.post(url, json={field: last}))
        try:
            await asyncio.sleep(0.05)
            assert not later.done()
        finally:
            release.set()
        responses = await asyncio.gather(earlier, later)
        status = (await client.get("/api/player/enhancement/status")).json()
    events = [call.args[0]["data"] for call in manager.broadcast.await_args_list]
    assert [response.json()["settings"] for response in responses] == events
    assert events[0]["revision"] < events[1]["revision"]
    assert [event[field] for event in events] == writes == [first, last]
    assert status == events[-1]
    assert settings[field] == last
