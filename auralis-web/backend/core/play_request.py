"""A play attempt is distinct from the stream epoch assigned on successful start."""

from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from functools import wraps
from typing import Any, TypeVar, cast

_attempt: ContextVar[str | None] = ContextVar("play_request_id", default=None)
_Handler = TypeVar("_Handler", bound=Callable[..., Awaitable[None]])


def request_id(message: dict[str, Any]) -> str | None:
    """Older clients omit this optional, bounded correlation field."""
    if message.get("type") not in ("play_normal", "play_enhanced"):
        return None
    value = (message.get("data") or {}).get("request_id")
    return value if isinstance(value, str) and 0 < len(value) <= 128 and value.isprintable() else None


def request_fields() -> dict[str, str]:
    value = _attempt.get()
    return {"request_id": value} if value is not None else {}


def correlated_play(handler: _Handler) -> _Handler:
    """The stream task inherits this context. Reset it before handling any later command."""
    @wraps(handler)
    async def run(websocket: Any, message: dict[str, Any], *args: Any, **kwargs: Any) -> None:
        token = _attempt.set(request_id(message))
        try:
            await handler(websocket, message, *args, **kwargs)
        finally:
            _attempt.reset(token)

    return cast(_Handler, run)
