"""
Tests for StreamlinedCacheWorker processor reuse (issue #2737)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Verifies that the same ChunkedAudioProcessor instance is reused across
chunks for a given (track_id, preset, intensity), so DSP state (compressor
envelope, EQ history) is preserved at chunk boundaries.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pytest

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "auralis-web" / "backend"))

from core.processor_close import wait_for_pending_closes
from core.streamlined_worker import StreamlinedCacheWorker
from core.file_signature import FileSignatureService


@pytest.fixture
def mock_cache_manager():
    """Create a mock StreamlinedCacheManager"""
    cm = Mock()
    cm.current_track_id = 1
    cm.current_position = 0.0
    cm.current_preset = "balanced"
    cm.intensity = 0.5
    cm._get_current_chunk = Mock(return_value=0)
    cm.is_track_fully_cached = Mock(return_value=False)
    cm.add_chunk = AsyncMock(return_value=True)
    cm.warm_tier1_immediately = AsyncMock()
    cm.get_chunk = AsyncMock(return_value=(None, None))

    status = Mock()
    status.total_chunks = 3
    status.cached_chunks_original = set()
    status.cached_chunks_processed = set()
    cm.get_track_cache_status = Mock(return_value=status)
    return cm


@pytest.fixture
def mock_library_database():
    """Create a mock LibraryManager"""
    lm = Mock()
    track = Mock()
    track.filepath = "/tmp/test_track.wav"
    lm.tracks.get_by_id = Mock(return_value=track)
    return lm


@pytest.fixture
def worker(mock_cache_manager, mock_library_database):
    return StreamlinedCacheWorker(mock_cache_manager, mock_library_database)


class TestProcessorReuse:
    """Verify processor instances are reused across chunks (fixes #2737)"""

    @pytest.mark.asyncio
    async def test_same_processor_used_for_all_chunks(self, worker):
        """Building cache for 3 chunks should use the same processor instance"""
        created_processors = []

        with patch("core.streamlined_worker.Path") as mock_path, \
             patch("core.chunked_processor.ChunkedAudioProcessor") as MockProcessor:

            mock_path.return_value.exists.return_value = True

            mock_proc_instance = Mock()
            mock_proc_instance.process_chunk_safe = AsyncMock(
                return_value=("/tmp/chunk.wav", None)
            )
            MockProcessor.return_value = mock_proc_instance

            # Track every call to ChunkedAudioProcessor constructor
            def track_creation(*args, **kwargs):
                inst = Mock()
                inst.process_chunk_safe = AsyncMock(
                    return_value=("/tmp/chunk.wav", None)
                )
                created_processors.append(inst)
                return inst

            MockProcessor.side_effect = track_creation

            track = Mock()
            track.filepath = "/tmp/test.wav"

            # Process 3 chunks with the same (track_id, preset, intensity)
            for chunk_idx in range(3):
                await worker._process_chunk(
                    track, track_id=1, chunk_idx=chunk_idx,
                    preset="balanced", intensity=0.5, tier="tier2"
                )

            # Only one processor should have been created
            assert len(created_processors) == 1
            # And it should have been called 3 times
            assert created_processors[0].process_chunk_safe.await_count == 3

    @pytest.mark.asyncio
    async def test_different_preset_gets_different_processor(self, worker):
        """Different presets should use different processor instances"""
        created_processors = []

        with patch("core.streamlined_worker.Path") as mock_path, \
             patch("core.chunked_processor.ChunkedAudioProcessor") as MockProcessor:

            mock_path.return_value.exists.return_value = True

            def track_creation(*args, **kwargs):
                inst = Mock()
                inst.process_chunk_safe = AsyncMock(
                    return_value=("/tmp/chunk.wav", None)
                )
                created_processors.append(inst)
                return inst

            MockProcessor.side_effect = track_creation

            track = Mock()
            track.filepath = "/tmp/test.wav"

            # Process with preset "balanced"
            await worker._process_chunk(
                track, track_id=1, chunk_idx=0,
                preset="balanced", intensity=0.5, tier="tier2"
            )
            # Process with preset=None (original)
            await worker._process_chunk(
                track, track_id=1, chunk_idx=0,
                preset=None, intensity=0.5, tier="tier2"
            )

            # Two different presets → two processor instances
            assert len(created_processors) == 2

    @pytest.mark.asyncio
    async def test_track_change_evicts_old_processors(self, worker):
        """Changing tracks should evict processors for the old track"""
        with patch("core.streamlined_worker.Path") as mock_path, \
             patch("core.chunked_processor.ChunkedAudioProcessor") as MockProcessor:

            mock_path.return_value.exists.return_value = True

            created = []

            def track_creation(**kw):
                inst = Mock(process_chunk_safe=AsyncMock(return_value=("/tmp/chunk.wav", None)))
                created.append(inst)
                return inst

            MockProcessor.side_effect = track_creation

            track = Mock()
            track.filepath = "/tmp/test.wav"
            # Cache key includes file_signature (#5349).
            sig = FileSignatureService.generate(track.filepath)

            # Populate cache for track 1
            await worker._process_chunk(
                track, track_id=1, chunk_idx=0,
                preset="balanced", intensity=0.5, tier="tier2"
            )
            assert (1, "balanced", 0.5, sig) in worker._processor_cache
            old_processor = worker._processor_cache[(1, "balanced", 0.5, sig)]

            # Simulate track change via _build_tier2_cache state reset
            worker._building_track_id = 1  # was building track 1
            # Now building track 2 triggers eviction
            status = Mock()
            status.total_chunks = 0
            status.cached_chunks_original = set()
            status.cached_chunks_processed = set()
            worker.cache_manager.get_track_cache_status = Mock(return_value=status)
            worker.cache_manager.is_track_fully_cached = Mock(return_value=False)

            await worker._build_tier2_cache(track, track_id=2,
                                            preset="balanced", intensity=0.5)

            # Old track's processor should be evicted
            assert (1, "balanced", 0.5, sig) not in worker._processor_cache
            # #5062: dropping it must close it too — this is the second
            # removal path from _processor_cache (alongside LRU eviction in
            # _remember_processor, #4737), and it leaked a temp WAV per
            # M4A/AAC/WMA track change before the shared close-and-drop
            # helper covered it.
            await wait_for_pending_closes()  # closes run off the loop (#6550)
            old_processor.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_track_change_prune_tolerates_close_failure(self, worker):
        """A single bad close() must not stop the prune from completing
        (#5062) — matches the eviction path's existing tolerance (#4737)."""
        with patch("core.streamlined_worker.Path") as mock_path, \
             patch("core.chunked_processor.ChunkedAudioProcessor") as MockProcessor:

            mock_path.return_value.exists.return_value = True

            exploding = Mock(process_chunk_safe=AsyncMock(return_value=("/tmp/chunk.wav", None)))
            exploding.close.side_effect = OSError("temp dir vanished")
            MockProcessor.return_value = exploding

            track = Mock()
            track.filepath = "/tmp/test.wav"
            # Cache key includes file_signature (#5349).
            sig = FileSignatureService.generate(track.filepath)

            await worker._process_chunk(
                track, track_id=1, chunk_idx=0,
                preset="balanced", intensity=0.5, tier="tier2"
            )
            assert (1, "balanced", 0.5, sig) in worker._processor_cache

            worker._building_track_id = 1
            status = Mock()
            status.total_chunks = 0
            status.cached_chunks_original = set()
            status.cached_chunks_processed = set()
            worker.cache_manager.get_track_cache_status = Mock(return_value=status)
            worker.cache_manager.is_track_fully_cached = Mock(return_value=False)

            # Must not raise despite the failing close().
            await worker._build_tier2_cache(track, track_id=2,
                                            preset="balanced", intensity=0.5)

            assert (1, "balanced", 0.5, sig) not in worker._processor_cache
            await wait_for_pending_closes()  # closes run off the loop (#6550)
            exploding.close.assert_called_once()


class TestProcessorConstructionOffload:
    """Regression tests for #3817: ChunkedAudioProcessor's blocking
    constructor (sync SoundFile open, DB fingerprint lookup, HybridProcessor
    construction — 200-500ms) must run via asyncio.to_thread, not directly
    on the event loop. The worker loop ticks every 1s, so an inline
    construction on a cache miss stalls in-flight stream chunk sends for the
    whole duration."""

    @pytest.mark.asyncio
    async def test_processor_construction_does_not_block_event_loop(self, worker):
        import time

        def slow_constructor(**kwargs):
            time.sleep(0.3)  # simulates SoundFile open + DB lookup + HybridProcessor init
            inst = Mock()
            inst.process_chunk_safe = AsyncMock(return_value=("/tmp/chunk.wav", None))
            return inst

        with patch("core.streamlined_worker.Path") as mock_path, \
             patch("core.chunked_processor.ChunkedAudioProcessor") as MockProcessor:
            mock_path.return_value.exists.return_value = True
            MockProcessor.side_effect = slow_constructor

            track = Mock()
            track.filepath = "/tmp/test.wav"

            # A concurrent task that should tick every ~30ms if the event
            # loop stays responsive while the processor is "constructing".
            ticks: list[float] = []

            async def tick_counter() -> None:
                for _ in range(10):
                    ticks.append(time.monotonic())
                    await asyncio.sleep(0.03)

            counter_task = asyncio.create_task(tick_counter())

            await worker._process_chunk(
                track, track_id=1, chunk_idx=0,
                preset="balanced", intensity=0.5, tier="tier2"
            )
            await counter_task

            gaps = [b - a for a, b in zip(ticks, ticks[1:])]
            assert max(gaps) < 0.15, (
                f"largest gap between event-loop ticks was {max(gaps):.3f}s "
                "while ChunkedAudioProcessor was constructing — the event "
                "loop was blocked (construction must run via asyncio.to_thread)"
            )

    @pytest.mark.asyncio
    async def test_cached_processor_path_still_skips_construction(self, worker):
        """Sanity check: the offload change must not affect the reuse path
        (#2737) — a cached processor should never re-invoke the constructor."""
        with patch("core.streamlined_worker.Path") as mock_path, \
             patch("core.chunked_processor.ChunkedAudioProcessor") as MockProcessor:
            mock_path.return_value.exists.return_value = True

            mock_instance = Mock()
            mock_instance.process_chunk_safe = AsyncMock(return_value=("/tmp/chunk.wav", None))
            MockProcessor.return_value = mock_instance

            track = Mock()
            track.filepath = "/tmp/test.wav"

            await worker._process_chunk(
                track, track_id=1, chunk_idx=0,
                preset="balanced", intensity=0.5, tier="tier2"
            )
            await worker._process_chunk(
                track, track_id=1, chunk_idx=1,
                preset="balanced", intensity=0.5, tier="tier2"
            )

            assert MockProcessor.call_count == 1


class TestConcurrentBuildDedup:
    """#4369: concurrent _process_chunk calls for the same cache_key must build
    at most one ChunkedAudioProcessor. trigger_immediate_processing (router task)
    can race _worker_loop on a cold key; the await between the cache-miss .get()
    and the assignment previously let both build a redundant processor, one
    silently overwritten. A per-key build lock deduplicates the construction."""

    @pytest.mark.asyncio
    async def test_concurrent_same_key_builds_once(self, worker):
        import time

        construction_count = 0

        def slow_constructor(**kwargs):
            nonlocal construction_count
            construction_count += 1
            time.sleep(0.1)  # hold the build (in-thread) so the sibling races in
            inst = Mock()
            inst.process_chunk_safe = AsyncMock(return_value=("/tmp/chunk.wav", None))
            return inst

        with patch("core.streamlined_worker.Path") as mock_path, \
             patch("core.chunked_processor.ChunkedAudioProcessor") as MockProcessor:
            mock_path.return_value.exists.return_value = True
            MockProcessor.side_effect = slow_constructor

            track = Mock()
            track.filepath = "/tmp/test.wav"

            # Two concurrent calls for the SAME (track_id, preset, intensity).
            await asyncio.gather(
                worker._process_chunk(track, track_id=1, chunk_idx=0,
                                      preset="balanced", intensity=0.5, tier="tier2"),
                worker._process_chunk(track, track_id=1, chunk_idx=1,
                                      preset="balanced", intensity=0.5, tier="tier2"),
            )

            assert construction_count == 1, (
                f"expected exactly one ChunkedAudioProcessor build for a shared "
                f"cache_key, got {construction_count} (per-key build lock #4369)"
            )

    @pytest.mark.asyncio
    async def test_concurrent_different_keys_build_in_parallel(self, worker):
        """Different cache_keys must NOT serialize on each other — the per-key
        lock only guards its own key."""
        with patch("core.streamlined_worker.Path") as mock_path, \
             patch("core.chunked_processor.ChunkedAudioProcessor") as MockProcessor:
            mock_path.return_value.exists.return_value = True
            MockProcessor.side_effect = lambda **kw: Mock(
                process_chunk_safe=AsyncMock(return_value=("/tmp/chunk.wav", None))
            )

            track = Mock()
            track.filepath = "/tmp/test.wav"

            await asyncio.gather(
                worker._process_chunk(track, track_id=1, chunk_idx=0,
                                      preset="balanced", intensity=0.5, tier="tier2"),
                worker._process_chunk(track, track_id=1, chunk_idx=0,
                                      preset="warm", intensity=0.5, tier="tier2"),
            )

            # Two distinct keys → two processors built.
            assert MockProcessor.call_count == 2


class TestFileSignatureInvalidation:
    """The processor cache key includes file_signature (#5349).

    Every lookup path outside this cache (streamlined_tiers.py, cache.manager)
    recomputes a fresh signature on every check. Without file_signature in
    THIS key, a warm processor built before an in-place file edit (e.g. a tag
    rewrite) kept being reused after the edit, and the chunks it rebuilt kept
    being recorded under its frozen, now-stale signature — so no lookup with
    the correct (post-edit) signature could ever hit them.
    """

    @pytest.mark.asyncio
    async def test_file_edit_between_chunks_builds_a_fresh_processor(self, worker):
        """Same (track_id, preset, intensity); the file changes in between."""
        created = []

        def track_creation(**kwargs):
            inst = Mock(process_chunk_safe=AsyncMock(return_value=("/tmp/chunk.wav", None)))
            created.append(inst)
            return inst

        with patch("core.streamlined_worker.Path") as mock_path, \
             patch("core.chunked_processor.ChunkedAudioProcessor", side_effect=track_creation), \
             patch.object(FileSignatureService, "generate", side_effect=["sig-before", "sig-after"]):
            mock_path.return_value.exists.return_value = True
            track = Mock()
            track.filepath = "/tmp/test.wav"

            await worker._process_chunk(
                track, track_id=1, chunk_idx=0,
                preset="balanced", intensity=0.5, tier="tier2"
            )
            # Simulate an in-place edit (e.g. a tag rewrite via
            # routers/metadata.py) landing between the two chunk builds: the
            # next signature computed for the same path differs.
            await worker._process_chunk(
                track, track_id=1, chunk_idx=1,
                preset="balanced", intensity=0.5, tier="tier2"
            )

        assert len(created) == 2, (
            "the second call reused the pre-edit processor instead of "
            "building a fresh one for the new signature (#5349)"
        )
        assert (1, "balanced", 0.5, "sig-before") in worker._processor_cache
        assert (1, "balanced", 0.5, "sig-after") in worker._processor_cache

        # The rebuilt chunk must be recorded under the CURRENT signature, not
        # carried over from the stale processor that built it before #5349.
        recorded_signatures = [
            call.kwargs["file_signature"]
            for call in worker.cache_manager.add_chunk.call_args_list
        ]
        assert recorded_signatures == ["sig-before", "sig-after"]


async def test_empty_wav_path_is_a_worker_failure(worker, tmp_path):
    path = tmp_path / "audio.wav"
    path.touch()
    processor = Mock()
    processor.process_chunk_safe = AsyncMock(return_value=("", None))
    with patch("core.streamlined_worker.get_or_build_processor", AsyncMock(return_value=processor)):
        result = await worker._process_chunk(Mock(filepath=str(path)), 1, 0, "adaptive", 1.0, "tier2")
    processor.process_chunk_safe.assert_awaited_once_with(0)
    assert result is None
    worker.cache_manager.add_chunk.assert_not_awaited()
