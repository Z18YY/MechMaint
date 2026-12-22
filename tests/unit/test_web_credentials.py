from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import web

from agent.mcp.config import save_mcp_config
from agent.model_config import ModelEntry, ProviderConfig, _resolve_credentials
from agent.providers.registry import find_by_name
from agent.web.services.model_service import ModelService
from agent.web.state import WebUIState


def test_model_headers_and_key_round_trip_only_at_same_destination():
    config = {
        "models": [{
            "name": "test", "provider": "deepseek", "apiBase": "https://api.deepseek.com",
            "apiKey": "fixture-key", "extraHeaders": {"Authorization": "Bearer fixture"},
        }],
    }
    masked = ModelService.redact_apikeys(config)
    assert masked["models"][0]["extraHeaders"] == {"Authorization": "***"}
    assert "fixture" not in json.dumps(masked)
    ModelService._restore_masked_keys(masked, config)
    assert masked == config

    masked = ModelService.redact_apikeys(config)
    masked["models"][0]["apiBase"] = "https://other.example"
    with pytest.raises(ValueError, match="destination"):
        ModelService._restore_masked_keys(masked, config)


def test_provider_fallback_does_not_send_secrets_to_a_different_endpoint():
    spec = find_by_name("deepseek")
    providers = {
        "deepseek": ProviderConfig("fixture", "https://api.deepseek.com", {"X-Key": "secret"}, None),
    }
    entry = ModelEntry("test", "test", "test", "deepseek", api_base="https://other.example")
    key, base, headers, _ = _resolve_credentials(entry, providers, spec)
    assert (key, base, headers) == (None, "https://other.example", None)


def test_mcp_ui_masks_secrets_and_preserves_placeholders(tmp_path, monkeypatch):
    monkeypatch.setenv("MECHMAINT_FIXTURE_TOKEN", "expanded-fixture")
    field = "TOKEN"
    placeholder = "${MECHMAINT_FIXTURE_TOKEN}"
    raw = {
        "servers": {
            "example": {
                "transport": "stdio", "command": "example", "args": ["--local"],
                "env": {field: placeholder},
            },
        },
    }
    save_mcp_config(tmp_path, raw)
    state = SimpleNamespace(
        root=tmp_path, _json=WebUIState._json, _body=WebUIState._body, active_turn=False,
        control=lambda: {"mode": "ask_before_edit", "pending": None},
        lock=asyncio.Lock(), loop=SimpleNamespace(reload_mcp_async=AsyncMock()),
    )
    response = asyncio.run(WebUIState.get_mcp_config(state, None))
    assert "expanded-fixture" not in response.text
    body = json.loads(response.text)
    assert body["servers"]["example"]["env"][field] == "***"
    request = SimpleNamespace(content_type="application/json", json=AsyncMock(return_value=body))
    asyncio.run(WebUIState.post_mcp_config(state, request))
    saved = json.loads((tmp_path / "mcp_config.json").read_text(encoding="utf-8"))
    assert saved["servers"]["example"]["env"][field] == placeholder
    state.loop.reload_mcp_async.assert_awaited_once()

    body["servers"]["example"]["command"] = "different"
    body["servers"]["example"]["env"][field] = "***"
    with pytest.raises(web.HTTPBadRequest):
        asyncio.run(WebUIState.post_mcp_config(state, request))
    state.loop.reload_mcp_async.assert_awaited_once()
