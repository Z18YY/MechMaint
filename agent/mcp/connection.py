from __future__ import annotations

import asyncio
import os
from abc import ABC, abstractmethod
from concurrent.futures import TimeoutError as WorkerTimeoutError
from pathlib import Path
from typing import Any

from loguru import logger

from .config import ServerConfig

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.sse import sse_client
    from mcp.client.stdio import stdio_client
    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False
    ClientSession = None  # type: ignore[misc,assignment]
    StdioServerParameters = None  # type: ignore[misc,assignment]

CONNECT_TIMEOUT_SECONDS = 15
REQUEST_TIMEOUT_SECONDS = 90


class MCPConnection(ABC):
    """单个 MCP 服务器的连接抽象。

    connect() 成功后，若服务器进程退出或连接断开，下一次工具调用会自动重连；
    disconnect() 之后不再重连。_loop 非空表示连接应当保持可用。
    """

    def __init__(self, server_name: str, config: ServerConfig) -> None:
        self.server_name = server_name
        self.config = config
        self._session: Any = None
        self._read_stream: Any = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._owner: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._lifecycle_lock = asyncio.Lock()
        self._request_lock = asyncio.Lock()
        self._requests: set[asyncio.Task] = set()

    @property
    def connected(self) -> bool:
        return self._session is not None and not self._stop.is_set() and not self._server_gone()

    def _server_gone(self) -> bool:
        # The SDK closes its end of the read stream once the server's output ends.
        return self._read_stream.statistics().open_send_streams == 0

    @abstractmethod
    async def _enter_client(self) -> Any:
        """返回异步上下文管理器，其 __aenter__ 产生 (read_stream, write_stream)。"""
        ...

    async def connect(self) -> bool:
        if not MCP_AVAILABLE:
            logger.error(f"[MCP:{self.server_name}] mcp SDK not installed")
            return False
        if self.connected:
            return True
        self._loop = asyncio.get_running_loop()
        self._lifecycle_lock = asyncio.Lock()
        opened = False
        try:
            async with self._lifecycle_lock:
                opened = await self._open()
        finally:
            if not opened:
                self._loop = None
        return opened

    async def _open(self) -> bool:
        self._stop = asyncio.Event()
        self._request_lock = asyncio.Lock()
        ready = asyncio.get_running_loop().create_future()
        self._owner = asyncio.create_task(self._serve(ready))
        opened = False
        try:
            opened = await asyncio.wait_for(asyncio.shield(ready), CONNECT_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            logger.warning(f"[MCP:{self.server_name}] connection timed out")
        finally:
            if not opened:
                await self._teardown()
        return opened

    async def _ensure_connected(self) -> None:
        """Replace a dead server; concurrent callers share the same reconnect."""
        async with self._lifecycle_lock:
            if self.connected:
                return
            if self._loop is not None:
                logger.warning(f"[MCP:{self.server_name}] connection lost, reconnecting")
                await self._teardown()
                if await self._open():
                    return
            raise RuntimeError(f"MCP server '{self.server_name}' not connected")

    async def _serve(self, ready: asyncio.Future[bool]) -> None:
        """Enter and exit the SDK's AnyIO contexts in the same long-lived task."""
        try:
            async with await self._enter_client() as streams, ClientSession(*streams) as session:
                await session.initialize()
                self._read_stream = streams[0]
                self._session = session
                ready.set_result(True)
                logger.info(f"[MCP:{self.server_name}] connected")
                try:
                    await self._stop.wait()
                finally:
                    pending = tuple(self._requests)
                    for request in pending:
                        request.cancel()
                    if pending:
                        await asyncio.gather(*pending, return_exceptions=True)
        except Exception as exc:
            logger.warning(f"[MCP:{self.server_name}] connection failed: {exc}")
        finally:
            self._session = None
            if not ready.done():
                ready.set_result(False)

    async def disconnect(self) -> None:
        if self._loop is None:
            return
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("MCP disconnect must run on the connection's event loop")
        async with self._lifecycle_lock:
            self._loop = None
            await self._teardown()
        logger.info(f"[MCP:{self.server_name}] disconnected")

    async def _teardown(self) -> None:
        owner = self._owner
        if owner is None:
            return
        self._stop.set()
        if self._session is None:
            owner.cancel()
        await asyncio.gather(owner, return_exceptions=True)
        self._owner = None

    async def list_tools(self) -> list[dict[str, Any]]:
        if not self.connected:
            return []
        try:
            result = await self._request("list_tools", timeout=CONNECT_TIMEOUT_SECONDS)
            return [
                {
                    "name": t.name,
                    "description": t.description or "",
                    "inputSchema": getattr(t, "input_schema", getattr(t, "inputSchema", {})),
                }
                for t in result.tools
            ]
        except Exception as e:
            logger.warning(f"[MCP:{self.server_name}] list_tools failed: {e}")
            return []

    async def _request(self, method: str, *args: Any, timeout: float, **kwargs: Any) -> Any:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("MCP requests must run on the connection's event loop")

        sent = False

        async def invoke() -> Any:
            nonlocal sent
            task = asyncio.current_task()
            self._requests.add(task)
            try:
                async with self._request_lock:
                    if not self.connected:
                        raise RuntimeError(f"MCP server '{self.server_name}' not connected")
                    sent = True
                    return await getattr(self._session, method)(*args, **kwargs)
            finally:
                self._requests.discard(task)

        try:
            return await asyncio.wait_for(invoke(), timeout)
        except asyncio.TimeoutError as exc:
            raise TimeoutError(f"MCP server '{self.server_name}' timed out after {timeout}s") from exc
        except asyncio.CancelledError:
            if self._stop.is_set():
                raise RuntimeError(f"MCP server '{self.server_name}' is closing") from None
            raise
        except Exception as exc:
            if not sent or self.connected:
                raise
            # Never repeat the request here: the server may already have acted on it.
            raise RuntimeError(
                f"MCP server '{self.server_name}' connection lost; the request may or may not "
                "have completed. The next call will reconnect."
            ) from exc

    def call_tool_sync(self, tool_name: str, arguments: dict[str, Any]) -> str:
        """Bridge a ToolRegistry worker to the connection's event loop."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RuntimeError("Use the async MCP tool call inside an event loop")
        loop = self._loop
        if loop is None or loop.is_closed():
            raise RuntimeError(f"MCP server '{self.server_name}' not connected")
        call = self.call_tool(tool_name, arguments)
        if loop.is_running():
            future = asyncio.run_coroutine_threadsafe(call, loop)
            try:
                return future.result(timeout=CONNECT_TIMEOUT_SECONDS + REQUEST_TIMEOUT_SECONDS + 5)
            except WorkerTimeoutError:
                future.cancel()
                raise
        return loop.run_until_complete(call)

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> str:
        loop = self._loop
        if loop is None or not loop.is_running():
            raise RuntimeError(f"MCP server '{self.server_name}' not connected")
        if asyncio.get_running_loop() is not loop:
            future = asyncio.run_coroutine_threadsafe(self._call_tool(tool_name, arguments), loop)
            return await asyncio.wrap_future(future)
        return await self._call_tool(tool_name, arguments)

    async def _call_tool(self, tool_name: str, arguments: dict[str, Any]) -> str:
        if not self.connected:
            await self._ensure_connected()
        result = await self._request(
            "call_tool", tool_name, arguments=arguments, timeout=REQUEST_TIMEOUT_SECONDS,
        )
        texts: list[str] = []
        for item in result.content:
            if getattr(item, "type", None) == "text":
                texts.append(item.text)
            else:
                texts.append(str(item))
        output = "\n".join(texts) or "(empty result)"
        if getattr(result, "is_error", getattr(result, "isError", False)):
            return f"Error: {output}"
        return output


# 允许传递给 MCP 子进程的环境变量白名单
_SAFE_ENV_KEYS = frozenset(
    {"PATH", "HOME", "USER", "SHELL", "LANG", "LC_ALL", "TMPDIR", "TERM", "PWD"}
)


class StdioConnection(MCPConnection):
    """通过子进程 stdio 连接 MCP 服务器。"""

    def __init__(self, server_name: str, config: ServerConfig, *, cwd: Path | None = None) -> None:
        super().__init__(server_name, config)
        self.cwd = cwd

    async def _enter_client(self) -> Any:
        base_env = {k: v for k, v in os.environ.items() if k in _SAFE_ENV_KEYS}
        if self.config.env:
            base_env.update(self.config.env)
        params = StdioServerParameters(
            command=self.config.command or "",
            args=list(self.config.args),
            env=base_env or None,
            cwd=self.cwd,
        )
        return stdio_client(params)


class SSEConnection(MCPConnection):
    """通过 SSE HTTP 连接 MCP 服务器。"""

    async def _enter_client(self) -> Any:
        return sse_client(
            url=self.config.url or "",
            headers=self.config.headers,
        )
