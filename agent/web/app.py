from __future__ import annotations

import json
import uuid
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web
from loguru import logger

from ..attachments import MAX_DOC_BYTES, MAX_IMAGE_BYTES
from .container import WebContainer
from .routes import (
    assets,
    chat,
    control,
    diagnostics,
    external,
    memory,
    model,
    rag,
    scheduler,
    skills,
)


@web.middleware
async def error_middleware(request: web.Request, handler):
    try:
        return await handler(request)
    except web.HTTPException as exc:
        if request.path.startswith("/api/"):
            return web.json_response(
                {"error": exc.reason or exc.text},
                status=exc.status,
                dumps=lambda value: json.dumps(value, ensure_ascii=False),
            )
        raise
    except Exception:
        error_id = uuid.uuid4().hex[:12]
        logger.exception("Unhandled exception in {} [{}]", request.path, error_id)
        if request.path.startswith("/api/"):
            return web.json_response(
                {"error": "Internal server error", "errorId": error_id},
                status=500,
                dumps=lambda value: json.dumps(value, ensure_ascii=False),
            )
        raise


def _is_loopback(host: str | None) -> bool:
    if host == "localhost":
        return True
    try:
        return bool(host and ip_address(host).is_loopback)
    except ValueError:
        return False


def _origin_key(value: str) -> tuple[str, str, int]:
    url = urlsplit(value)
    if (
        url.scheme not in {"http", "https"} or not url.hostname
        or url.username is not None or url.path or url.query or url.fragment
    ):
        raise ValueError("Invalid HTTP origin")
    return url.scheme, url.hostname, url.port or (443 if url.scheme == "https" else 80)


def browser_boundary(bind_host: str | None):
    loopback_only = _is_loopback(bind_host or "127.0.0.1")

    @web.middleware
    async def validate_request(request: web.Request, handler):
        if request.path.startswith("/api/") or request.path == "/ws":
            try:
                expected = _origin_key(f"{request.scheme}://{request.host}")
                origin = request.headers.get("Origin")
                if loopback_only and not _is_loopback(expected[1]):
                    raise ValueError("Non-loopback Host header")
                if (
                    request.headers.get("Sec-Fetch-Site") == "cross-site"
                    or (origin is not None and _origin_key(origin) != expected)
                ):
                    raise ValueError("Cross-origin request")
            except ValueError as exc:
                raise web.HTTPForbidden(reason="Request origin is not allowed") from exc
        return await handler(request)

    return validate_request


def create_app(
    root: Path,
    *,
    webui_host: str | None = None,
    webui_port: int | None = None,
) -> web.Application:
    container = WebContainer.create(root, webui_host=webui_host, webui_port=webui_port)
    state = container.state
    max_attachment_bytes = max(MAX_DOC_BYTES, MAX_IMAGE_BYTES)
    app = web.Application(
        client_max_size=max_attachment_bytes + 1024 * 1024,
        middlewares=[error_middleware, browser_boundary(webui_host)],
    )
    app["container"] = container
    app["state"] = state
    for register in (
        skills.register,
        assets.register,
        memory.register,
        control.register,
        diagnostics.register,
        scheduler.register,
        external.register,
        rag.register,
        model.register,
        chat.register,
    ):
        register(app, state)
    app.on_startup.append(_startup)
    app.on_cleanup.append(_cleanup)
    return app


async def _startup(app: web.Application) -> None:
    container: WebContainer = app["container"]
    await container.startup(app)


async def _cleanup(app: web.Application) -> None:
    container: WebContainer = app["container"]
    await container.cleanup(app)
