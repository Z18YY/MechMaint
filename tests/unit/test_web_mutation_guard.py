from __future__ import annotations

import asyncio

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from agent.web.app import browser_boundary
from agent.web.mutation_guard import assert_web_mutation_allowed


def test_web_mutation_guard_allows_direct_user_action_in_ask_mode() -> None:
    assert_web_mutation_allowed({"mode": "ask_before_edit", "pending": None}, area="scheduler", action="run")


def test_web_mutation_guard_rejects_pending_interaction() -> None:
    with pytest.raises(web.HTTPConflict):
        assert_web_mutation_allowed(
            {"mode": "ask_before_edit", "pending": {"id": "ask_1"}},
            area="scheduler",
            action="run job",
        )


def test_web_mutation_guard_rejects_plan_mode_mutations() -> None:
    with pytest.raises(web.HTTPForbidden):
        assert_web_mutation_allowed({"mode": "plan", "pending": None}, area="scheduler", action="create")


@pytest.mark.parametrize(
    ("path", "headers"),
    [
        ("/api/mcp-config", {"Host": "127.0.0.1:8766", "Origin": "https://example.test"}),
        ("/ws", {"Host": "127.0.0.1:8766", "Origin": "http://127.0.0.1:8765"}),
        ("/api/bootstrap", {"Host": "example.test", "Origin": "http://example.test"}),
        ("/api/mcp-config", {"Host": "127.0.0.1:8766", "Sec-Fetch-Site": "cross-site"}),
    ],
)
def test_loopback_browser_boundary_rejects_cross_origin_and_untrusted_host(path, headers):
    async def handler(request):
        raise AssertionError("request must be rejected before the handler")

    request = make_mocked_request("GET", path, headers=headers)
    with pytest.raises(web.HTTPForbidden):
        asyncio.run(browser_boundary("127.0.0.1")(request, handler))


@pytest.mark.parametrize("origin", [None, "http://localhost:8766"])
def test_loopback_browser_boundary_keeps_same_origin_and_local_cli(origin):
    async def handler(request):
        return web.Response()

    headers = {"Host": "localhost:8766"}
    if origin:
        headers["Origin"] = origin
    request = make_mocked_request("GET", "/api/bootstrap", headers=headers)
    response = asyncio.run(browser_boundary("127.0.0.1")(request, handler))
    assert response.status == 200
