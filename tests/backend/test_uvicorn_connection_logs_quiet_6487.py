"""uvicorn's per-request and per-WebSocket INFO lines stay out of the persisted log (#6487).

``uvicorn.run`` without ``access_log=False`` logged every request (query string included) on
``uvicorn.access``, and ``uvicorn.error`` logged ``[accepted]`` / ``connection open`` for every
socket, including origin-rejected ones, which undid the #6188 rejection throttling.
"""

import ast
import logging
import socket
import threading
import time
from pathlib import Path

import pytest

from config.uvicorn_log_filter import PerConnectionFilter, install_uvicorn_connection_filter

MAIN = Path(__file__).resolve().parents[2] / "auralis-web" / "backend" / "main.py"

PER_CONNECTION_LINES = [
    '127.0.0.1:49958 - "WebSocket /ws" [accepted]',
    '127.0.0.1:49962 - "WebSocket /ws?x=1" 403',
    "connection open",
    "connection closed",
    "connection rejected (403 Forbidden)",
]
LIFECYCLE_LINES = [
    "Started server process [1]",
    "Application startup complete.",
    "Uvicorn running on http://127.0.0.1:8765 (Press CTRL+C to quit)",
    "Shutting down",
]


def _record(message: str, level: int = logging.INFO) -> logging.LogRecord:
    return logging.LogRecord("uvicorn.error", level, __file__, 1, message, None, None)


def test_main_disables_uvicorn_access_log():
    run_calls = [
        node for node in ast.walk(ast.parse(MAIN.read_text()))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "run" and getattr(node.func.value, "id", "") == "uvicorn"
    ]
    assert len(run_calls) == 1
    access_log = {kw.arg: kw.value for kw in run_calls[0].keywords}["access_log"]
    assert isinstance(access_log, ast.Constant) and access_log.value is False


@pytest.mark.parametrize("message", PER_CONNECTION_LINES)
def test_per_connection_lines_are_dropped_at_info(message, monkeypatch):
    monkeypatch.setattr(logging.getLogger(), "level", logging.INFO)
    assert PerConnectionFilter().filter(_record(message)) is False


@pytest.mark.parametrize("message", LIFECYCLE_LINES)
def test_lifecycle_lines_are_kept(message, monkeypatch):
    monkeypatch.setattr(logging.getLogger(), "level", logging.INFO)
    assert PerConnectionFilter().filter(_record(message)) is True


def test_warnings_and_errors_are_never_dropped(monkeypatch):
    monkeypatch.setattr(logging.getLogger(), "level", logging.INFO)
    assert PerConnectionFilter().filter(_record("connection open", logging.WARNING)) is True
    assert PerConnectionFilter().filter(_record("connection closed", logging.ERROR)) is True


def test_the_lines_come_back_when_debugging(monkeypatch):
    monkeypatch.setattr(logging.getLogger(), "level", logging.DEBUG)
    assert PerConnectionFilter().filter(_record("connection open")) is True


def test_install_is_idempotent():
    target = logging.getLogger("uvicorn.error")
    before = list(target.filters)
    try:
        install_uvicorn_connection_filter()
        install_uvicorn_connection_filter()
        assert sum(isinstance(f, PerConnectionFilter) for f in target.filters) == 1
    finally:
        target.filters[:] = before


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.timeout(60)
def test_a_real_server_logs_neither_requests_nor_per_socket_lines(caplog):
    """The real uvicorn emits the lines the filter matches (guards a uvicorn/websockets rewording)."""
    import asyncio

    import httpx
    import uvicorn
    import websockets
    from fastapi import FastAPI, WebSocket

    app = FastAPI()

    @app.get("/x")
    async def x():
        return {}

    @app.websocket("/ws")
    async def ws_accepted(websocket: WebSocket):
        await websocket.accept()
        await websocket.close(code=1008)

    @app.websocket("/rejected")
    async def ws_rejected(websocket: WebSocket):
        await websocket.close(code=1008)

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=port, log_config=None, log_level="info", access_log=False,
    ))
    target = logging.getLogger("uvicorn.error")
    saved_filters = list(target.filters)
    thread = threading.Thread(target=server.run, daemon=True)
    try:
        with caplog.at_level(logging.INFO):
            install_uvicorn_connection_filter()
            thread.start()
            deadline = time.monotonic() + 20
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.05)
            assert server.started

            assert httpx.get(f"http://127.0.0.1:{port}/x?search=secret-term").status_code == 200

            async def sockets():
                async with websockets.connect(f"ws://127.0.0.1:{port}/ws") as client:
                    with pytest.raises(websockets.ConnectionClosed):
                        await client.recv()
                with pytest.raises(websockets.InvalidStatus):
                    async with websockets.connect(f"ws://127.0.0.1:{port}/rejected"):
                        pass

            asyncio.run(sockets())
            server.should_exit = True
            thread.join(10)
    finally:
        server.should_exit = True
        target.filters[:] = saved_filters

    messages = [r.getMessage() for r in caplog.records if r.name.startswith("uvicorn")]
    assert not [r for r in caplog.records if r.name == "uvicorn.access"]
    assert not any("secret-term" in m for m in messages)
    assert not any("WebSocket" in m or m.startswith("connection ") for m in messages), messages
    assert any("Application startup complete" in m for m in messages)
