"""Keep uvicorn's per-WebSocket INFO lines out of the persisted log (#6487).

``uvicorn.run(access_log=False)`` silences the per-request ``uvicorn.access`` line, but the
per-socket lines are logged on ``uvicorn.error`` (and, through the logger uvicorn hands it, by
the websockets library): ``"WebSocket /ws" [accepted]``, ``... 403``, ``connection open``,
``connection rejected (403 Forbidden)`` and ``connection closed``. Any web page can open sockets
in a loop and each one wrote these lines, undoing the rejection throttling of #6188 and rolling
electron-log's 1 MiB file. They are dropped unless the root logger is at DEBUG (dev mode, or an
``AURALIS_LOG_LEVEL=debug`` support session); lifecycle lines (start, startup, shutdown) stay.

:copyright: (C) 2024 Auralis Team
:license: AGPL-3.0-or-later (dual-licensed, see LICENSE / COMMERCIAL_LICENSE.md)
"""

import logging
import re

_PER_CONNECTION = re.compile(
    r'^(?:\S+ - "WebSocket .*" (?:\[accepted\]|\d+)|connection (?:open|closed|rejected \(.*\)))$'
)


class PerConnectionFilter(logging.Filter):
    """Drop uvicorn's INFO line for one WebSocket connection event, unless debugging."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno != logging.INFO or logging.getLogger().getEffectiveLevel() <= logging.DEBUG:
            return True
        return _PER_CONNECTION.match(record.getMessage()) is None


def install_uvicorn_connection_filter() -> None:
    """Attach the filter to ``uvicorn.error`` once; call before ``uvicorn.run``."""
    target = logging.getLogger("uvicorn.error")
    if not any(isinstance(f, PerConnectionFilter) for f in target.filters):
        target.addFilter(PerConnectionFilter())
