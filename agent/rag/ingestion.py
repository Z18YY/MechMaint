from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import RagChunk

_CATEGORY_KEYS = {
    "机械监测基础知识": "mechanical monitoring basics",
    "传感器与监测技术": "sensor and monitoring technology",
    "信号处理与测试": "signal processing and testing",
    "典型故障诊断": "typical fault diagnosis",
    "常见计算": "common calculations",
    "监测方案设计": "monitoring scheme design",
    "维护检修策略": "maintenance and overhaul strategy",
}


@dataclass(frozen=True)
class KnowledgeFileStat:
    path: str
    name: str
    records: int
    bad_lines: int
    category: str
    category_label: str


@dataclass(frozen=True)
class KnowledgeCategoryStat:
    category: str
    label: str
    records: int
    files: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class KnowledgeLoadResult:
    root: str
    files: list[KnowledgeFileStat]
    categories: list[KnowledgeCategoryStat]
    chunks: list[RagChunk]
    total_records: int
    bad_lines: int


def load_jsonl_knowledge_dir(source_dir: Path, *, file_glob: str = "*.jsonl") -> KnowledgeLoadResult:
    source_dir = Path(source_dir)
    chunks: list[RagChunk] = []
    files: list[KnowledgeFileStat] = []
    category_records: dict[str, int] = {}
    category_labels: dict[str, str] = {}
    category_files: dict[str, list[str]] = {}
    total_records = 0
    total_bad = 0
    for path in sorted(source_dir.glob(file_glob)):
        if not path.is_file():
            continue
        records = 0
        bad_lines = 0
        first_label = ""
        with path.open("r", encoding="utf-8") as handle:
            for line_no, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    bad_lines += 1
                    continue
                if not isinstance(item, dict):
                    bad_lines += 1
                    continue
                chunk = chunk_from_record(item, path=path, line_no=line_no)
                chunks.append(chunk)
                records += 1
                label = str(item.get("category") or path.stem)
                first_label = first_label or label
                key = _category_key(label)
                category_records[key] = category_records.get(key, 0) + 1
                category_labels[key] = label
                category_files.setdefault(key, [])
                if path.name not in category_files[key]:
                    category_files[key].append(path.name)
        label = first_label or path.stem
        key = _category_key(label)
        files.append(KnowledgeFileStat(
            path=str(path),
            name=path.name,
            records=records,
            bad_lines=bad_lines,
            category=key,
            category_label=label,
        ))
        total_records += records
        total_bad += bad_lines
    categories = [
        KnowledgeCategoryStat(
            category=key,
            label=category_labels.get(key, key),
            records=category_records[key],
            files=sorted(category_files.get(key, [])),
        )
        for key in sorted(category_records)
    ]
    return KnowledgeLoadResult(
        root=str(source_dir),
        files=files,
        categories=categories,
        chunks=chunks,
        total_records=total_records,
        bad_lines=total_bad,
    )


def chunk_from_record(item: dict[str, Any], *, path: Path, line_no: int) -> RagChunk:
    content = str(item.get("content") or "").strip()
    title = str(item.get("title") or "").strip()
    doc_id = str(item.get("doc_id") or "").strip() or _fallback_doc_id(path, line_no, content)
    label = str(item.get("category") or path.stem)
    metadata = {
        "doc_id": doc_id,
        "knowledge_id": item.get("knowledge_id"),
        "category": label,
        "category_key": _category_key(label),
        "title": title,
        "source_file": item.get("source_file") or path.name,
        "original_id": item.get("original_id"),
        "line_no": line_no,
        "content_hash": hashlib.sha256(content.encode("utf-8")).hexdigest()[:16],
    }
    return RagChunk(
        content=content,
        source=str(path),
        chunk_id=doc_id,
        metadata=metadata,
    )


def _category_key(label: str) -> str:
    return _CATEGORY_KEYS.get(label, label)


def _fallback_doc_id(path: Path, line_no: int, content: str) -> str:
    digest = hashlib.sha256(f"{path}:{line_no}:{content}".encode()).hexdigest()[:16]
    return f"{path.stem}-{line_no}-{digest}"
