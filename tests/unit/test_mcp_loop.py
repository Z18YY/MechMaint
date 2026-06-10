"""Tests for AgentLoop MCP lifecycle helpers."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from agent.loop import AgentLoop


def test_close_mcp_async_awaits_client_close(tmp_path: Path) -> None:
    loop = AgentLoop(root=tmp_path, verbose=False, startup_compaction=False)
    client = MagicMock()
    client.close = AsyncMock()
    loop.mcp_client = client

    asyncio.run(loop.close_mcp_async())

    client.close.assert_awaited_once()


def test_close_mcp_sync_does_not_create_unawaited_coroutine(tmp_path: Path) -> None:
    loop = AgentLoop(root=tmp_path, verbose=False, startup_compaction=False)
    client = MagicMock()
    client.close = AsyncMock()
    loop.mcp_client = client

    async def _reload_inside_running_loop() -> None:
        loop.close_mcp()
        client.close.assert_not_awaited()

    asyncio.run(_reload_inside_running_loop())
