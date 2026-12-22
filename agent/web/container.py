from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aiohttp import web

from .state import WebUIState


@dataclass
class WebContainer:
    """Composition boundary for the aiohttp WebUI application."""

    state: WebUIState

    @classmethod
    def create(
        cls,
        root: Path,
        *,
        webui_host: str | None = None,
        webui_port: int | None = None,
    ) -> WebContainer:
        return cls(WebUIState(root, webui_host=webui_host, webui_port=webui_port))

    async def startup(self, app: web.Application) -> None:
        await self.state.loop.init_mcp_async()
        try:
            await self.state.external_bridge.start()
            await self.state.loop.scheduler_service.start()
        except BaseException:
            await self.cleanup(app)
            raise

    async def cleanup(self, app: web.Application) -> None:
        self.state.loop.scheduler_service.stop()
        try:
            await self.state.external_bridge.stop()
        finally:
            await self.state.loop.close_mcp_async()
