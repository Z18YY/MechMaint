from __future__ import annotations

from pathlib import Path

from .spec import SubagentSpec

# 工具白名单写在代码里, 不放模板中 —— 安全设置不应被无意修改。
# 模板里只写身份/口吻/职责文案。
_BUILTIN_SPECS: dict[str, dict] = {
    "field_inspector": {
        "description": (
            "现场巡检员。负责数据与工况核对, 适合确认采样率、转速、测点、"
            "单位、工况段、附件可读性与缺失参数。"
        ),
        "tool_names": (
            "read_file", "glob", "grep",
        ),
        "max_turns": 8,
    },
    "signal_analyst": {
        "description": (
            "信号分析员。负责信号特征分析, 适合使用已启用的只读 PHM "
            "工具核查时域、频谱和包络证据。"
        ),
        "tool_names": (
            "load_skill", "read_file", "glob", "grep",
            "mcp_PHM_signal_processing_signal_file_inspect",
            "mcp_PHM_signal_processing_bearing_fault_frequency_lookup",
            "mcp_PHM_signal_processing_time_frequency_features",
            "mcp_PHM_signal_processing_spectrum_analysis",
            "mcp_PHM_signal_processing_envelope_spectrum_analysis",
            "mcp_PHM_signal_processing_fast_kurtogram",
        ),
        "max_turns": 12,
    },
    "knowledge_retriever": {
        "description": (
            "知识检索员。负责 RAG 检索, 适合查找手册、案例、阈值、标准和故障机理。"
        ),
        "tool_names": (
            "knowledge_search", "load_skill", "read_file",
        ),
        "max_turns": 15,
    },
    "diagnosis_reviewer": {
        "description": (
            "诊断核验员。负责检查信号证据、知识证据和诊断结论是否闭合。"
        ),
        "tool_names": (
            "knowledge_search", "read_file", "glob", "grep",
        ),
        "max_turns": 12,
    },
    "maintenance_executor": {
        "description": (
            "维护执行员。负责只读排查，向主 Agent 提供改动和验收建议。"
        ),
        "tool_names": (
            "load_skill", "read_file", "glob", "grep",
        ),
        "max_turns": 20,
    },
}

_ALIASES = {
    # 兼容旧版工程代码和历史 prompt 中的身份名。
    "knowledge_researcher": "knowledge_retriever",
    "quality_reviewer": "diagnosis_reviewer",
    "researcher": "knowledge_retriever",
    "general": "maintenance_executor",
    "xiaohuangmen": "field_inspector",
    "sili_suitang": "signal_analyst",
    "dongchang_tanshi": "knowledge_retriever",
    "shangbao_dianbu": "diagnosis_reviewer",
    "neiguan_yingzao": "maintenance_executor",
}

_DEFAULT_PROMPT = (
    "你是主 Agent 派遣的专业子代理。\n"
    "- 使用工具尽快把分配任务办妥, 最后用一段简短中文向主 Agent 回复。\n"
    "- 最终回复必须包含: 结论、证据、风险、建议下一步。\n"
    "- 只回复结论与关键信息, 不要复述每一步细节。\n"
    "- 你不能再派遣其他子代理, 所有任务自己跑工具完成。"
)


class SubagentRegistry:
    """从 templates/subagents/{name}.md 读取 system prompt, 与代码内置的
    工具白名单 / max_turns 配置合并, 构造 SubagentSpec。

    若提供 skills_loader, 在子代理白名单含 load_skill 时, 把 skills 摘要
    注入到 system prompt 末尾, 让子代理知道有哪些技能可加载。"""

    def __init__(self, templates_dir: Path, skills_loader=None):
        self.templates_dir = Path(templates_dir)
        self._skills_loader = skills_loader
        self._specs: dict[str, SubagentSpec] = {}
        self._load_all()

    def _load_all(self) -> None:
        for name, cfg in _BUILTIN_SPECS.items():
            prompt_file = self.templates_dir / f"{name}.md"
            if prompt_file.exists():
                system_prompt = prompt_file.read_text(encoding="utf-8").strip()
            else:
                system_prompt = _DEFAULT_PROMPT

            if self._skills_loader and "load_skill" in cfg["tool_names"]:
                summary = self._skills_loader.build_skills_summary()
                if summary:
                    system_prompt += (
                        "\n\n## 可加载的技能 (load_skill)\n\n"
                        f"{summary}\n\n"
                        "遇到对应专题时, 先调 load_skill 把技能内容拉进上下文。"
                    )

            self._specs[name] = SubagentSpec(
                name=name,
                description=cfg["description"],
                system_prompt=system_prompt,
                tool_names=tuple(cfg["tool_names"]),
                max_turns=cfg["max_turns"],
            )

    def resolve_name(self, name: str) -> str:
        return _ALIASES.get(name, name)

    def get(self, name: str) -> SubagentSpec | None:
        return self._specs.get(self.resolve_name(name))

    def names(self, *, include_aliases: bool = False) -> list[str]:
        names = set(self._specs.keys())
        if include_aliases:
            names.update(_ALIASES.keys())
        return sorted(names)

    def aliases(self) -> dict[str, str]:
        return dict(_ALIASES)

    def describe(self) -> str:
        """给主 agent 工具的 description 用 —— 列出所有可用 subagent。"""
        lines = [
            f"  - {spec.name}: {spec.description}"
            for spec in self._specs.values()
        ]
        if _ALIASES:
            alias_text = ", ".join(f"{k} -> {v}" for k, v in sorted(_ALIASES.items()))
            lines.append(f"  - 兼容别名: {alias_text}")
        return "\n".join(lines)
