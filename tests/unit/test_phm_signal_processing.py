from __future__ import annotations

import asyncio
import json
import math
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

from agent.mcp import connection as mcp_connection
from agent.mcp.adapter import MCPToolAdapter
from agent.mcp.client import MCPClient
from agent.mcp.config import ServerConfig
from agent.mcp.connection import StdioConnection
from agent.mcp_servers.PHM_signal_processing import core
from agent.mcp_servers.PHM_signal_processing.server import mcp
from agent.tools.registry import ToolRegistry


def _write_csv(path: Path, signal: np.ndarray) -> None:
    lines = ["vibration"] + [f"{float(value):.10f}" for value in signal]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_time_frequency_features_returns_requested_metrics_and_artifacts(tmp_path: Path) -> None:
    sample_rate = 1024.0
    signal = np.array([0.0, 1.0, -1.0, 2.0, -2.0, 0.5, -0.5, 0.0], dtype=float)
    path = tmp_path / "feature.csv"
    _write_csv(path, signal)

    payload = json.loads(
        core.time_frequency_features(
            path=str(path),
            sample_rate_hz=sample_rate,
            workspace_root=str(tmp_path),
        )
    )

    assert payload["ok"] is True
    features = payload["features"]
    assert math.isclose(features["rms"], float(np.sqrt(np.mean(signal**2))), rel_tol=1e-9)
    assert math.isclose(features["peak_to_peak"], 4.0, rel_tol=1e-9)
    assert "variance" in features
    assert "skewness" in features
    assert "kurtosis" in features
    assert "clearance_factor" in features
    assert "shape_factor" in features
    assert "impulse_factor" in features
    assert "spectral_entropy" in features
    assert "spectral_centroid_hz" in features
    assert payload["artifacts"][0]["path"].endswith(".png")
    assert (tmp_path / payload["artifacts"][0]["path"]).exists()


def test_spectrum_analysis_detects_sine_peak(tmp_path: Path) -> None:
    sample_rate = 1024.0
    t = np.arange(0, 2.0, 1.0 / sample_rate)
    signal = np.sin(2.0 * np.pi * 50.0 * t)
    path = tmp_path / "sine.npy"
    np.save(path, signal)

    payload = json.loads(
        core.spectrum_analysis(
            path=str(path),
            sample_rate_hz=sample_rate,
            top_n_peaks=5,
            rpm=1500.0,
            workspace_root=str(tmp_path),
        )
    )

    assert payload["ok"] is True
    assert payload["peaks"]
    assert abs(payload["peaks"][0]["frequency_hz"] - 50.0) <= payload["frequency_resolution_hz"]
    assert payload["artifacts"][0]["path"].endswith(".png")
    assert (tmp_path / payload["artifacts"][0]["path"]).exists()


def test_envelope_spectrum_analysis_detects_modulation_frequency(tmp_path: Path) -> None:
    sample_rate = 2048.0
    t = np.arange(0, 4.0, 1.0 / sample_rate)
    carrier = np.cos(2.0 * np.pi * 220.0 * t)
    signal = (1.0 + 0.35 * np.cos(2.0 * np.pi * 35.0 * t)) * carrier
    path = tmp_path / "modulated.csv"
    _write_csv(path, signal)

    payload = json.loads(
        core.envelope_spectrum_analysis(
            path=str(path),
            sample_rate_hz=sample_rate,
            top_n_peaks=8,
            workspace_root=str(tmp_path),
        )
    )

    peak_freqs = [peak["frequency_hz"] for peak in payload["peaks"][:5]]
    assert payload["ok"] is True
    assert any(abs(freq - 35.0) <= payload["frequency_resolution_hz"] * 2 for freq in peak_freqs)
    assert payload["artifacts"][0]["path"].endswith(".png")


def test_fast_kurtogram_returns_band_and_kurtogram_artifact(tmp_path: Path) -> None:
    sample_rate = 4096.0
    rng = np.random.default_rng(0)
    t = np.arange(0, 2.0, 1.0 / sample_rate)
    signal = 0.03 * rng.normal(size=t.size)
    signal += np.sin(2.0 * np.pi * 900.0 * t) * (np.sin(2.0 * np.pi * 40.0 * t) > 0.96)
    path = tmp_path / "impulse.npy"
    np.save(path, signal)

    payload = json.loads(
        core.fast_kurtogram(path=str(path), sample_rate_hz=sample_rate, workspace_root=str(tmp_path))
    )

    assert payload["ok"] is True
    band = payload["band"]
    assert band["low_hz"] >= 0.0
    assert band["high_hz"] <= sample_rate / 2.0
    assert band["high_hz"] > band["low_hz"]
    assert band["kurtosis"] > 0.0
    assert payload["artifacts"][0]["path"].endswith(".png")
    assert (tmp_path / payload["artifacts"][0]["path"]).exists()


def test_missing_samples_do_not_shift_spectrum_frequency(tmp_path: Path) -> None:
    signal = np.sin(2.0 * np.pi * 100.0 * np.arange(1000) / 1000.0)
    signal[2::4] = np.nan
    np.save(tmp_path / "gaps.npy", signal)

    payload = json.loads(
        core.spectrum_analysis(path="gaps.npy", sample_rate_hz=1000.0, plot=False, workspace_root=str(tmp_path))
    )

    assert abs(payload["peaks"][0]["frequency_hz"] - 100.0) <= payload["frequency_resolution_hz"]
    assert any("25.0%" in warning for warning in payload["warnings"])


def test_segment_selection_is_not_shifted_by_earlier_missing_samples(tmp_path: Path) -> None:
    ramp = np.arange(20, dtype=float)
    ramp[3:5] = np.nan
    np.save(tmp_path / "ramp.npy", ramp)

    signal = core.load_signal(
        path="ramp.npy", sample_rate_hz=10.0, start_s=1.0, duration_s=0.5, workspace_root=str(tmp_path),
    )

    assert signal.values.tolist() == [10.0, 11.0, 12.0, 13.0, 14.0]
    assert signal.warnings == []


def test_missing_samples_at_the_edges_are_trimmed_not_invented(tmp_path: Path) -> None:
    np.save(tmp_path / "padded.npy", np.array([np.nan] * 2 + [1.0, 2.0, np.nan, 4.0, 5.0] + [np.nan] * 13))

    signal = core.load_signal(path="padded.npy", sample_rate_hz=10.0, workspace_root=str(tmp_path))

    assert signal.values.tolist() == [1.0, 2.0, 3.0, 4.0, 5.0]
    assert signal.start_s == 0.2
    assert signal.duration_s == 0.5


def test_wav_input_uses_file_sample_rate(tmp_path: Path) -> None:
    sample_rate = 8000
    t = np.arange(0, 0.1, 1.0 / sample_rate)
    signal = (0.5 * np.sin(2.0 * np.pi * 100.0 * t) * 32767).astype("<i2")
    path = tmp_path / "tone.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(signal.tobytes())

    payload = json.loads(core.spectrum_analysis(path=str(path), top_n_peaks=3, workspace_root=str(tmp_path)))

    assert payload["ok"] is True
    assert payload["input"]["sample_rate_hz"] == float(sample_rate)


def test_signal_file_inspect_returns_metadata_and_quality_warnings(tmp_path: Path) -> None:
    path = tmp_path / "inspect.csv"
    path.write_text("a,b\n0.0,1.0\n1.0,2.0\nnan,3.0\n32767,4.0\n", encoding="utf-8")

    payload = json.loads(
        core.signal_file_inspect(
            path=str(path),
            sample_rate_hz=2.0,
            channel="a",
            workspace_root=str(tmp_path),
        )
    )

    assert payload["ok"] is True
    assert payload["file"]["format"] == "csv"
    assert payload["channels"][0]["name"] == "a"
    assert payload["selected_channel"]["name"] == "a"
    assert payload["quality"]["missing_or_nonfinite_samples"] == 1
    assert payload["quality"]["finite_samples"] == 3
    assert math.isclose(payload["file"]["duration_s"], 2.0)
    assert any("non-finite" in warning for warning in payload["warnings"])


def test_bearing_fault_frequency_lookup_computes_orders_from_reference(tmp_path: Path) -> None:
    reference = tmp_path / "bearings.jsonl"
    reference.write_text(
        json.dumps({
            "bearing_model": "6205",
            "manufacturer": "generic",
            "orders": {"bpfo": 3.5, "bpfi": 5.5, "bsf": 2.2, "ftf": 0.4},
            "source": "unit-test",
        }) + "\n",
        encoding="utf-8",
    )

    payload = json.loads(
        core.bearing_fault_frequency_lookup(
            bearing_model="6205",
            rpm=1800.0,
            reference_paths=[str(reference)],
            workspace_root=str(tmp_path),
        )
    )

    assert payload["ok"] is True
    assert payload["found"] is True
    assert payload["bearing_model"] == "6205"
    assert payload["rotational_frequency_hz"] == 30.0
    assert payload["orders"]["bpfo"] == 3.5
    assert payload["frequencies_hz"]["bpfo"] == 105.0
    assert payload["source"]["path"] == "bearings.jsonl"


def test_bearing_fault_frequency_lookup_discovers_skill_reference_jsonl(tmp_path: Path) -> None:
    ref_dir = tmp_path / "skills" / "mechdiag-bearing-diagnosis" / "references"
    ref_dir.mkdir(parents=True)
    example = ref_dir / "bearings.example.jsonl"
    example.write_text(
        json.dumps({
            "bearing_model": "SKF6306",
            "aliases": ["6306"],
            "manufacturer": "generic",
            "orders": {"bpfo": 3.054, "bpfi": 4.946, "bsf": 1.996, "ftf": 0.382},
            "source": "unit-test",
        }) + "\n",
        encoding="utf-8",
    )

    payload = json.loads(
        core.bearing_fault_frequency_lookup(
            bearing_model="6306",
            rpm=1000.0,
            workspace_root=str(tmp_path),
        )
    )

    assert payload["ok"] is True
    assert payload["found"] is True
    assert payload["bearing_model"] == "SKF6306"
    assert "bearings.example.jsonl" in payload["source"]["path"]
    assert math.isclose(payload["frequencies_hz"]["bpfo"], 50.9, rel_tol=1e-3)


def test_spectrum_analysis_auto_resolves_bearing_reference(tmp_path: Path) -> None:
    ref_dir = tmp_path / "skills" / "mechdiag-bearing-diagnosis" / "references"
    ref_dir.mkdir(parents=True)
    (ref_dir / "bearings.jsonl").write_text(
        json.dumps({
            "bearing_model": "6205",
            "orders": {"bpfo": 3.5, "bpfi": 5.5, "bsf": 2.2, "ftf": 0.4},
            "source": "unit-test",
        }) + "\n",
        encoding="utf-8",
    )
    path = tmp_path / "signal.csv"
    path.write_text("v\n" + "\n".join("0.1" for _ in range(256)), encoding="utf-8")

    payload = json.loads(
        core.spectrum_analysis(
            path=str(path),
            sample_rate_hz=256.0,
            bearing_model="6205",
            rpm=1800.0,
            plot=False,
            workspace_root=str(tmp_path),
        )
    )

    assert payload["ok"] is True
    assert payload["bearing_reference_lookup"]["found"] is True
    assert payload["bearing_fault_frequencies_hz"]["bpfo"] == 105.0


def test_bearing_fault_frequency_lookup_returns_not_found_without_guessing(tmp_path: Path) -> None:
    payload = json.loads(
        core.bearing_fault_frequency_lookup(
            bearing_model="UNKNOWN",
            rpm=1800.0,
            workspace_root=str(tmp_path),
        )
    )

    assert payload["ok"] is True
    assert payload["found"] is False
    assert payload["frequencies_hz"] == {}
    assert "RAG" in payload["message"]


def test_mcp_server_registers_six_signal_tools() -> None:
    tools = asyncio.run(mcp.list_tools())
    tool_names = {tool.name for tool in tools}

    assert tool_names == {
        "signal_file_inspect",
        "bearing_fault_frequency_lookup",
        "time_frequency_features",
        "spectrum_analysis",
        "envelope_spectrum_analysis",
        "fast_kurtogram",
    }


def test_stdio_mcp_connection_lists_signal_tools() -> None:
    async def _list_tool_names() -> set[str]:
        connection = StdioConnection(
            "PHM_signal_processing",
            ServerConfig(
                name="PHM_signal_processing",
                transport="stdio",
                enabled=True,
                command=sys.executable,
                args=("-m", "agent.mcp_servers.PHM_signal_processing.server"),
            ),
        )
        connected = await connection.connect()
        assert connected is True
        try:
            tools = await connection.list_tools()
        finally:
            await connection.disconnect()
        return {tool["name"] for tool in tools}

    assert asyncio.run(_list_tool_names()) == {
        "signal_file_inspect",
        "bearing_fault_frequency_lookup",
        "time_frequency_features",
        "spectrum_analysis",
        "envelope_spectrum_analysis",
        "fast_kurtogram",
    }


def test_mcp_client_wraps_signal_tools_with_expected_prefix(tmp_path: Path) -> None:
    config = {
        "servers": {
            "PHM_signal_processing": {
                "transport": "stdio",
                "command": sys.executable,
                "args": ["-m", "agent.mcp_servers.PHM_signal_processing.server"],
                "enabled": True,
                "tool_overrides": {
                    "signal_file_inspect": {"read_only": True},
                    "bearing_fault_frequency_lookup": {"read_only": True},
                    "time_frequency_features": {"read_only": True},
                    "spectrum_analysis": {"read_only": True},
                    "envelope_spectrum_analysis": {"read_only": True},
                    "fast_kurtogram": {"read_only": True},
                },
            }
        }
    }
    (tmp_path / "mcp_config.json").write_text(json.dumps(config), encoding="utf-8")

    async def _load_tools() -> dict[str, bool]:
        client = MCPClient(tmp_path)
        await client.initialize()
        try:
            return {tool.name: tool.read_only for tool in client.get_tools()}
        finally:
            await client.close()

    tool_read_only = asyncio.run(_load_tools())

    assert tool_read_only == {
        "mcp_PHM_signal_processing_signal_file_inspect": True,
        "mcp_PHM_signal_processing_bearing_fault_frequency_lookup": True,
        "mcp_PHM_signal_processing_time_frequency_features": True,
        "mcp_PHM_signal_processing_spectrum_analysis": True,
        "mcp_PHM_signal_processing_envelope_spectrum_analysis": True,
        "mcp_PHM_signal_processing_fast_kurtogram": True,
    }


def test_stdio_phm_executes_from_registry_worker_without_writing_plots(tmp_path: Path) -> None:
    fs = 1024
    np.save(tmp_path / "signal.npy", np.sin(2 * np.pi * 64 * np.arange(fs) / fs))
    root = Path(__file__).resolve().parents[2]

    async def exercise() -> None:
        connection = StdioConnection(
            "PHM_signal_processing",
            ServerConfig(
                name="PHM_signal_processing", transport="stdio", enabled=True,
                command=sys.executable,
                args=("-B", "-m", "agent.mcp_servers.PHM_signal_processing.server"),
                env={"PYTHONPATH": str(root)},
            ),
            cwd=tmp_path,
        )
        assert await connection.connect()
        try:
            definition = next(tool for tool in await connection.list_tools() if tool["name"] == "spectrum_analysis")
            tool = MCPToolAdapter(
                "PHM_signal_processing", definition["name"], definition["description"],
                definition["inputSchema"], connection, read_only=True,
            )
            assert "plot" not in tool.parameters["properties"]
            registry = ToolRegistry()
            registry.register(tool)
            result = await asyncio.wait_for(asyncio.to_thread(
                registry.execute, tool.name, {"path": "signal.npy", "sample_rate_hz": fs, "plot": True},
            ), 10)
            payload = json.loads(result)
            assert payload["peaks"][0]["frequency_hz"] == 64.0
            assert payload["artifacts"] == []
            async_result = await registry.execute_async(tool.name, {"path": "signal.npy", "sample_rate_hz": fs})
            assert json.loads(async_result) == payload
            assert not (tmp_path / "memory").exists()
        finally:
            await asyncio.create_task(connection.disconnect())
        assert not connection.connected

    asyncio.run(exercise())


def test_stdio_mcp_times_out_and_disconnects_with_pending_request(tmp_path: Path, monkeypatch) -> None:
    script = tmp_path / "slow_server.py"
    script.write_text(
        "import asyncio\n"
        "from mcp.server.fastmcp import FastMCP\n"
        "mcp = FastMCP('slow')\n"
        "@mcp.tool()\n"
        "async def delayed() -> str:\n"
        "    await asyncio.sleep(60)\n"
        "    return 'done'\n"
        "mcp.run()\n",
        encoding="utf-8",
    )

    async def exercise() -> None:
        connection = StdioConnection(
            "slow", ServerConfig(
                name="slow", transport="stdio", enabled=True,
                command=sys.executable, args=("-B", str(script)),
            ),
        )
        assert await connection.connect()
        try:
            monkeypatch.setattr(mcp_connection, "REQUEST_TIMEOUT_SECONDS", 0.2)
            with pytest.raises(TimeoutError, match="timed out"):
                await connection.call_tool("delayed", {})

            monkeypatch.setattr(mcp_connection, "REQUEST_TIMEOUT_SECONDS", 5)
            pending = asyncio.create_task(connection.call_tool("delayed", {}))
            await asyncio.sleep(0.05)
            await connection.disconnect()
            with pytest.raises(RuntimeError, match="is closing"):
                await pending
        finally:
            await connection.disconnect()

    asyncio.run(exercise())
