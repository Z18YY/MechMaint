from __future__ import annotations

import json
import shutil
from pathlib import Path

from agent.loop import AgentLoop
from agent.web.app import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]


def _prepare_root(tmp_path: Path) -> None:
    shutil.copytree(REPO_ROOT / "templates", tmp_path / "templates", ignore=shutil.ignore_patterns("USER.local.md"))
    (tmp_path / "model_config.json").write_text(
        json.dumps({
            "agents": {"defaults": {"model": "work", "provider": "auto"}},
            "models": [{
                "name": "work",
                "provider": "deepseek",
                "mainModelId": "smart-model",
                "secondaryModelId": "cheap-model",
                "apiKey": "",
                "apiBase": "https://api.deepseek.com",
            }],
            "providers": {},
        }),
        encoding="utf-8",
    )


def test_agent_loop_does_not_register_team_tools(tmp_path: Path) -> None:
    _prepare_root(tmp_path)

    loop = AgentLoop(tmp_path, verbose=False, startup_compaction=False)

    assert not hasattr(loop, "team_manager")
    assert {
        "spawn_teammate",
        "list_teammates",
        "send_message",
        "read_inbox",
        "broadcast",
        "shutdown_teammate",
    }.isdisjoint(loop.registry.names())


def test_web_app_does_not_register_team_api_routes(tmp_path: Path) -> None:
    _prepare_root(tmp_path)

    app = create_app(tmp_path)
    routes = {resource.get_info().get("path") for resource in app.router.resources()}

    assert "/api/team" not in routes
    assert not any(str(path or "").startswith("/api/team/") for path in routes)
