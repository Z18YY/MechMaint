"""Tests for MCP tool adapter wiring."""

from __future__ import annotations

from unittest.mock import MagicMock

from agent.mcp.adapter import MCPToolAdapter


def test_mcp_tool_adapter_is_not_concurrency_safe_even_when_read_only() -> None:
    adapter = MCPToolAdapter(
        server_name="PHM_signal_processing",
        tool_name="time_frequency_features",
        description="Compute time/frequency features",
        parameters_schema={"type": "object", "properties": {}},
        connection=MagicMock(),
        read_only=True,
        exclusive=False,
    )

    assert adapter.read_only is True
    assert adapter.concurrency_safe is False
