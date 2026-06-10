from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RagConfig:
    backend: str
    db_path: Path
    table: str
    embedding_provider: str
    embedding_model: str
    embedding_dimension: int
    embedding_api_base: str
    embedding_batch_size: int
    top_k: int
    score_threshold: float
    retrieval_mode: str
    semantic_weight: float
    keyword_weight: float
    chunk_size: int
    chunk_overlap: int
    source_dir: Path
    file_glob: str
    keyword_index_path: Path
    errors: tuple[str, ...] = ()


@dataclass(frozen=True)
class RagChunk:
    content: str
    source: str
    chunk_id: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RagSearchHit:
    content: str
    source: str
    chunk_id: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "source": self.source,
            "chunk_id": self.chunk_id,
            "score": self.score,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class RagSearchResult:
    ok: bool
    message: str
    hits: list[RagSearchHit] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "message": self.message,
            "hits": [hit.to_dict() for hit in self.hits],
        }


@dataclass(frozen=True)
class RagIngestResult:
    source: str
    chunks_added: int
    records_read: int = 0
    files_read: int = 0
    bad_lines: int = 0
    semantic_enabled: bool = False
    keyword_indexed: int = 0
