from __future__ import annotations

import json
from pathlib import PureWindowsPath
from typing import Any

from .models import PermissionDecision, PermissionMode, RiskLevel

_SENSITIVE_PATH_PARTS = {
    ".git",
    "memory",
    "node_modules",
}

_CREDENTIAL_FILENAMES = {
    "mcp_config.json",
    "model_config.json",
    "rag_config.json",
}

# Leave space for the labels in Interaction.ask's 1000-character context.
_MAX_COMMAND_PREVIEW = 800


class PermissionPolicy:
    """Claude-style execution-mode policy for high-impact tools."""

    def assess(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None,
        mode: str,
        *,
        registry=None,
    ) -> PermissionDecision:
        args = arguments or {}
        if mode == PermissionMode.AUTO.value:
            return PermissionDecision.allow(tool_name=tool_name, arguments=args)
        if mode == PermissionMode.PLAN.value:
            return self._assess_plan(tool_name, args, registry=registry)
        if mode in {"normal", PermissionMode.ASK_BEFORE_EDIT.value, ""}:
            return self._assess_ask_before_edit(tool_name, args)
        return PermissionDecision.deny(
            tool_name=tool_name,
            arguments=args,
            reason=f"unknown permission mode: {mode}",
        )

    def _assess_plan(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        registry=None,
    ) -> PermissionDecision:
        if tool_name == "ask_user" or tool_name == "propose_plan":
            return PermissionDecision.allow(tool_name=tool_name, arguments=arguments)
        if tool_name == "scheduler":
            if _scheduler_action(arguments) == "list":
                return PermissionDecision.allow(tool_name=tool_name, arguments=arguments)
            return PermissionDecision.deny(
                tool_name=tool_name,
                arguments=arguments,
                reason="Plan mode only allows scheduler(action='list'); durable job changes require an approved plan.",
            )
        tool = registry.get(tool_name) if registry is not None else None
        if tool is not None and bool(getattr(tool, "read_only", False)):
            return PermissionDecision.allow(tool_name=tool_name, arguments=arguments)
        return PermissionDecision.deny(
            tool_name=tool_name,
            arguments=arguments,
            reason="Plan mode only allows read-only tools plus ask_user/propose_plan.",
        )

    def _assess_ask_before_edit(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> PermissionDecision:
        if tool_name == "run_command":
            command = str(arguments.get("command") or "")
            if len(json.dumps(command, ensure_ascii=False)) > _MAX_COMMAND_PREVIEW:
                return PermissionDecision.deny(
                    tool_name=tool_name,
                    arguments=arguments,
                    reason="shell command is too long to display completely for approval",
                )
            return PermissionDecision.approval(
                tool_name=tool_name,
                arguments=arguments,
                reason="shell command requires explicit approval",
            )
        if tool_name == "scheduler":
            action = _scheduler_action(arguments)
            if action == "list":
                return PermissionDecision.allow(tool_name=tool_name, arguments=arguments)
            if action in {"add", "update", "remove", "pause", "resume", "run"}:
                return PermissionDecision.approval(
                    tool_name=tool_name,
                    arguments=arguments,
                    reason="scheduler jobs persist and may run later outside the current user turn.",
                    risk=RiskLevel.HIGH.value if action in {"add", "update", "remove", "run"} else RiskLevel.MEDIUM.value,
                )
        if tool_name in {"write_file", "edit_file"}:
            path = str(arguments.get("path") or "")
            if _is_sensitive_path(path):
                return PermissionDecision.approval(
                    tool_name=tool_name,
                    arguments=arguments,
                    reason=f"sensitive or runtime path: {path}",
                )
            if tool_name == "edit_file" and bool(arguments.get("replace_all")):
                return PermissionDecision.approval(
                    tool_name=tool_name,
                    arguments=arguments,
                    reason=f"bulk replace requested in {path}",
                    risk=RiskLevel.MEDIUM.value,
                )
        return PermissionDecision.allow(tool_name=tool_name, arguments=arguments)


def _path_parts(path: str) -> tuple[str, ...]:
    path_value = PureWindowsPath(path.strip())
    parts = path_value.parts[1:] if path_value.anchor else path_value.parts
    # Windows paths may use case aliases, trailing dots, and alternate streams.
    return tuple(
        ".." if part.rstrip() == ".." else part.partition(":")[0].rstrip(" .").casefold()
        for part in parts
    )


def is_credential_path(path: str) -> bool:
    parts = _path_parts(path)
    if not parts:
        return False
    name = parts[-1]
    return name in _CREDENTIAL_FILENAMES or name == ".env" or name.startswith(".env.")


def _is_sensitive_path(path: str) -> bool:
    parts = _path_parts(path)
    if not parts:
        return False
    if any(part in _SENSITIVE_PATH_PARTS for part in parts):
        return True
    if any(parent == "webui" and child == "dist" for parent, child in zip(parts, parts[1:], strict=False)):
        return True
    if ".." in parts:
        return True
    return is_credential_path(path) or parts[-1].endswith(".local.md")


def _scheduler_action(arguments: dict[str, Any]) -> str:
    return str(arguments.get("action") or "").strip().lower()
