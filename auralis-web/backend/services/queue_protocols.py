"""
Queue Protocols

Structural types for the audio-player queue surface that QueueService drives.
Pure typing: no behaviour, no imports from the service layer, nothing to
execute. Extracted from queue_service.py in #4260 so the mutation logic is not
read past 60 lines of interface declarations, and so anything else needing to
describe a queue-capable player can depend on the shape without importing the
service.

The engine's real QueueManager (auralis/player/components/queue_manager.py) has
a wider surface than this; only the members QueueService actually calls are
declared, which keeps the Protocol honest about the coupling that exists.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

from typing import Any, Protocol


class QueueManager(Protocol):
    """Protocol for queue manager interface."""

    def get_queue(self) -> list[Any]:
        """Get current queue."""
        ...

    def get_queue_size(self) -> int:
        """Get queue size."""
        ...

    def set_queue(self, queue: list[Any], index: int) -> None:
        """Set queue with start index."""
        ...

    def add_track(self, item: dict[str, Any]) -> None:
        """Append an item to the queue."""
        ...

    def add_tracks(self, items: list[dict[str, Any]]) -> None:
        """Append several items in list order (#5651 batch add)."""
        ...

    def insert_track(self, index: int, item: dict[str, Any]) -> int:
        """Insert an item and return its normalized position."""
        ...

    def remove_track(self, index: int) -> bool:
        """Remove track at index."""
        ...

    def remove_if_index_matches_current(self, index: int, revision: str | None = None) -> tuple[bool, bool]:
        """Atomically remove a track and report whether it was current (#5360)."""
        ...

    def get_current_track(self) -> dict[str, Any] | None:
        """Get the currently selected queue item."""
        ...

    def reorder_tracks(self, new_order: list[int], revision: str | None = None) -> bool:
        """Reorder tracks."""
        ...

    def move_track(self, from_index: int, to_index: int, revision: str | None = None) -> bool:
        """Move one track within the queue."""
        ...

    def shuffle(self) -> None:
        """Shuffle queue."""
        ...

    def unshuffle(self) -> bool:
        """Restore the pre-shuffle queue order."""
        ...

    def clear_queue(self) -> None:
        """Clear queue."""
        ...

    @property
    def current_index(self) -> int:
        """Get current index."""
        ...


class AudioPlayerWithQueue(Protocol):
    """Protocol for audio player with queue support."""

    @property
    def queue(self) -> QueueManager:
        """Get queue manager."""
        ...

    def load_file(self, path: str) -> bool:
        """Load audio file; False when it could not be loaded (never raises)."""
        ...

    def play(self) -> bool:
        """Start playback; False when nothing changed."""
        ...

    def stop(self) -> None:
        """Stop playback."""
        ...
