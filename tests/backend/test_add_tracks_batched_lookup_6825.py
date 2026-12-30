"""
Regression test for #6825: `add_tracks_to_queue` resolves tracks with a single
batched `get_by_ids` query instead of one `get_by_id` per requested ID.

The sibling set-queue path already uses `get_by_ids`; the bulk add path called
`get_by_id` once per ID — each opening its own session and eager-loading
relationships — so bulk adds were O(N) in DB round-trips (~28x slower than
batched at 2,000 tracks).

Acceptance:
- Adding K tracks issues one lookup query, not K
- Result order equals the request order including duplicates
- Missing IDs are skipped
"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "auralis-web" / "backend"))

from services.queue_service import QueueService  # noqa: E402


def _track(track_id: int) -> SimpleNamespace:
    return SimpleNamespace(id=track_id, filepath=f"/music/track_{track_id}.flac")


def _build_service(tracks_by_id: dict[int, SimpleNamespace]) -> QueueService:
    """Build a QueueService whose tracks repo answers via get_by_ids."""
    library_database = SimpleNamespace(
        tracks=SimpleNamespace(
            get_by_ids=lambda ids: {tid: tracks_by_id[tid] for tid in ids if tid in tracks_by_id}
        )
    )
    audio_player = SimpleNamespace(
        queue=SimpleNamespace(
            add_tracks=MagicMock(return_value=None),
            get_queue=MagicMock(return_value=[]),
        )
    )
    return QueueService(
        audio_player=audio_player,
        player_state_manager=SimpleNamespace(),
        library_database=library_database,
        connection_manager=MagicMock(),
        create_track_info_fn=lambda t: t,
    )


@pytest.mark.asyncio
async def test_add_tracks_uses_single_batched_lookup():
    """`add_tracks_to_queue` calls get_by_ids once, not once per track ID."""
    tracks_by_id = {i: _track(i) for i in range(1, 11)}
    service = _build_service(tracks_by_id)

    # Wrap get_by_ids to count invocations and assert batched call.
    real_get_by_ids = service.library_database.tracks.get_by_ids
    call_count = [0]

    def counting_get_by_ids(ids):
        call_count[0] += 1
        return real_get_by_ids(ids)

    service.library_database.tracks.get_by_ids = counting_get_by_ids

    service.audio_player.queue.add_tracks = MagicMock(return_value=None)
    service.audio_player.queue.get_queue = MagicMock(return_value=[])

    # Patch broadcast to a no-op coroutine.
    service._broadcast_queue_changed = AsyncMock()

    result = await service.add_tracks_to_queue([3, 1, 2, 4])

    # Single batched query, not 4 individual lookups.
    assert call_count[0] == 1, f"expected 1 get_by_ids call, got {call_count[0]}"

    # Resolved tracks appended in request order.
    added = service.audio_player.queue.add_tracks.call_args.args[0]
    assert [t["id"] for t in added] == [3, 1, 2, 4]


@pytest.mark.asyncio
async def test_add_tracks_preserves_order_including_duplicates():
    """Request order is preserved and duplicates are kept."""
    tracks_by_id = {i: _track(i) for i in range(1, 6)}
    service = _build_service(tracks_by_id)

    service.audio_player.queue.add_tracks = MagicMock(return_value=None)
    service.audio_player.queue.get_queue = MagicMock(return_value=[])
    service._broadcast_queue_changed = AsyncMock()

    # Duplicate id 2 appears twice; both should be kept in request order.
    result = await service.add_tracks_to_queue([4, 2, 1, 2, 5])

    added = service.audio_player.queue.add_tracks.call_args.args[0]
    assert [t["id"] for t in added] == [4, 2, 1, 2, 5]


@pytest.mark.asyncio
async def test_add_tracks_skips_missing_ids():
    """IDs absent from the library are skipped rather than failing the batch."""
    tracks_by_id = {1: _track(1), 3: _track(3), 5: _track(5)}
    service = _build_service(tracks_by_id)

    service.audio_player.queue.add_tracks = MagicMock(return_value=None)
    service.audio_player.queue.get_queue = MagicMock(return_value=[])
    service._broadcast_queue_changed = AsyncMock()

    result = await service.add_tracks_to_queue([1, 99, 3, 100, 5])

    # Missing 99 and 100 are skipped; existing tracks keep request order.
    added = service.audio_player.queue.add_tracks.call_args.args[0]
    assert [t["id"] for t in added] == [1, 3, 5]

    # all missing -> ResourceNotFound
    service.audio_player.queue.add_tracks.reset_mock()
    with pytest.raises(Exception):
        await service.add_tracks_to_queue([42, 43])


if __name__ == "__main__":
    asyncio.run(test_add_tracks_uses_single_batched_lookup())
    asyncio.run(test_add_tracks_preserves_order_including_duplicates())
    asyncio.run(test_add_tracks_skips_missing_ids())
    print("All tests passed")
