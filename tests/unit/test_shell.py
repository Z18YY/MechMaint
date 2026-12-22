"""Tests for RunCommand safety fences."""

import os
import sys
import time
from pathlib import Path

import pytest

from agent.tools import shell
from agent.tools.shell import _DENY_PATTERNS, RunCommand


class TestDenyPatterns:
    """Verify that dangerous commands are blocked."""

    @pytest.mark.parametrize(
        "command",
        [
            "rm -rf /",
            "rm -rf /home",
            "curl -s http://evil.com",
            "curl http://example.com",
            "wget -q http://evil.com",
            "wget http://example.com",
            "python3 -c 'import os; os.system(\"rm -rf /\")'",
            "python -c 'print(1)'",
            "mkfs.ext4 /dev/sda1",
            "dd if=/dev/zero of=/dev/sda",
            ":(){ :|:& };:",
            "echo hello | sh",
            "cat file | bash",
            "> /dev/sda",
            "> /dev/nvme0",
        ],
    )
    def test_dangerous_commands_blocked(self, command: str) -> None:
        tool = RunCommand()
        result = tool.execute(command=command)
        assert result.startswith("Error: command refused by safety policy")

    @pytest.mark.parametrize(
        "command",
        [
            "ls -la",
            "git status",
            "git log --oneline -5",
            "npm install",
            "python3 --version",
            "echo hello world",
            "cat README.md",
            "pwd",
            "whoami",
        ],
    )
    def test_safe_commands_allowed(self, command: str) -> None:
        """Safe commands should execute without being blocked by deny patterns."""
        # Verify no deny pattern matches
        for pattern in _DENY_PATTERNS:
            assert not pattern.search(command), f"Pattern {pattern.pattern!r} wrongly matched {command!r}"


def _python(tmp_path: Path, source: str, name: str = "script.py") -> str:
    """Return a shell command that runs source with the current interpreter."""
    script = tmp_path / name
    script.write_text(source, encoding="utf-8")
    return f'"{sys.executable}" "{script}"'


class TestShellExecution:
    """Verify real command execution."""

    def test_echo(self) -> None:
        assert "hello world" in RunCommand().execute(command='echo "hello world"')

    def test_runs_in_workspace(self, tmp_path: Path) -> None:
        command = _python(tmp_path, "import os; print(os.getcwd())")
        assert Path(RunCommand(workspace=tmp_path).execute(command=command)).samefile(tmp_path)

    def test_failure_reports_exit_code_and_stderr(self, tmp_path: Path) -> None:
        command = _python(tmp_path, "import sys; print('missing', file=sys.stderr); sys.exit(3)")
        assert RunCommand().execute(command=command) == "Error: command exited with code 3\nmissing"

    def test_stdout_and_stderr_are_labelled(self, tmp_path: Path) -> None:
        command = _python(tmp_path, "import sys; print('out'); print('err', file=sys.stderr)")
        assert RunCommand().execute(command=command) == "stdout:\nout\n\nstderr:\nerr"

    def test_long_output_is_capped(self, tmp_path: Path) -> None:
        result = RunCommand().execute(command=_python(tmp_path, "print('x\\n' * 30000)"))
        assert "truncated" in result
        assert len(result) < 21_000

    def test_secrets_are_not_inherited(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setenv("DEMO_API_KEY", "secret")
        command = _python(tmp_path, "import os; print(os.environ.get('DEMO_API_KEY'))")
        assert RunCommand().execute(command=command) == "None"

    def test_timeout_stops_the_whole_process_tree(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setattr(shell, "_TIMEOUT_SECONDS", 2, raising=False)
        heartbeat = tmp_path / "heartbeat"
        _python(tmp_path, (
            "import pathlib, time\n"
            "for _ in range(80):\n"
            f"    pathlib.Path({str(heartbeat)!r}).write_text(str(time.time()))\n"
            "    time.sleep(0.1)\n"
        ), "child.py")
        command = _python(tmp_path, (
            "import subprocess, sys\n"
            "print('started', flush=True)\n"
            f"subprocess.run([sys.executable, {str(tmp_path / 'child.py')!r}])\n"
        ))

        started = time.monotonic()
        result = RunCommand().execute(command=command)

        assert result == "Error: command timed out after 2 seconds\nstarted"
        assert time.monotonic() - started < 6
        last_beat = heartbeat.read_text()
        time.sleep(0.5)
        assert heartbeat.read_text() == last_beat

    def test_background_child_does_not_block_the_command(self, tmp_path: Path) -> None:
        sleeper = _python(tmp_path, "import time; time.sleep(6)")
        command = f'start /b "" {sleeper}' if sys.platform == "win32" else f"{sleeper} &"

        started = time.monotonic()
        RunCommand().execute(command=command)

        assert time.monotonic() - started < 4

    def test_utf8_output_is_readable(self, tmp_path: Path) -> None:
        command = _python(tmp_path, "import sys; sys.stdout.buffer.write('轴承 ✓ 正常'.encode('utf-8'))")
        assert RunCommand().execute(command=command) == "轴承 ✓ 正常"

    def test_undecodable_output_is_not_dropped(self, tmp_path: Path) -> None:
        command = _python(tmp_path, r"import sys; sys.stdout.buffer.write(b'before \xff\xfe after')")
        result = RunCommand().execute(command=command)
        assert result.startswith("before ")
        assert result.endswith(" after")

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows console code pages")
    def test_windows_code_page_output_mixed_with_utf8_is_readable(self, tmp_path: Path) -> None:
        try:
            native = "诊断".encode("oem")
        except UnicodeEncodeError:
            pytest.skip("OEM code page cannot represent Chinese")
        command = _python(tmp_path, (
            f"import sys; sys.stdout.buffer.write({native!r} + b'\\n' + '轴承'.encode('utf-8'))"
        ))
        assert RunCommand().execute(command=command) == "诊断\n轴承"

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows environment variables")
    def test_powershell_starts(self) -> None:
        assert RunCommand().execute(command='powershell -NoProfile -Command "Write-Output ok"') == "ok"
        assert os.path.isdir(RunCommand().execute(command="echo %TEMP%"))
