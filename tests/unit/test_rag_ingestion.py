from __future__ import annotations

from pathlib import Path

from agent.rag.ingestion import load_jsonl_knowledge_dir
from agent.rag.keywords import KeywordIndex
from agent.rag.models import RagChunk


def test_load_jsonl_knowledge_dir_reads_current_fixture_files() -> None:
    result = load_jsonl_knowledge_dir(Path("knowledge"))

    assert result.total_records == 854
    assert result.bad_lines == 0
    assert len(result.files) == 7
    assert {item.category for item in result.categories} == {
        "mechanical monitoring basics",
        "sensor and monitoring technology",
        "signal processing and testing",
        "typical fault diagnosis",
        "common calculations",
        "monitoring scheme design",
        "maintenance and overhaul strategy",
    }


def test_keyword_index_finds_exact_fault_terms(tmp_path: Path) -> None:
    chunks = [
        RagChunk(
            content="Outer race bearing damage has BPFO features in envelope spectrum.",
            source="knowledge/bearing.jsonl",
            chunk_id="bearing-1",
            metadata={"title": "Bearing BPFO", "category": "fault"},
        ),
        RagChunk(
            content="Gear mesh frequency GMF sidebands indicate gear modulation.",
            source="knowledge/gear.jsonl",
            chunk_id="gear-1",
            metadata={"title": "Gear GMF", "category": "fault"},
        ),
    ]
    index = KeywordIndex(tmp_path / "keyword_index.json")
    index.rebuild(chunks)

    hits = index.search("BPFO envelope outer race", top_k=3)

    assert hits
    assert hits[0].chunk_id == "bearing-1"
    assert hits[0].score > 0
    assert hits[0].metadata["keyword_score"] == hits[0].score


def test_keyword_index_persists_and_loads(tmp_path: Path) -> None:
    chunk = RagChunk(
        content="Rotor imbalance often produces strong 1X vibration.",
        source="knowledge/fault.jsonl",
        chunk_id="fault-1",
        metadata={"title": "Rotor imbalance"},
    )
    path = tmp_path / "keyword_index.json"
    KeywordIndex(path).rebuild([chunk])

    loaded = KeywordIndex(path)
    hits = loaded.search("1X imbalance", top_k=1)

    assert hits[0].chunk_id == "fault-1"
    assert "imbalance" in hits[0].content
