#!/usr/bin/env python3

"""
Chunk Streaming Entry Points
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The per-chunk retrieval entry points extracted from ``ChunkedAudioProcessor``
(#4245): ``process_chunk`` (sync, cache-aware, single-flight on a miss) and
``process_chunk_safe`` (async, thread-pool-offloaded). They are the only render path.

Each function takes the owning ``ChunkedAudioProcessor`` as its first
argument and reads/updates its state directly (see ``chunk_render.py`` for
the shared rationale on why sibling-method calls go through
``processor.<method>`` rather than a direct module-to-module call).

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import logging
from typing import TYPE_CHECKING

import numpy as np

from core.encoding import read_chunk_wav

from .chunk_render_miss import render_chunk
from .chunk_single_flight import chunk_flights
from .chunk_stream_state import _raise_if_cancelled

if TYPE_CHECKING:
    from core.chunked_processor import ChunkedAudioProcessor

logger = logging.getLogger("core.chunked_processor")


def _serve_cached(
    processor: "ChunkedAudioProcessor", chunk_index: int
) -> tuple[str, np.ndarray] | None:
    """The chunk from the in-memory tier, then the on-disk WAV (#4792), or None on a miss.

    The cache holds the raw emitted segment, same shape as a fresh render (native
    channels, always 2-D; not load_audio's whole-file downmix contract, #5947).
    Smoothing it is this stream's step, exactly as for a miss: smooth_transition
    compares it to the chunk this processor served before it, in stream order (#5948).
    """
    cached_path = processor._lookup_cached_chunk(chunk_index)
    if cached_path is None:
        return None
    assert processor.total_chunks is not None
    logger.info(f"Serving cached chunk {chunk_index}/{processor.total_chunks}")
    try:
        audio = read_chunk_wav(cached_path)
    except (OSError, RuntimeError) as exc:  # RuntimeError: libsndfile
        # The file went away (or was cut) between lookup and read, e.g. to the
        # disk reaper: fall through to a re-render (#5967).
        logger.warning(f"Cached chunk {chunk_index} unreadable ({exc}); re-rendering")
        return None
    return (str(cached_path), processor._smooth_level_transition(audio, chunk_index))


def process_chunk(
    processor: "ChunkedAudioProcessor",
    chunk_index: int,
    locked: bool = False,
) -> tuple[str, np.ndarray]:
    """
    Process a single chunk with Auralis HybridProcessor and save to WAV.

    Returns both the path (for caching) and the numpy array (for streaming).
    This avoids the disk round-trip of saving then immediately reading back.

    Args:
        locked: If True, hold _processor_lock (threading.Lock) for the whole
            chunk so concurrent calls serialise. Used by process_chunk_safe,
            which runs this in a thread pool (#2388). Default False keeps the
            direct sync call lock-free; that is for tests (#4245), not for a
            caller sharing the processor with a stream (#6086).

    Returns:
        Tuple of (path_to_chunk_file, processed_audio_array)
    """
    if locked:
        with processor._processor_lock:
            return processor.process_chunk(chunk_index, locked=False)

    # Keep the range check below every public processing entry point. This
    # must happen before cache lookup so a stale out-of-range cache file can
    # never bypass the authoritative processor bound (#4733).
    processor._validate_chunk_index(chunk_index)

    cached = _serve_cached(processor, chunk_index)
    if cached is not None:
        return cached

    # One render per cache key across every processor (#5258): a follower waits for
    # the leader, then serves the WAV it wrote; if the leader was cancelled or failed
    # there is no file, and the follower claims the key itself.
    while True:
        flight = chunk_flights.claim(processor._path_cache.cache_key(chunk_index))
        if flight.leader:
            break
        flight.wait_for_leader(lambda: _raise_if_cancelled(processor, chunk_index))
        cached = _serve_cached(processor, chunk_index)
        if cached is not None:
            return cached
    try:
        return render_chunk(processor, chunk_index)
    finally:
        chunk_flights.release(flight)


async def process_chunk_safe(
    processor: "ChunkedAudioProcessor", chunk_index: int
) -> tuple[str, np.ndarray]:
    """
    Process a single chunk with thread-safe locking (async version).

    Offloads the CPU-intensive DSP work (HPSS, EQ, loudness normalization) to a
    thread-pool worker via asyncio.to_thread(), keeping the event loop free to handle
    WebSocket heartbeats, pause/seek commands, and other coroutines during the
    5-30 second processing window (issue #2388).

    Serialisation is provided by _processor_lock (threading.Lock): concurrent
    calls block in the thread pool rather than on the event loop.

    Returns:
        Tuple of (path_to_chunk_file, processed_audio_array)
        - path: for caching/durability
        - audio: numpy array for immediate streaming (avoids disk round-trip)
    """
    # Dedicated streaming pool, not the shared default executor (#5086):
    # this is the per-chunk hot path, and queueing behind an unrelated
    # repository call or the library scan makes CHUNK_PROCESS_TIMEOUT
    # (#3852) fire on queueing delay rather than a genuine DSP hang.
    from .executors import run_in_stream_executor

    return await run_in_stream_executor(processor.process_chunk, chunk_index, True)
