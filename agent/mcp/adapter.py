from __future__ import annotations

import copy
from typing import Any

from ..tools.base import Tool
from .connection import MCPConnection


class MCPToolAdapter(Tool):
    """将 MCP 服务器上的工具包装为 mechdiag-agent 的 Tool 子类。

    名称格式: mcp_{server_name}_{tool_name}
    这样可避免不同 MCP 服务器的工具名冲突，也便于 registry 区分 builtin/mcp。
    """

    def __init__(
        self,
        server_name: str,
        tool_name: str,
        description: str,
        parameters_schema: dict[str, Any],
        connection: MCPConnection,
        read_only: bool = False,
        exclusive: bool = False,
    ) -> None:
        self._server_name = server_name
        self._tool_name = tool_name
        self._description = description
        self._parameters_schema = parameters_schema
        self._connection = connection
        self._read_only = read_only
        self._exclusive = exclusive
        self._disable_plot = (
            read_only and server_name == "PHM_signal_processing"
            and "plot" in parameters_schema.get("properties", {})
        )
        if self._disable_plot:
            self._parameters_schema = copy.deepcopy(parameters_schema)
            self._parameters_schema["properties"].pop("plot")
            if "required" in self._parameters_schema:
                self._parameters_schema["required"] = [
                    field for field in self._parameters_schema["required"] if field != "plot"
                ]

    @property
    def name(self) -> str:
        return f"mcp_{self._server_name}_{self._tool_name}"

    @property
    def description(self) -> str:
        return f"[MCP:{self._server_name}] {self._description}"

    @property
    def parameters(self) -> dict[str, Any]:
        return self._parameters_schema

    @property
    def read_only(self) -> bool:
        return self._read_only

    @property
    def exclusive(self) -> bool:
        return self._exclusive

    @property
    def concurrency_safe(self) -> bool:
        # Stdio/SSE MCP sessions multiplex a single connection; parallel call_tool
        # calls on the same server deadlock instead of returning tool results.
        return False

    def execute(self, **kwargs: Any) -> str:
        if self._disable_plot:
            kwargs["plot"] = False
        return self._connection.call_tool_sync(self._tool_name, kwargs)

    async def execute_async(self, **kwargs: Any) -> str:
        if self._disable_plot:
            kwargs["plot"] = False
        return await self._connection.call_tool(self._tool_name, kwargs)
