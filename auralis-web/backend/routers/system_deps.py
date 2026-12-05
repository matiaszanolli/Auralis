"""
System router dependency plumbing (split from system.py, #5832).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from collections.abc import Callable
from typing import Any

from services import PlaybackService

from .dependencies import RouterDeps, unavailable


class _SystemDeps:
    def __init__(
        self,
        manager: Any = None,
        get_processing_engine: Callable[..., Any] = unavailable,
        get_repository_factory: Callable[..., Any] | None = None,
        get_state_manager: Callable[..., Any] | None = None,
        get_enhancement_settings: Callable[[], dict[str, Any]] | None = None,
        get_audio_player: Callable[..., Any] | None = None,
    ) -> None:
        self.manager = manager
        self.get_processing_engine = get_processing_engine
        self.get_repository_factory = get_repository_factory
        self.get_state_manager = get_state_manager
        self.get_enhancement_settings = get_enhancement_settings
        self.get_audio_player = get_audio_player

    def playback_service(self) -> PlaybackService | None:
        """The REST transport service over this router's collaborators, for the WS pause/resume
        reports (#6725); None while the player or its state manager is not initialised."""
        player = self.get_audio_player() if self.get_audio_player else None
        state_manager = self.get_state_manager() if self.get_state_manager else None
        if player is None or state_manager is None:
            return None
        return PlaybackService(
            audio_player=player, player_state_manager=state_manager, connection_manager=self.manager
        )


_deps = RouterDeps("system", _SystemDeps())


def _get_deps() -> _SystemDeps:
    return _deps.current()
