"""
Background Worker Lifecycle
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Single source of truth for the set of long-running background workers and
helpers to stop/start them. Both the lifespan shutdown (``config/startup/shutdown.py``) and the
destructive ``POST /api/library/reset`` handler (``routers/library.py``) operate
on this same set so they can never drift apart (#4111, #3812).

Each worker is resolved by its component-registry key via a ``resolve`` callable
(``resolve(key) -> worker | None``) and is expected to expose async
``start()`` / ``stop()`` methods.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

logger = logging.getLogger(__name__)

# Canonical set of background workers, in stop order (auto_scanner first since it
# may enqueue work into the fingerprint queues). Restart order is the reverse.
BACKGROUND_WORKER_KEYS: tuple[str, ...] = (
    "auto_scanner",
    "ondemand_fingerprint_queue",
    "fingerprint_queue",
    # #4682: the one-shot similarity auto-fit pass used to run on an
    # untracked daemon thread with no stop signal. Stopped last / restarted
    # first — it only reads fingerprints (never enqueues into the queues
    # above it) so its ordering relative to them doesn't matter for
    # correctness; it's appended here rather than reordering the existing
    # three.
    "similarity_autofit",
)

# Per-worker keyword arguments for ``stop()``. Lives here rather than at the
# call sites so the lifespan shutdown, the startup rollback, and the
# library-reset endpoint cannot disagree about how a worker is stopped (#4569).
# ``FingerprintExtractionQueue.stop(timeout=30.0)`` already defaults to 30s;
# passing it explicitly keeps the contract visible.
WORKER_STOP_KWARGS: dict[str, dict[str, Any]] = {
    "fingerprint_queue": {"timeout": 30.0},
}

Resolve = Callable[[str], Any]


async def stop_background_workers(
    resolve: Resolve, unstopped: list[str] | None = None, *, fingerprint_timeout: float | None = None
) -> list[str]:
    """Stop every registered background worker, best-effort.

    Each ``stop()`` is individually guarded: one worker failing must not
    prevent the rest of the fleet — or the caller's remaining shutdown steps —
    from running (#4569).

    A ``stop()`` that returns ``False`` (``FingerprintExtractionQueue.stop`` on
    its timeout) means the worker is still alive, possibly mid-write. It is not
    reported as stopped, and is not restarted by a caller that restarts the
    returned keys (#6095).

    Args:
        resolve: ``resolve(key)`` returns the worker instance or ``None``.
        unstopped: When given, receives the keys whose ``stop()`` returned
            ``False``, so a destructive caller can refuse to proceed.
        fingerprint_timeout: Override the queue join budget for lifespan shutdown only.

    Returns:
        The keys of the workers that stopped cleanly, so the caller can
        restart exactly that set.
    """
    stopped: list[str] = []
    for key in BACKGROUND_WORKER_KEYS:
        worker = resolve(key)
        if worker is None:
            continue
        try:
            kwargs = WORKER_STOP_KWARGS.get(key, {})
            if key == "fingerprint_queue":
                if fingerprint_timeout is not None:
                    kwargs = {**kwargs, "timeout": fingerprint_timeout}
                if unstopped is not None:
                    kwargs = {**kwargs, "resume_on_timeout": True}
            if await _maybe_await(worker.stop(**kwargs)) is False:
                logger.warning("Background worker %s did not stop within its timeout", key)
                if unstopped is not None:
                    unstopped.append(key)
                continue
            stopped.append(key)
            logger.debug("Background worker stopped: %s", key)
        except Exception as e:  # pragma: no cover - defensive
            logger.warning("Failed to stop background worker %s: %s", key, e)
    return stopped


def unstopped_workers_detail(keys: list[str]) -> str:
    """409 detail for a destructive operation refused because workers kept running (#6095)."""
    return f"Background worker(s) still busy: {', '.join(keys)}. Library not reset; retry in a moment."


async def start_background_workers(resolve: Resolve, keys: list[str]) -> None:
    """Restart the given background workers (reverse of stop order)."""
    for key in reversed(keys):
        worker = resolve(key)
        if worker is None:
            continue
        try:
            await _maybe_await(worker.start())
            logger.debug("Background worker started: %s", key)
        except Exception as e:  # pragma: no cover - defensive
            logger.warning("Failed to start background worker %s: %s", key, e)


async def _maybe_await(result: Awaitable[Any] | Any) -> Any:
    """Await ``result`` if it is awaitable (start/stop may be sync or async)."""
    if hasattr(result, "__await__"):
        return await result
    return result
