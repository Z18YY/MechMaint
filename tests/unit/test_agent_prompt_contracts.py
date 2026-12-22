from __future__ import annotations

import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from agent.context import ContextBuilder
from agent.skills import SkillsLoader
from agent.subagents import SubagentRegistry
from agent.tools import ToolRegistry
from agent.tools.dispatch import DispatchSubagentTool

REPO_ROOT = Path(__file__).resolve().parents[2]


class FakeMemory:
    def __init__(self, text: str):
        self.text = text
        self.memory_file = Path("memory/MEMORY.local.md")

    def read_memory(self) -> str:
        return self.text


class FakeRunner:
    def __init__(self, captured: dict[str, Any]):
        self.captured = captured

    def step(self, history: list[dict[str, Any]]) -> str:
        self.captured["history"] = history
        return "结论: done\n证据: fake\n风险: none\n建议下一步: none"


def _copy_templates(tmp_path: Path) -> Path:
    target = tmp_path / "templates"
    shutil.copytree(
        REPO_ROOT / "templates",
        target,
        ignore=shutil.ignore_patterns("USER.local.md"),
    )
    return target


def _write_skill(root: Path) -> None:
    skill_dir = root / "audit"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: audit\ndescription: Audit code.\ntags: code,quality\n---\n\n# Audit\n",
        encoding="utf-8",
    )


def test_system_prompt_uses_code_backed_skill_and_subagent_contracts(tmp_path: Path) -> None:
    docs = _copy_templates(tmp_path)
    skills_dir = tmp_path / "skills"
    _write_skill(skills_dir)
    loader = SkillsLoader(skills_dir)
    registry = SubagentRegistry(docs / "subagents", skills_loader=loader)
    builder = ContextBuilder(
        docs,
        loader,
        memory=FakeMemory("记忆-" * 120),
        memory_budget_chars=80,
    )
    builder.set_subagent_registry(registry)

    prompt = builder.build_system_prompt()
    sections = builder.build_sections()

    assert "调用 `load_skill` 工具" in prompt
    assert "read_file 工具读取其 SKILL.md" not in prompt
    assert "由 `SubagentRegistry` 动态注入" in prompt
    assert "field_inspector" in prompt
    assert "researcher.md" not in prompt
    assert "机器可读内容保持原格式" in prompt
    memory_section = next(section for section in sections if section.name == "long_term_memory")
    assert memory_section.budget_chars == 80
    assert "clipped by ContextBuilder" in memory_section.content
    assert next(section for section in sections if section.name == "bootstrap").version


def test_subagent_templates_match_registry_fact_source(tmp_path: Path) -> None:
    docs = _copy_templates(tmp_path)
    registry = SubagentRegistry(docs / "subagents", skills_loader=SkillsLoader(tmp_path / "skills"))
    template_names = {path.stem for path in (docs / "subagents").glob("*.md")}

    assert template_names == set(registry.names())
    assert registry.aliases() == {
        "general": "maintenance_executor",
        "knowledge_researcher": "knowledge_retriever",
        "quality_reviewer": "diagnosis_reviewer",
        "researcher": "knowledge_retriever",
        "xiaohuangmen": "field_inspector",
        "sili_suitang": "signal_analyst",
        "dongchang_tanshi": "knowledge_retriever",
        "shangbao_dianbu": "diagnosis_reviewer",
        "neiguan_yingzao": "maintenance_executor",
    }
    assert registry.get("knowledge_researcher").name == "knowledge_retriever"
    assert registry.get("quality_reviewer").name == "diagnosis_reviewer"


def test_diagnostic_subagent_tool_whitelists_are_domain_scoped(tmp_path: Path) -> None:
    docs = _copy_templates(tmp_path)
    registry = SubagentRegistry(docs / "subagents", skills_loader=SkillsLoader(tmp_path / "skills"))

    assert registry.get("field_inspector").tool_names == ("read_file", "glob", "grep")
    assert registry.get("signal_analyst").tool_names == (
        "load_skill",
        "read_file",
        "glob",
        "grep",
        "mcp_PHM_signal_processing_signal_file_inspect",
        "mcp_PHM_signal_processing_bearing_fault_frequency_lookup",
        "mcp_PHM_signal_processing_time_frequency_features",
        "mcp_PHM_signal_processing_spectrum_analysis",
        "mcp_PHM_signal_processing_envelope_spectrum_analysis",
        "mcp_PHM_signal_processing_fast_kurtogram",
    )
    assert registry.get("knowledge_retriever").tool_names == (
        "knowledge_search",
        "load_skill",
        "read_file",
    )
    assert registry.get("diagnosis_reviewer").tool_names == (
        "knowledge_search",
        "read_file",
        "glob",
        "grep",
    )

    for name in registry.names():
        assert "dispatch_subagent" not in registry.get(name).tool_names


def test_dispatch_subagent_accepts_optional_task_contract_fields(tmp_path: Path) -> None:
    docs = _copy_templates(tmp_path)
    registry = SubagentRegistry(docs / "subagents")
    captured: dict[str, Any] = {}

    def runner_factory(**kwargs: Any) -> FakeRunner:
        captured["factory_task"] = kwargs.get("task")
        return FakeRunner(captured)

    tool = DispatchSubagentTool(
        client=None,
        model="",
        parent_registry=ToolRegistry(),
        subagent_registry=registry,
        runner_factory=runner_factory,
    )

    assert tool.parameters["required"] == ["agent_type", "task"]

    result = tool.execute(
        agent_type="signal_analyst",
        task="阅读核心流程",
        expected_output="模块流程清单",
        evidence_required="文件路径和行号",
        scope_limit="只读, 不改文件",
    )

    assert "结论: done" in result
    task = captured["factory_task"]
    assert "期望产物: 模块流程清单" in task
    assert "证据要求: 文件路径和行号" in task
    assert "范围限制: 只读, 不改文件" in task
    assert "最终回复必须包含" in task
    assert captured["history"][0]["content"] == task


def test_dispatch_only_registers_scoped_read_only_tools(tmp_path: Path) -> None:
    phm = "mcp_PHM_signal_processing_spectrum_analysis"
    phm_writable = "mcp_PHM_signal_processing_fast_kurtogram"
    registered = ToolRegistry()
    for name, read_only in (
        ("read_file", True),
        ("write_file", False),
        ("run_command", False),
        (phm, True),
        (phm_writable, False),
        ("mcp_external_read", True),
    ):
        registered.register(SimpleNamespace(name=name, read_only=read_only))

    captured: dict[str, Any] = {}

    def runner_factory(**kwargs: Any) -> FakeRunner:
        captured["tools"] = kwargs["sub_registry"].names()
        return FakeRunner(captured)

    dispatch = DispatchSubagentTool(
        client=None,
        model="",
        parent_registry=registered,
        subagent_registry=SubagentRegistry(tmp_path),
        runner_factory=runner_factory,
    )
    dispatch.execute(agent_type="maintenance_executor", task="Review a repair")
    assert captured["tools"] == ["read_file"]
    dispatch.execute(agent_type="signal_analyst", task="Inspect a signal")
    assert captured["tools"] == [phm, "read_file"]
