from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent.rag import HashEmbeddingProvider, InMemoryRagAdapter, RagService, load_rag_config
from agent.rag.keywords import KeywordIndex
from agent.runner import _summarize_tool_result
from agent.tools.rag import KnowledgeSearchTool


def test_rag_config_defaults_to_safe_lancedb_path(tmp_path: Path) -> None:
    config = load_rag_config(tmp_path)

    assert config.backend == "lancedb"
    assert config.db_path == tmp_path / "memory" / "rag" / "lancedb"
    assert config.table == "knowledge_chunks"
    assert config.top_k > 0
    assert not config.errors


def test_rag_config_rejects_path_outside_workspace(tmp_path: Path) -> None:
    (tmp_path / "rag_config.json").write_text(
        json.dumps({"backend": "lancedb", "db_path": "../outside"}),
        encoding="utf-8",
    )

    config = load_rag_config(tmp_path)

    assert config.errors
    assert "outside workspace" in config.errors[0]
    assert config.db_path == tmp_path / "memory" / "rag" / "lancedb"


def test_rag_config_corrupt_file_is_backed_up_and_does_not_raise(tmp_path: Path) -> None:
    path = tmp_path / "rag_config.json"
    path.write_text("{bad json", encoding="utf-8")

    config = load_rag_config(tmp_path)

    backups = list(tmp_path.glob("rag_config.json.corrupt-*"))
    assert config.errors
    assert backups
    assert backups[0].read_text(encoding="utf-8") == "{bad json"


def test_knowledge_search_reports_uninitialized_store(tmp_path: Path) -> None:
    service = RagService(
        tmp_path,
        adapter=InMemoryRagAdapter(),
        embedder=HashEmbeddingProvider(dimension=32),
    )
    tool = KnowledgeSearchTool(service)

    payload = json.loads(tool.execute(query="bearing fault"))

    assert payload["ok"] is False
    assert payload["hits"] == []
    assert "未初始化" in payload["message"]


def test_ingest_markdown_and_search_returns_sourced_chunks(tmp_path: Path) -> None:
    source = tmp_path / "bearing.md"
    source.write_text(
        "# Bearing fault\n\n"
        "Outer race defects often produce BPFO-related vibration features. "
        "Envelope spectrum sidebands may help separate bearing faults from imbalance.",
        encoding="utf-8",
    )
    service = RagService(
        tmp_path,
        adapter=InMemoryRagAdapter(),
        embedder=HashEmbeddingProvider(dimension=32),
    )

    ingested = service.ingest_path(source, tags=["bearing", "case"])
    result = service.search("BPFO outer race envelope", top_k=3)

    assert ingested.chunks_added >= 1
    assert result.ok is True
    assert result.hits
    hit = result.hits[0]
    assert "BPFO" in hit.content
    assert hit.source.endswith("bearing.md")
    assert hit.chunk_id
    assert isinstance(hit.score, float)
    assert hit.metadata["tags"] == ["bearing", "case"]


def test_knowledge_search_tool_returns_json_with_source_score_and_metadata(tmp_path: Path) -> None:
    source = tmp_path / "manual.txt"
    source.write_text("Gear mesh frequency sidebands indicate modulation around GMF.", encoding="utf-8")
    service = RagService(
        tmp_path,
        adapter=InMemoryRagAdapter(),
        embedder=HashEmbeddingProvider(dimension=32),
    )
    service.ingest_path(source, tags=["gearbox"])
    tool = KnowledgeSearchTool(service)

    payload = json.loads(tool.execute(query="GMF sidebands", top_k=1))

    assert payload["ok"] is True
    assert payload["hits"][0]["source"].endswith("manual.txt")
    assert "chunk_id" in payload["hits"][0]
    assert "score" in payload["hits"][0]
    assert payload["hits"][0]["metadata"]["tags"] == ["gearbox"]


def test_knowledge_search_tool_validates_top_k(tmp_path: Path) -> None:
    tool = KnowledgeSearchTool(RagService(tmp_path, adapter=InMemoryRagAdapter()))

    with pytest.raises(ValueError, match="top_k"):
        tool.validate_params(tool.cast_params({"query": "x", "top_k": 0}))


def test_hybrid_search_merges_keyword_and_semantic_scores(tmp_path: Path) -> None:
    source = tmp_path / "fault.jsonl"
    source.write_text(
        "Rotor imbalance phase evidence often appears around 1X vibration.",
        encoding="utf-8",
    )
    service = RagService(
        tmp_path,
        adapter=InMemoryRagAdapter(),
        embedder=HashEmbeddingProvider(dimension=32),
        keyword_index=KeywordIndex(tmp_path / "keyword_index.json"),
    )
    service.ingest_path(source, tags=["fault"])

    result = service.search("1X phase imbalance", top_k=3)

    assert result.ok is True
    hit = result.hits[0]
    assert hit.metadata["retrieval_mode"] == "hybrid"
    assert "semantic_score" in hit.metadata
    assert "keyword_score" in hit.metadata
    assert "hybrid_score" in hit.metadata


def test_hybrid_search_falls_back_to_keyword_when_semantic_unavailable(tmp_path: Path) -> None:
    source = tmp_path / "gear.txt"
    source.write_text("Gear mesh frequency GMF sidebands indicate modulation.", encoding="utf-8")
    service = RagService(
        tmp_path,
        adapter=InMemoryRagAdapter(),
        embedder=None,
        keyword_index=KeywordIndex(tmp_path / "keyword_index.json"),
        semantic_enabled=False,
    )
    service.ingest_path(source, tags=["gear"])

    result = service.search("GMF sidebands", top_k=2)

    assert result.ok is True
    assert "semantic retrieval disabled" in result.message
    assert result.hits[0].metadata["retrieval_mode"] == "keyword"


def test_knowledge_search_summary_reports_hit_count(tmp_path: Path) -> None:
    payload = {
        "ok": True,
        "message": "hybrid search returned 2 knowledge chunks.",
        "hits": [
            {"metadata": {"title": "Bearing BPFO", "category": "fault"}},
            {"metadata": {"title": "Envelope spectrum", "category": "signal"}},
        ],
    }

    summary = _summarize_tool_result(json.dumps(payload), tool_name="knowledge_search")

    assert summary.startswith("知识库混合检索完成：命中 2 条相关知识")
    assert "Bearing BPFO" in summary


def test_knowledge_search_summary_reports_no_hits() -> None:
    payload = {"ok": False, "message": "no hits", "hits": []}

    summary = _summarize_tool_result(json.dumps(payload), tool_name="knowledge_search")

    assert summary == "知识库混合检索完成：未命中相关知识"
