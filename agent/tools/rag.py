from __future__ import annotations

import json
from typing import Any

from .base import Tool, tool_parameters


@tool_parameters({
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": "检索问题，聚焦设备、部件、故障模式、阈值或标准依据",
            "minLength": 1,
        },
        "top_k": {
            "type": "integer",
            "description": "最多返回片段数，默认使用 rag_config.json 中的 top_k",
            "minimum": 1,
            "maximum": 20,
        },
        "filters": {
            "type": ["object", "null"],
            "description": "可选 metadata 精确过滤条件",
        },
        "source_scope": {
            "type": ["string", "null"],
            "description": "可选来源范围过滤，如文档名、目录片段或案例编号",
        },
    },
    "required": ["query"],
})
class KnowledgeSearchTool(Tool):
    name = "knowledge_search"
    description = (
        "从本地 RAG 知识库检索机械设备手册、故障案例、阈值、标准和故障机理。"
        "返回片段文本、来源、chunk_id、score 和 metadata；未命中时会明确说明。"
    )
    read_only = True

    def __init__(self, rag_service):
        self._rag = rag_service

    def execute(
        self,
        query: str,
        top_k: int | None = None,
        filters: dict[str, Any] | None = None,
        source_scope: str | None = None,
        **kwargs: Any,
    ) -> str:
        result = self._rag.search(
            query,
            top_k=top_k,
            filters=filters,
            source_scope=source_scope,
        )
        return json.dumps(result.to_dict(), ensure_ascii=False, indent=2)
