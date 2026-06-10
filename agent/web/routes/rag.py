from __future__ import annotations

from aiohttp import web

from ..state import WebUIState


def register(app: web.Application, state: WebUIState) -> None:
    app.router.add_get("/api/rag", get_rag)
    app.router.add_post("/api/rag/search", post_rag_search)


async def get_rag(request: web.Request) -> web.Response:
    state: WebUIState = request.app["state"]
    return state._json(state.loop.rag_service.status())


async def post_rag_search(request: web.Request) -> web.Response:
    state: WebUIState = request.app["state"]
    body = await state._body(request)
    query = str(body.get("query") or "")
    top_k = state.safe_int(str(body.get("topK") or body.get("top_k") or ""), fallback=5)
    result = state.loop.rag_service.search(query, top_k=top_k)
    return state._json(result.to_dict())
