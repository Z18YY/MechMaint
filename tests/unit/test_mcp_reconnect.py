"""MCP connections must recover when the server process dies."""

from __future__ import annotations

import asyncio
import os
import signal
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest

from agent.mcp.config import ServerConfig
from agent.mcp.connection import StdioConnection

_SERVER = """
import os
from pathlib import Path
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("demo")

@mcp.tool()
def pid() -> str:
    return str(os.getpid())

@mcp.tool()
def crash(log: str) -> str:
    with Path(log).open("a") as f:
        f.write("called\\n")
    os._exit(3)

mcp.run()
"""


def _with_connection(tmp_path: Path, exercise: Callable[[StdioConnection], Awaitable[None]]) -> None:
    script = tmp_path / "server.py"
    script.write_text(_SERVER, encoding="utf-8")

    async def main() -> None:
        connection = StdioConnection("demo", ServerConfig(
            name="demo", transport="stdio", enabled=True, command=sys.executable, args=("-B", str(script)),
        ))
        assert await connection.connect()
        try:
            await exercise(connection)
        finally:
            await connection.disconnect()

    asyncio.run(main())


async def _kill_server(connection: StdioConnection) -> str:
    pid = await connection.call_tool("pid", {})
    os.kill(int(pid), signal.SIGTERM)
    for _ in range(50):
        if not connection.connected:
            break
        await asyncio.sleep(0.05)
    return pid


def test_dead_server_is_reported_as_disconnected(tmp_path: Path) -> None:
    async def exercise(connection: StdioConnection) -> None:
        await _kill_server(connection)
        assert not connection.connected

    _with_connection(tmp_path, exercise)


def test_call_after_server_died_reconnects(tmp_path: Path) -> None:
    async def exercise(connection: StdioConnection) -> None:
        old_pid = await _kill_server(connection)

        new_pid = await connection.call_tool("pid", {})

        assert int(new_pid) != int(old_pid)
        assert connection.connected

    _with_connection(tmp_path, exercise)


def test_worker_thread_call_after_server_died_reconnects(tmp_path: Path) -> None:
    async def exercise(connection: StdioConnection) -> None:
        old_pid = await _kill_server(connection)

        new_pid = await asyncio.to_thread(connection.call_tool_sync, "pid", {})

        assert int(new_pid) != int(old_pid)

    _with_connection(tmp_path, exercise)


def test_parallel_calls_after_server_died_share_one_new_server(tmp_path: Path) -> None:
    async def exercise(connection: StdioConnection) -> None:
        await _kill_server(connection)

        pids = await asyncio.gather(*(connection.call_tool("pid", {}) for _ in range(3)))

        assert len(set(pids)) == 1

    _with_connection(tmp_path, exercise)


def test_call_that_crashes_the_server_is_not_repeated(tmp_path: Path) -> None:
    log = tmp_path / "calls.log"

    async def exercise(connection: StdioConnection) -> None:
        with pytest.raises(RuntimeError, match="connection lost.*may or may not have completed"):
            await connection.call_tool("crash", {"log": str(log)})
        assert log.read_text() == "called\n"

        assert (await connection.call_tool("pid", {})).isdigit()

    _with_connection(tmp_path, exercise)


def test_failed_reconnect_is_reported_and_tried_again_next_time(tmp_path: Path) -> None:
    async def exercise(connection: StdioConnection) -> None:
        await _kill_server(connection)
        script = tmp_path / "server.py"
        script.rename(tmp_path / "moved.py")
        with pytest.raises(RuntimeError, match="not connected"):
            await connection.call_tool("pid", {})

        (tmp_path / "moved.py").rename(script)

        assert (await connection.call_tool("pid", {})).isdigit()

    _with_connection(tmp_path, exercise)


def test_disconnect_during_reconnect_stays_disconnected(tmp_path: Path) -> None:
    async def exercise(connection: StdioConnection) -> None:
        await _kill_server(connection)
        call = asyncio.create_task(connection.call_tool("pid", {}))
        await asyncio.sleep(0)

        await connection.disconnect()
        await asyncio.gather(call, return_exceptions=True)

        assert not connection.connected
        with pytest.raises(RuntimeError, match="not connected"):
            await connection.call_tool("pid", {})

    _with_connection(tmp_path, exercise)
