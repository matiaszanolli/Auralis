"""
The reference-cloud refresh hooks call the seeder correctly (#4715)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

`refresh_cloud()` is reached from the scanner end-of-run hook and the
fingerprint-queue drain hook, which share one startup closure and swallow
exceptions with a `logger.warning`. A signature or semantics change would break
both silently. The seeder itself is covered by
tests/auralis/learning/test_reference_seeder.py.
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT / "auralis-web" / "backend"))


class TestBothHooksShareTheSeeder:
    """CONSISTENCY: the hooks swallow exceptions, so a signature change to
    `refresh_cloud()` would degrade to a logged warning in both of them."""

    def _globals_with_factory(self, fingerprints):
        factory = MagicMock()
        factory.fingerprints = fingerprints
        return {'repository_factory': factory}

    def test_startup_registers_the_closure_and_returns_it(self):
        from config.startup import _init_reference_cloud_refresh

        globals_dict = self._globals_with_factory(MagicMock())
        closure = _init_reference_cloud_refresh(globals_dict)

        assert callable(closure)
        assert globals_dict['refresh_reference_cloud'] is closure

    def test_startup_wires_the_closure_as_the_queue_drain_hook(self):
        from config.startup import _init_reference_cloud_refresh

        queue = MagicMock()
        globals_dict = self._globals_with_factory(MagicMock())
        globals_dict['fingerprint_queue'] = queue

        closure = _init_reference_cloud_refresh(globals_dict)

        queue.set_drained_callback.assert_called_once_with(closure)

    @pytest.mark.asyncio
    async def test_startup_hands_the_closure_to_the_scanner(self, monkeypatch):
        """The scanner end-of-run hook must receive the same object."""
        from config import startup as startup_mod

        captured = {}

        class _Scanner:
            def __init__(self, **kwargs):
                captured.update(kwargs)

            async def start(self):
                return None

        monkeypatch.setitem(
            sys.modules,
            "services.library_auto_scanner",
            type(sys)("services.library_auto_scanner"),
        )
        sys.modules["services.library_auto_scanner"].LibraryAutoScanner = _Scanner

        globals_dict = self._globals_with_factory(MagicMock())
        globals_dict.update({'settings_repository': None, 'library_database': None})
        closure = startup_mod._init_reference_cloud_refresh(globals_dict)

        await startup_mod._start_auto_scanner(MagicMock(), globals_dict, closure)

        assert captured["on_scan_complete"] is closure

    def test_the_closure_hands_the_seeder_the_fingerprint_repository(self, monkeypatch):
        """RETURN VALUE: the hook must unpack `(cleared, selected)`, or a
        tuple-shape change breaks it silently."""
        from config.startup import _init_reference_cloud_refresh

        fingerprints = MagicMock()
        calls = []

        def _fake_refresh(repository, *_args, **_kwargs):
            calls.append(repository)
            return (3, 7)

        monkeypatch.setattr(
            "auralis.learning.reference_seeder.refresh_cloud", _fake_refresh
        )

        closure = _init_reference_cloud_refresh(self._globals_with_factory(fingerprints))
        closure()

        assert calls == [fingerprints], "the hook must pass factory.fingerprints"

    def test_the_closure_still_swallows_so_a_scan_is_not_aborted(self, monkeypatch, caplog):
        """Pinned as intended behaviour, not an oversight: the hooks are
        best-effort producers."""
        from config.startup import _init_reference_cloud_refresh

        def _boom(*_args, **_kwargs):
            raise RuntimeError("seeder exploded")

        monkeypatch.setattr(
            "auralis.learning.reference_seeder.refresh_cloud", _boom
        )

        closure = _init_reference_cloud_refresh(self._globals_with_factory(MagicMock()))
        closure()  # must not raise

        assert "Reference cloud refresh failed: seeder exploded" in caplog.text

    def test_the_closure_is_a_no_op_before_startup_populates_the_factory(self, monkeypatch):
        from config.startup import _init_reference_cloud_refresh

        seeder = MagicMock()
        monkeypatch.setattr("auralis.learning.reference_seeder.refresh_cloud", seeder)

        closure = _init_reference_cloud_refresh({'repository_factory': None})
        closure()  # must not raise

        seeder.assert_not_called()
