"""Sequence enhancement writes through persistence and publication on the server loop."""

import asyncio
import functools
from collections.abc import Awaitable, Callable
from typing import Any, ParamSpec, TypeVar

_P = ParamSpec("_P")
_T = TypeVar("_T")
_tails: dict[asyncio.AbstractEventLoop, asyncio.Task[Any]] = {}


def ordered_update(handler: Callable[_P, Awaitable[_T]]) -> Callable[_P, Awaitable[_T]]:
    """Queue accepted writes without holding a player or database lock across I/O.

    A cancelled HTTP waiter cannot abandon a running database thread and let
    a later writer overtake it. A failed save does not poison the next one.
    """
    @functools.wraps(handler)
    async def run(*args: _P.args, **kwargs: _P.kwargs) -> _T:
        loop = asyncio.get_running_loop()
        previous = _tails.get(loop)

        async def write() -> _T:
            if previous is not None:
                await asyncio.gather(previous, return_exceptions=True)
            return await handler(*args, **kwargs)

        def finished(task: asyncio.Task[_T]) -> None:
            if _tails.get(loop) is task:
                del _tails[loop]
            if not task.cancelled():
                task.exception()  # also observe a failed save after a client disconnect

        task = loop.create_task(write())
        _tails[loop] = task
        task.add_done_callback(finished)
        return await asyncio.shield(task)

    return run
