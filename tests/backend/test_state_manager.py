"""
Tests for Player State Manager
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Tests for the centralized player state manager.
"""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from player_state import PlaybackState, PlayerState, TrackInfo
from core.state_manager import PlayerStateManager


@pytest.fixture
def mock_ws_manager():
    """Create mock WebSocket manager"""
    manager = Mock()
    manager.broadcast = AsyncMock()
    return manager


@pytest.fixture
def state_manager(mock_ws_manager):
    """Create PlayerStateManager instance"""
    return PlayerStateManager(mock_ws_manager)


class TestStateManagerInitialization:
    """Test state manager initialization"""

    def test_init(self, mock_ws_manager):
        """Test manager initializes with default state"""
        manager = PlayerStateManager(mock_ws_manager)

        assert manager.state is not None
        assert manager.ws_manager == mock_ws_manager
        assert manager._lock is not None
        assert manager._position_update_task is None

    def test_get_state(self, state_manager):
        """Test getting current state"""
        state = state_manager.get_state()

        assert isinstance(state, PlayerState)
        assert state.state == PlaybackState.STOPPED
        assert state.volume == 80  # Default volume is 80
        assert state.current_track is None


class TestStateUpdates:
    """Test state update functionality"""

    @pytest.mark.asyncio
    async def test_update_state(self, state_manager, mock_ws_manager):
        """Test updating state fields"""
        await state_manager.update_state(volume=50, state=PlaybackState.PLAYING)

        state = state_manager.get_state()
        assert state.volume == 50
        assert state.state == PlaybackState.PLAYING
        assert state.is_playing is True

        # Verify broadcast was called
        mock_ws_manager.broadcast.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_state_syncs_dependent_fields(self, state_manager):
        """Test that dependent fields are synced"""
        await state_manager.update_state(state=PlaybackState.PLAYING)

        state = state_manager.get_state()
        assert state.is_playing is True
        assert state.is_paused is False

    @pytest.mark.asyncio
    async def test_set_playing_true(self, state_manager, mock_ws_manager):
        """Test setting playing to true"""
        with patch.object(state_manager, '_start_position_updates') as mock_start:
            await state_manager.set_playing(True)

            state = state_manager.get_state()
            assert state.state == PlaybackState.PLAYING
            mock_start.assert_called_once()

    @pytest.mark.asyncio
    async def test_set_playing_false(self, state_manager, mock_ws_manager):
        """Test setting playing to false"""
        # #4543: _stop_position_updates is now async (it awaits the cancelled
        # task), so the patch must be an AsyncMock or set_playing would await
        # a plain Mock's return value.
        with patch.object(state_manager, '_stop_position_updates', new_callable=AsyncMock) as mock_stop:
            await state_manager.set_playing(False)

            state = state_manager.get_state()
            assert state.state == PlaybackState.PAUSED
            mock_stop.assert_called_once()

    @pytest.mark.asyncio
    async def test_set_volume(self, state_manager, mock_ws_manager):
        """Test setting volume"""
        await state_manager.set_volume(75)

        state = state_manager.get_state()
        assert state.volume == 75
        assert state.is_muted is False

    @pytest.mark.asyncio
    async def test_set_volume_clamps_to_range(self, state_manager):
        """Test volume is clamped to 0-100"""
        await state_manager.set_volume(150)
        state = state_manager.get_state()
        assert state.volume == 100

        await state_manager.set_volume(-10)
        state = state_manager.get_state()
        assert state.volume == 0

    @pytest.mark.asyncio
    async def test_set_volume_zero_mutes(self, state_manager):
        """Test volume 0 sets muted flag"""
        await state_manager.set_volume(0)

        state = state_manager.get_state()
        assert state.volume == 0
        assert state.is_muted is True


class TestTrackManagement:
    """Test track loading and management"""

    @pytest.mark.asyncio
    async def test_set_track_with_none(self, state_manager, mock_ws_manager):
        """Test setting track to None"""
        await state_manager.set_track(None)

        state = state_manager.get_state()
        assert state.current_track is None
        assert state.current_time == 0.0
        assert state.duration == 0.0
        assert state.state == PlaybackState.STOPPED

    @pytest.mark.asyncio
    async def test_set_track_with_valid_track(self, state_manager, mock_ws_manager):
        """Test setting a valid track"""
        mock_track = Mock()
        mock_track.id = 1
        mock_track.title = "Test Track"
        mock_track.artist = "Test Artist"
        mock_track.duration = 180.0
        mock_track.filepath = "/path/to/track.mp3"
        # Mock the artists relationship (create_track_info tries to subscript it)
        mock_artist = Mock()
        mock_artist.name = "Test Artist"
        mock_track.artists = [mock_artist]
        # Mock the album relationship (create_track_info tries to access album.title)
        mock_album = Mock()
        mock_album.title = "Test Album"
        mock_track.album = mock_album

        await state_manager.set_track(mock_track)

        state = state_manager.get_state()
        assert state.current_track is not None
        assert state.current_track.title == "Test Track"
        assert state.current_time == 0.0
        assert state.state == PlaybackState.LOADING


class TestQueueManagement:
    """Test queue management functionality"""

    @pytest.mark.asyncio
    async def test_set_queue(self, state_manager, mock_ws_manager):
        """Test setting playback queue"""
        tracks = [
            TrackInfo(id=1, title="Track 1", artist="Artist 1", album="Album 1", duration=180.0, filepath="/path/1.mp3"),
            TrackInfo(id=2, title="Track 2", artist="Artist 2", album="Album 2", duration=200.0, filepath="/path/2.mp3"),
        ]

        await state_manager.set_queue(tracks, start_index=0)

        state = state_manager.get_state()
        assert state.queue_size == 2
        assert state.queue_index == 0
        assert len(state.queue) == 2

    # next_track()/previous_track() were removed (#5456): this manager no
    # longer decides "what plays next" — it follows the engine's navigation.

    @pytest.mark.asyncio
    async def test_follow_navigation_sets_now_playing(self, state_manager):
        tracks = [
            TrackInfo(id=1, title="Track 1", artist="Artist 1", album="Album 1", duration=180.0, filepath="/path/1.mp3"),
            TrackInfo(id=2, title="Track 2", artist="Artist 2", album="Album 2", duration=200.0, filepath="/path/2.mp3"),
        ]
        await state_manager.set_queue(tracks, start_index=0)
        await state_manager.update_state(current_time=42.0)

        snapshot = await state_manager.follow_navigation(1, "/path/2.mp3")

        assert snapshot is not None
        state = state_manager.get_state()
        assert state.queue_index == 1
        assert state.current_track.id == 2
        assert state.current_time == 0.0
        assert state.duration == 200.0

    @pytest.mark.asyncio
    async def test_follow_navigation_trusts_filepath_over_a_stale_index(self, state_manager):
        """After a queue edit this manager's copy can be stale, so its index
        may name a different track than the engine's."""
        tracks = [
            TrackInfo(id=1, title="Track 1", artist="Artist 1", album="Album 1", duration=180.0, filepath="/path/1.mp3"),
            TrackInfo(id=2, title="Track 2", artist="Artist 2", album="Album 2", duration=200.0, filepath="/path/2.mp3"),
        ]
        await state_manager.set_queue(tracks, start_index=1)

        await state_manager.follow_navigation(0, "/path/2.mp3")

        state = state_manager.get_state()
        assert state.current_track.id == 2
        assert state.queue_index == 0

    @pytest.mark.asyncio
    async def test_follow_navigation_without_a_filepath_uses_the_index(self, state_manager):
        tracks = [
            TrackInfo(id=1, title="Track 1", artist="Artist 1", album="Album 1", duration=180.0, filepath="/path/1.mp3"),
            TrackInfo(id=2, title="Track 2", artist="Artist 2", album="Album 2", duration=200.0, filepath="/path/2.mp3"),
        ]
        await state_manager.set_queue(tracks, start_index=0)

        await state_manager.follow_navigation(1, None)

        assert state_manager.get_state().current_track.id == 2

    @pytest.mark.asyncio
    async def test_follow_navigation_ignores_a_track_it_does_not_know(self, state_manager):
        tracks = [
            TrackInfo(id=1, title="Track 1", artist="Artist 1", album="Album 1", duration=180.0, filepath="/path/1.mp3"),
        ]
        await state_manager.set_queue(tracks, start_index=0)

        assert await state_manager.follow_navigation(0, "/elsewhere.mp3") is None

        state = state_manager.get_state()
        assert state.current_track.id == 1
        assert state.queue_index == 0

    @pytest.mark.asyncio
    async def test_follow_navigation_can_defer_its_broadcast(self, state_manager, mock_ws_manager):
        tracks = [
            TrackInfo(id=1, title="Track 1", artist="Artist 1", album="Album 1", duration=180.0, filepath="/path/1.mp3"),
            TrackInfo(id=2, title="Track 2", artist="Artist 2", album="Album 2", duration=200.0, filepath="/path/2.mp3"),
        ]
        await state_manager.set_queue(tracks, start_index=0)
        mock_ws_manager.broadcast.reset_mock()

        snapshot = await state_manager.follow_navigation(1, "/path/2.mp3", broadcast=False)

        mock_ws_manager.broadcast.assert_not_called()
        assert snapshot.current_track.id == 2


class TestBroadcasting:
    """Test WebSocket broadcasting"""

    @pytest.mark.asyncio
    async def test_broadcast_called_on_state_update(self, state_manager, mock_ws_manager):
        """Test broadcast is called when state updates"""
        await state_manager.update_state(volume=80)

        mock_ws_manager.broadcast.assert_called_once()
        call_args = mock_ws_manager.broadcast.call_args[0][0]
        assert call_args["type"] == "player_state"
        assert "data" in call_args

    @pytest.mark.asyncio
    async def test_broadcast_state_format(self, state_manager, mock_ws_manager):
        """Test broadcast message format"""
        await state_manager.set_volume(50)

        call_args = mock_ws_manager.broadcast.call_args[0][0]
        assert call_args["type"] == "player_state"
        assert "data" in call_args
        assert "volume" in call_args["data"]
        assert call_args["data"]["volume"] == 50


class TestAsyncLockFix:
    """
    Verify that PlayerStateManager uses asyncio.Lock (fixes #2220).

    threading.Lock blocks the entire event loop when acquired inside an async
    coroutine. asyncio.Lock cooperatively yields during contention so other
    coroutines can run.
    """

    def test_lock_is_asyncio_lock(self, state_manager):
        """_lock must be asyncio.Lock, not threading.Lock (fixes #2220)."""
        import threading

        assert isinstance(state_manager._lock, asyncio.Lock), (
            f"_lock should be asyncio.Lock, got {type(state_manager._lock)}"
        )
        assert not isinstance(state_manager._lock, threading.Lock), (
            "_lock must not be threading.Lock — it would block the event loop "
            "when acquired inside an async coroutine"
        )

    @pytest.mark.asyncio
    async def test_concurrent_coroutine_runs_during_update_state(self, state_manager):
        """
        A second coroutine must be schedulable while update_state holds the lock.

        With threading.Lock this test would deadlock (lock blocks event loop,
        other coroutines never get to run). With asyncio.Lock the lock yields
        during contention, so the concurrent task can proceed.
        """
        concurrent_ran = asyncio.Event()

        async def concurrent():
            concurrent_ran.set()

        # Interleave: hold the lock in update_state and ensure concurrent can run
        await asyncio.gather(
            state_manager.update_state(volume=42),
            concurrent(),
        )

        assert concurrent_ran.is_set(), (
            "Concurrent coroutine never ran — asyncio.Lock may not be releasing "
            "the event loop (regression of #2220)"
        )

    @pytest.mark.asyncio
    async def test_position_update_loop_does_not_block_event_loop(self, state_manager):
        """
        _position_update_loop must not block the event loop while holding the lock.

        We run a concurrent coroutine alongside the loop; if the loop used
        threading.Lock the concurrent task would be starved and the wait_for
        would time out.
        """
        from player_state import TrackInfo

        track = TrackInfo(
            id=1, title="T", artist="A", album="B",
            duration=300.0, filepath="/tmp/t.mp3"
        )
        state_manager.state.state = PlaybackState.PLAYING
        state_manager.state.is_playing = True
        state_manager.state.current_time = 0.0
        state_manager.state.duration = 300.0
        state_manager.state.current_track = track

        concurrent_ran = asyncio.Event()

        async def concurrent():
            concurrent_ran.set()

        loop_task = asyncio.create_task(state_manager._position_update_loop())
        # Yield so the loop task starts and enters asyncio.sleep(1.0)
        await asyncio.sleep(0)

        # The concurrent task must complete within a short window
        await asyncio.wait_for(concurrent(), timeout=1.0)

        loop_task.cancel()
        try:
            await loop_task
        except asyncio.CancelledError:
            pass

        assert concurrent_ran.is_set(), (
            "_position_update_loop blocked the event loop (regression of #2220)"
        )

    @pytest.mark.asyncio
    async def test_five_concurrent_update_state_no_deadlock(self, state_manager):
        """
        Multiple concurrent update_state calls complete without deadlock.

        asyncio.Lock is non-reentrant but serialises access correctly.
        """
        await asyncio.gather(*[
            state_manager.update_state(volume=i * 10)
            for i in range(5)
        ])
        # All five completed — state holds the last write (exact value depends
        # on scheduling order but must be one of 0/10/20/30/40)
        assert state_manager.state.volume in {0, 10, 20, 30, 40}


class TestSlowBroadcastDoesNotBlockConcurrentUpdates:
    """
    Fixes #3732: a single slow WS client must not stall other update_state()
    callers. #3723 moved the broadcast await inside `_lock` to fix a message
    reordering bug; that traded a rare reorder window for a chronic stall
    whenever one client's TCP receive buffer is backed up.

    The fix: mutation + snapshot happen under the lock, then the lock is
    released before broadcasting. Reordering is now tolerated via a
    monotonic `seq` field instead of relying on lock-order = broadcast-order.
    """

    @pytest.mark.asyncio
    async def test_slow_broadcast_does_not_stall_concurrent_update_state(self, mock_ws_manager):
        """A second update_state() call must complete quickly even while a
        prior call's broadcast is stuck on a slow client."""
        broadcast_started = asyncio.Event()
        release_slow_broadcast = asyncio.Event()
        call_count = 0

        async def slow_broadcast(message):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                broadcast_started.set()
                await release_slow_broadcast.wait()

        mock_ws_manager.broadcast = AsyncMock(side_effect=slow_broadcast)
        manager = PlayerStateManager(mock_ws_manager)

        slow_task = asyncio.create_task(manager.update_state(volume=1))
        await asyncio.wait_for(broadcast_started.wait(), timeout=1.0)

        # The first call's broadcast is now stuck. A second update_state()
        # must still complete promptly — proving the lock was released
        # before the broadcast, not held across it.
        await asyncio.wait_for(manager.update_state(volume=2), timeout=0.5)
        assert manager.state.volume == 2

        release_slow_broadcast.set()
        await slow_task

    @pytest.mark.asyncio
    async def test_seq_increments_monotonically(self, state_manager):
        """Each update_state() call must assign a strictly increasing seq."""
        await state_manager.update_state(volume=1)
        first_seq = state_manager.state.seq

        await state_manager.update_state(volume=2)
        second_seq = state_manager.state.seq

        assert first_seq > 0
        assert second_seq == first_seq + 1

    @pytest.mark.asyncio
    async def test_broadcast_payload_includes_seq(self, state_manager, mock_ws_manager):
        """The broadcast data must carry `seq` so the frontend can drop stale
        out-of-order snapshots."""
        await state_manager.update_state(volume=50)

        call_args = mock_ws_manager.broadcast.call_args[0][0]
        assert "seq" in call_args["data"]
        assert call_args["data"]["seq"] == state_manager.state.seq


def _track(idx: int, duration: float = 300.0) -> TrackInfo:
    return TrackInfo(
        id=idx, title=f"T{idx}", artist="A", album="B",
        duration=duration, filepath=f"/tmp/t{idx}.mp3"
    )


class _FastSleep:
    """Replacement for asyncio.sleep that yields without real delay.

    _position_update_loop sleeps 1.0s per tick; tests drive it by counting
    ticks and cancelling once enough have elapsed. The real sleep is kept for
    the zero-delay yield so the event loop still schedules other tasks.
    """

    def __init__(self, max_ticks: int):
        self._real_sleep = asyncio.sleep
        self.max_ticks = max_ticks
        self.ticks = 0

    async def __call__(self, delay: float) -> None:
        if delay == 0:
            await self._real_sleep(0)
            return
        self.ticks += 1
        if self.ticks > self.max_ticks:
            raise asyncio.CancelledError()
        await self._real_sleep(0)


class TestPositionTickSeq:
    """#4544 — position_changed must carry the current seq without bumping it."""

    @pytest.mark.asyncio
    async def test_tick_payload_includes_current_seq(self, state_manager, mock_ws_manager):
        state_manager.state.state = PlaybackState.PLAYING
        state_manager.state.is_playing = True
        state_manager.state.current_time = 0.0
        state_manager.state.duration = 300.0
        state_manager.state.current_track = _track(1)
        state_manager._update_seq = 7

        fake = _FastSleep(max_ticks=1)
        with patch("core.state_manager.asyncio.sleep", fake):
            await state_manager._position_update_loop()

        ticks = [
            c[0][0] for c in mock_ws_manager.broadcast.call_args_list
            if c[0][0].get("type") == "position_changed"
        ]
        assert ticks, "no position_changed broadcast emitted"
        assert ticks[0]["data"]["seq"] == 7, (
            "tick must carry the current generation so the frontend can drop "
            "stale ticks (#4544)"
        )

    @pytest.mark.asyncio
    async def test_tick_does_not_bump_seq(self, state_manager):
        """A tick refines the last generation; it must not start a new one."""
        state_manager.state.state = PlaybackState.PLAYING
        state_manager.state.is_playing = True
        state_manager.state.current_time = 0.0
        state_manager.state.duration = 300.0
        state_manager.state.current_track = _track(1)
        state_manager._update_seq = 7

        fake = _FastSleep(max_ticks=3)
        with patch("core.state_manager.asyncio.sleep", fake):
            await state_manager._position_update_loop()

        assert state_manager._update_seq == 7, (
            "position ticks must not advance _update_seq — only update_state does"
        )


def _playing_at_end_of_first_of(state_manager, tracks, *, current_time=300.0):
    state_manager.state.queue = tracks
    state_manager.state.queue_size = len(tracks)
    state_manager.state.queue_index = 0
    state_manager.state.state = PlaybackState.PLAYING
    state_manager.state.is_playing = True
    state_manager.state.current_track = tracks[0]
    state_manager.state.current_time = current_time
    state_manager.state.duration = 300.0


def _frames(mock_ws_manager, message_type):
    return [
        c[0][0] for c in mock_ws_manager.broadcast.call_args_list
        if c[0][0].get("type") == message_type
    ]


class TestPositionLoopIsAPureTicker:
    """#5456 — the loop only reports position; it never advances the queue.

    It used to re-index the queue when its wall-clock estimate reached the
    track's duration, a second owner of "what plays next" beside the engine
    and the frontend's completion-driven navigation. #4545 still holds: the
    loop stays alive at the track end, so the next track keeps ticking.
    """

    @pytest.mark.asyncio
    async def test_reaching_the_end_does_not_advance_the_queue(self, state_manager, mock_ws_manager):
        _playing_at_end_of_first_of(state_manager, [_track(1), _track(2)])

        fake = _FastSleep(max_ticks=4)
        with patch("core.state_manager.asyncio.sleep", fake):
            await state_manager._position_update_loop()

        assert state_manager.state.queue_index == 0
        assert state_manager.state.current_track.id == 1
        assert state_manager.state.current_time == 300.0
        assert fake.ticks > 1, "loop exited at the track end (#4545)"
        assert _frames(mock_ws_manager, "player_state") == [], (
            "the loop must not publish a track change of its own (#5456)"
        )

    @pytest.mark.asyncio
    async def test_held_at_the_end_it_stops_rebroadcasting_the_same_position(
        self, state_manager, mock_ws_manager
    ):
        _playing_at_end_of_first_of(state_manager, [_track(1)])

        fake = _FastSleep(max_ticks=4)
        with patch("core.state_manager.asyncio.sleep", fake):
            await state_manager._position_update_loop()

        assert _frames(mock_ws_manager, "position_changed") == []
        # Not STOPPED by the loop either: exhaustion is navigation's call.
        assert state_manager.state.state == PlaybackState.PLAYING

    @pytest.mark.asyncio
    async def test_the_track_navigation_moves_to_keeps_ticking(self, state_manager, mock_ws_manager):
        tracks = [_track(1), _track(2)]
        _playing_at_end_of_first_of(state_manager, tracks)

        fake = _FastSleep(max_ticks=8)
        with patch("core.state_manager.asyncio.sleep", fake):
            loop_task = asyncio.create_task(state_manager._position_update_loop())
            while fake.ticks < 2:
                await asyncio.sleep(0)
            await state_manager.follow_navigation(1, tracks[1].filepath)
            await loop_task

        assert state_manager.state.current_track.id == 2
        assert state_manager.state.queue_index == 1
        positions = [f["data"]["position"] for f in _frames(mock_ws_manager, "position_changed")]
        assert positions and all(p < 300.0 for p in positions), (
            "the new track's position must tick up from zero"
        )

    @pytest.mark.asyncio
    async def test_single_live_task_after_advance(self, state_manager):
        """No duplicate loop task is ever spawned by the restart path."""
        tracks = [_track(1), _track(2)]
        state_manager.state.queue = tracks
        state_manager.state.queue_size = 2
        state_manager.state.queue_index = 0
        state_manager.state.state = PlaybackState.PLAYING
        state_manager.state.is_playing = True
        state_manager.state.current_track = tracks[0]
        state_manager.state.current_time = 300.0
        state_manager.state.duration = 300.0

        state_manager._start_position_updates()
        first_task = state_manager._position_update_task

        # A second start while one is live must be a no-op.
        state_manager._start_position_updates()
        assert state_manager._position_update_task is first_task

        # #4543: awaits the cancelled task internally, so the loop is fully
        # unwound by the time this returns.
        await state_manager._stop_position_updates()
        assert first_task.done()
        assert state_manager._position_update_task is None


class TestQueueExcludedFromBroadcast:
    """#5960: queue contents must not be broadcast on every mutation.

    The full queue travels via queue_changed; player_state snapshots carry
    only queue_size/queue_index. With a 20 000-track queue, a volume change
    must complete in well under 5 ms and the broadcast frame must be under
    10 KB.
    """

    def _make_track(self, i: int) -> TrackInfo:
        return TrackInfo(
            id=i,
            title=f"Track {i}",
            artist=f"Artist {i}",
            album="Album",
            duration=180.0,
            filepath=f"/path/{i}.mp3",
        )

    @pytest.mark.asyncio
    async def test_broadcast_excludes_queue(self, state_manager, mock_ws_manager):
        """Broadcast payload never contains 'queue' — even when the state
        holds a large queue (it lives in the PlayerState object, just not
        on the wire)."""
        tracks = [self._make_track(i) for i in range(500)]
        await state_manager.set_queue(tracks, start_index=0)
        mock_ws_manager.broadcast.reset_mock()

        await state_manager.set_volume(50)

        call_args = mock_ws_manager.broadcast.call_args[0][0]
        assert call_args["type"] == "player_state"
        assert "queue" not in call_args["data"], (
            "queue must be excluded from player_state broadcast"
        )
        # Small scalars are still present.
        assert call_args["data"]["queue_size"] == 500
        assert call_args["data"]["queue_index"] == 0

    @pytest.mark.asyncio
    async def test_large_queue_update_state_is_fast(self, state_manager, mock_ws_manager):
        """With a 20 000-track queue, update_state(volume=...) completes
        in well under 5 ms (#5960 acceptance criterion)."""
        import time

        tracks = [self._make_track(i) for i in range(20_000)]
        await state_manager.set_queue(tracks, start_index=0)
        mock_ws_manager.broadcast.reset_mock()

        start = time.perf_counter()
        await state_manager.update_state(volume=50)
        elapsed_ms = (time.perf_counter() - start) * 1000

        assert elapsed_ms < 5.0, (
            f"update_state with 20k queue took {elapsed_ms:.1f} ms, must be < 5 ms"
        )

    @pytest.mark.asyncio
    async def test_broadcast_frame_under_10kb_with_large_queue(self, state_manager, mock_ws_manager):
        """Broadcast frame with a 20 000-track queue is under 10 KB
        (#5960 acceptance criterion)."""
        import json

        tracks = [self._make_track(i) for i in range(20_000)]
        await state_manager.set_queue(tracks, start_index=0)
        mock_ws_manager.broadcast.reset_mock()

        await state_manager.set_volume(50)

        call_args = mock_ws_manager.broadcast.call_args[0][0]
        frame_size = len(json.dumps(call_args["data"]))
        assert frame_size < 10_240, (
            f"broadcast frame is {frame_size} bytes, must be < 10 KB"
        )

    @pytest.mark.asyncio
    async def test_get_state_shallow_copy_unchanged_after_set_queue(
        self, state_manager
    ):
        """get_state() is a shallow copy (#5960): replacing the queue via
        set_queue() does not mutate an earlier snapshot. The queue list
        object is shared, but never mutated in place — it is always
        replaced wholesale — so a snapshot's queue reference stays valid."""
        tracks = [self._make_track(i) for i in range(100)]
        await state_manager.set_queue(tracks, start_index=0)

        snapshot = state_manager.get_state()

        # Replace the queue with a different list.
        new_tracks = [self._make_track(i) for i in range(200)]
        await state_manager.set_queue(new_tracks, start_index=0)

        # Earlier snapshot still references the old queue object.
        assert snapshot.queue is tracks
        assert len(snapshot.queue) == 100
        assert snapshot.queue_size == 100


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
