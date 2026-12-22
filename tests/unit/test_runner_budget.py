from __future__ import annotations

import asyncio

import pytest

from agent.providers.base import LLMProvider, LLMResponse, ToolCallRequest
from agent.runner import AgentRunner
from agent.tools import Tool, ToolRegistry


class ScriptedProvider(LLMProvider):
    def __init__(self, *responses: LLMResponse | None):
        super().__init__(default_model="fake")
        self.responses = iter(responses)
        self.requests: list[dict] = []

    async def chat(self, **kwargs) -> LLMResponse:
        self.requests.append(kwargs)
        response = next(self.responses)
        if response is None:
            await asyncio.sleep(10)
            raise AssertionError("runner did not cancel the request")
        return response


class EvidenceTool(Tool):
    name = "collect_evidence"
    description = "Collect diagnostic evidence"
    parameters = {"type": "object", "properties": {}}
    read_only = True

    def __init__(self):
        self.calls = 0

    def execute(self, **kwargs) -> str:
        self.calls += 1
        return "observed 24 Hz"


def _tool_call(call_id: str) -> LLMResponse:
    return LLMResponse(
        content=None,
        tool_calls=[ToolCallRequest(call_id, "collect_evidence", {})],
        finish_reason="tool_calls",
    )


@pytest.mark.anyio
async def test_last_round_synthesizes_without_tools_and_preserves_requested_json() -> None:
    reply = '{"answer":"01","brief":"observed 24 Hz"}'
    provider = ScriptedProvider(_tool_call("one"), _tool_call("two"), LLMResponse(reply))
    registry = ToolRegistry()
    tool = EvidenceTool()
    registry.register(tool)
    runner = AgentRunner(provider, "fake", registry, "", max_turns=3)
    history = [{"role": "user", "content": "请按 JSON 作答"}]

    assert await runner.step_async(history) == reply
    assert len(provider.requests) == 3
    assert provider.requests[0]["tools"] and provider.requests[1]["tools"]
    final_request = provider.requests[-1]
    assert final_request["tools"] is None
    assert "工具已停用" in final_request["messages"][0]["content"]
    assert [item["content"] for item in final_request["messages"] if item["role"] == "tool"] == [
        "observed 24 Hz", "observed 24 Hz",
    ]
    assert tool.calls == 2
    assert history[-1]["content"] == reply


@pytest.mark.anyio
async def test_work_deadline_cancels_model_wait_and_leaves_time_for_synthesis() -> None:
    provider = ScriptedProvider(None, LLMResponse("根据现有材料作答"))
    runner = AgentRunner(provider, "fake", ToolRegistry(), "", turn_timeout_seconds=0.3)
    history = [{"role": "user", "content": "分析材料"}]

    assert await asyncio.wait_for(runner.step_async(history), timeout=1) == "根据现有材料作答"
    assert len(provider.requests) == 2
    assert provider.requests[-1]["tools"] is None
    assert "模型等待达到分析时限" in provider.requests[-1]["messages"][0]["content"]


@pytest.mark.anyio
async def test_tool_deadline_preserves_completed_results_for_synthesis(monkeypatch) -> None:
    calls = [_tool_call("first").tool_calls[0], _tool_call("slow").tool_calls[0]]
    provider = ScriptedProvider(
        LLMResponse(content=None, tool_calls=calls, finish_reason="tool_calls"),
        LLMResponse("根据已完成的工具结果作答"),
    )
    registry = ToolRegistry()
    registry.register(EvidenceTool())
    runner = AgentRunner(provider, "fake", registry, "", turn_timeout_seconds=0.3)
    history = [{"role": "user", "content": "请分析"}]

    async def collect(call, *args, **kwargs) -> str:
        if call.id == "slow":
            await asyncio.Event().wait()
        return "observed 24 Hz"

    monkeypatch.setattr(runner, "_run_tool", collect)
    assert await asyncio.wait_for(runner.step_async(history), timeout=1) == "根据已完成的工具结果作答"
    assert len(provider.requests) == 2 and provider.requests[-1]["tools"] is None
    evidence = [message for message in provider.requests[-1]["messages"] if message["role"] == "tool"]
    assert [message["tool_call_id"] for message in evidence] == ["first", "slow"]
    assert evidence[0]["content"] == "observed 24 Hz"
    assert "执行结果未确认" in evidence[1]["content"]


@pytest.mark.anyio
async def test_synthesis_cannot_execute_tools_and_streams_incomplete_outcome() -> None:
    provider = ScriptedProvider(_tool_call("one"), _tool_call("rejected"))
    registry = ToolRegistry()
    tool = EvidenceTool()
    registry.register(tool)
    runner = AgentRunner(provider, "fake", registry, "", max_turns=2)
    history = [{"role": "user", "content": "请分析"}]
    events: list[dict] = []

    async def emit(event: dict) -> None:
        events.append(event)

    reply = await runner.step_stream(history, emit)

    assert "本轮未完成" in reply
    assert "重试" in reply
    assert tool.calls == 1
    assert [message["tool_call_id"] for message in history if message["role"] == "tool"] == ["one"]
    assert events[-2:] == [
        {"event": "message_delta", "delta": reply},
        {"event": "assistant_done", "content": reply},
    ]


@pytest.mark.anyio
async def test_external_cancellation_pairs_interrupted_tool_without_finishing(monkeypatch) -> None:
    provider = ScriptedProvider(_tool_call("one"))
    runner = AgentRunner(provider, "fake", ToolRegistry(), "")
    history = [{"role": "user", "content": "请分析"}]
    events: list[dict] = []
    entered = asyncio.Event()

    async def blocked(*args, **kwargs) -> str:
        entered.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    async def emit(event: dict) -> None:
        events.append(event)

    monkeypatch.setattr(runner, "_run_tool", blocked)
    task = asyncio.create_task(runner.step_stream(history, emit))
    await asyncio.wait_for(entered.wait(), timeout=1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert history[-1]["role"] == "tool"
    assert history[-1]["tool_call_id"] == "one"
    assert "interrupted" in history[-1]["content"]
    assert not any(event["event"] == "assistant_done" for event in events)
