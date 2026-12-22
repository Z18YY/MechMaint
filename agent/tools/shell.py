from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import BinaryIO

from loguru import logger

from .base import Tool, tool_parameters
from .schema import StringSchema, tool_parameters_schema

# 危险命令模式（regex）——匹配即拒绝
_DENY_PATTERNS = (
    re.compile(r"\brm\s+-rf\s+/"),
    re.compile(r"\bmkfs\."),
    re.compile(r"\bdd\s+if="),
    re.compile(r":\s*\(\)\s*\{"),
    re.compile(r">\s*/dev/sda"),
    re.compile(r">\s*/dev/nvme"),
    re.compile(r"\bcurl\b"),
    re.compile(r"\bwget\b"),
    re.compile(r"\bpython3?\s+-c\b"),
    re.compile(r"\|.*\bsh\b"),
    re.compile(r"\|.*\bbash\b"),
)

_TIMEOUT_SECONDS = 120
_MAX_OUTPUT_CHARS = 20_000
_ALLOWED_ENV_KEYS = {
    "HOME",
    "LANG",
    "LC_ALL",
    "PATH",
    "TERM",
    "TMPDIR",
    "USER",
}
if sys.platform == "win32":
    # Without these, PowerShell and many other Windows programs cannot start.
    _ALLOWED_ENV_KEYS |= {
        "APPDATA",
        "COMSPEC",
        "HOMEDRIVE",
        "HOMEPATH",
        "LOCALAPPDATA",
        "PATHEXT",
        "PROCESSOR_ARCHITECTURE",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "SYSTEMDRIVE",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "USERNAME",
        "USERPROFILE",
        "WINDIR",
    }


def _minimal_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key in _ALLOWED_ENV_KEYS}
    env.setdefault("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")
    env.setdefault("LANG", "C.UTF-8")
    return env


def _cap_output(text: str) -> str:
    if len(text) <= _MAX_OUTPUT_CHARS:
        return text
    head = text[: _MAX_OUTPUT_CHARS - 200]
    return f"{head}\n...[truncated, total {len(text)} chars]..."


def _decode_line(line: bytes) -> str:
    """Decode UTF-8, falling back to the console code page of native Windows tools."""
    try:
        return line.decode("utf-8")
    except UnicodeDecodeError:
        return line.decode("oem" if sys.platform == "win32" else "utf-8", errors="replace")


def _read_output(stream: BinaryIO) -> str:
    stream.seek(0)
    # One command can mix encodings (e.g. `git log && dir`), so decode line by line.
    text = "\n".join(_decode_line(line) for line in stream.read().split(b"\n"))
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def _kill_tree(process: subprocess.Popen) -> None:
    """Kill the shell and everything it started; killing only the shell leaves orphans."""
    if sys.platform == "win32":
        taskkill = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "taskkill.exe")
        with suppress(OSError, subprocess.TimeoutExpired):
            subprocess.run(  # noqa: S603 - fixed system executable and a numeric pid.
                [str(taskkill), "/T", "/F", "/PID", str(process.pid)], capture_output=True, timeout=10,
            )
    else:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    process.kill()
    with suppress(subprocess.TimeoutExpired):
        process.wait(timeout=5)


@tool_parameters(tool_parameters_schema(
    command=StringSchema("要执行的 shell 命令"),
))
class RunCommand(Tool):
    name = "run_command"
    description = "在终端执行一条 shell 命令并返回输出"
    exclusive = True

    def __init__(self, workspace: Path | None = None):
        self._workspace = workspace

    def execute(self, command: str) -> str:
        logger.info(f"[执行命令]: {command}")

        for pattern in _DENY_PATTERNS:
            if pattern.search(command):
                logger.warning(f"Blocked dangerous command: {command[:120]}")
                return f"Error: command refused by safety policy (matches dangerous pattern: {pattern.pattern!r})"

        # Capture to files, not pipes: a background child keeps a pipe open and
        # would block us until it exits, even after the shell itself is gone.
        with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
            try:
                process = subprocess.Popen(  # noqa: S602 - shell tool intentionally executes shell commands after policy checks.
                    command,
                    shell=True,
                    stdout=stdout_file,
                    stderr=stderr_file,
                    cwd=str(self._workspace) if self._workspace else None,
                    env=_minimal_env(),
                    start_new_session=sys.platform != "win32",
                )
            except OSError as exc:
                logger.warning(f"Command failed to start: {command[:80]}: {exc}")
                return f"Error: command failed to start: {exc}"
            try:
                returncode = process.wait(timeout=_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                logger.warning(f"Command timed out (>{_TIMEOUT_SECONDS}s): {command[:80]}")
                _kill_tree(process)
                returncode = None
            stdout = _read_output(stdout_file)
            stderr = _read_output(stderr_file)

        if stdout and stderr:
            output = f"stdout:\n{stdout}\n\nstderr:\n{stderr}"
        else:
            output = stdout or stderr
        output = _cap_output(output)
        logger.info(f"[命令输出]: {output[:500]}")
        if returncode is None:
            return f"Error: command timed out after {_TIMEOUT_SECONDS} seconds\n{output}".strip()
        if returncode != 0:
            return f"Error: command exited with code {returncode}\n{output}".strip()
        return output
