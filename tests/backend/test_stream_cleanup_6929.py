"""Cancellation while close is queued must not leak a stream or erase its replacement."""

import asyncio
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "auralis-web" / "backend"))

from cache.manager import StreamlinedCacheManager
from core import stream_enhanced_lifecycle as lifecycle
from core import stream_normal
from core.processor_close import wait_for_pending_closes


@pytest.mark.asyncio
@pytest.mark.parametrize("replace", [False, True])
async def test_cancel_during_queued_close(monkeypatch, replace):
    manager = StreamlinedCacheManager()
    monkeypatch.setattr(lifecycle, "streamlined_cache_manager", manager)
    monkeypatch.setattr(lifecycle, "resolve_and_validate_track", AsyncMock(return_value=(Mock(), "track.wav")))
    monkeypatch.setattr(lifecycle, "acquire_stream_permit", AsyncMock(return_value=True))
    processor = Mock(total_chunks=1, sample_rate=44100, channels=2, duration=5.0)
    controller = Mock(_drain_cancelled_task=AsyncMock())
    controller.chunked_processor_class.return_value = processor
    ws = Mock()
    key = lifecycle._asc.ws_id(ws)
    replacement = threading.Event()
    submitted = asyncio.Event()
    release = threading.Event()
    loop = asyncio.get_running_loop()

    async def body(stream, path):
        if replace:
            lifecycle.stream_chunk_cancel_events[key] = replacement
            await manager.update_position(7, 3.0)

    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(release.wait, 10)
        original = asyncio.to_thread

        async def queue_close(fn, *args, **kwargs):
            if fn != processor.close:
                return await original(fn, *args, **kwargs)
            queued = loop.run_in_executor(pool, fn)
            submitted.set()
            return await queued

        monkeypatch.setattr(asyncio, "to_thread", queue_close)
        task = asyncio.create_task(lifecycle.run_enhanced_stream(
            controller, 7, "adaptive", 0.4, ws, body=body, validate_file_path=Mock(),
            flavour=lifecycle.StreamFlavour("stopped", "failed"),
        ))
        try:
            await asyncio.wait_for(submitted.wait(), 3)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            processor.close.assert_not_called()
        finally:
            release.set()
            await wait_for_pending_closes()
    processor.close.assert_called_once_with()
    controller._stream_semaphore.release.assert_called_once_with()
    controller._drain_cancelled_task.assert_awaited_once()
    assert lifecycle.stream_chunk_cancel_events.pop(key, None) is (replacement if replace else None)
    snapshot = await manager.get_playback_snapshot()
    assert (snapshot.position if snapshot else None) == (3.0 if replace else None)


@pytest.mark.asyncio
async def test_drain_error_still_closes_and_releases(monkeypatch):
    manager = StreamlinedCacheManager()
    monkeypatch.setattr(lifecycle, "streamlined_cache_manager", manager)
    processor = Mock()
    stream = lifecycle.EnhancedStream(processor=processor, cache_owner=await manager.update_position(7, 3.0))
    controller = Mock(_drain_cancelled_task=AsyncMock(side_effect=RuntimeError("drain")))
    with pytest.raises(RuntimeError, match="drain"):
        await lifecycle._cleanup(controller, stream)
    processor.close.assert_called_once_with()
    assert await manager.get_playback_snapshot() is None


@pytest.mark.asyncio
@pytest.mark.parametrize("normal", [True, False])
async def test_failed_lookup_never_releases_another_stream(monkeypatch, normal):
    module = stream_normal if normal else lifecycle
    manager = StreamlinedCacheManager()
    await manager.update_position(7, 3.0)
    monkeypatch.setattr(module, "streamlined_cache_manager", manager)
    monkeypatch.setattr(module, "resolve_and_validate_track", AsyncMock(return_value=None))
    monkeypatch.setattr(module, "acquire_stream_permit", AsyncMock(return_value=True))
    controller = Mock(_drain_cancelled_task=AsyncMock())
    if normal:
        await stream_normal.stream_normal_audio(controller, 7, Mock())
    else:
        await lifecycle.run_enhanced_stream(
            controller, 7, "adaptive", 0.4, Mock(), body=AsyncMock(), validate_file_path=Mock(),
            flavour=lifecycle.StreamFlavour("stopped", "failed"),
        )
    controller._stream_semaphore.release.assert_called_once_with()
    assert (await manager.get_playback_snapshot()).position == 3.0
