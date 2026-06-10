from __future__ import annotations

import json
import math
from abc import ABC, abstractmethod
from typing import Any

from .models import RagChunk, RagConfig, RagSearchHit


class RagAdapter(ABC):
    @abstractmethod
    def add_chunks(self, chunks: list[RagChunk], vectors: list[list[float]]) -> int: ...

    @abstractmethod
    def search(
        self,
        vector: list[float],
        *,
        top_k: int,
        filters: dict[str, Any] | None = None,
        source_scope: str | None = None,
    ) -> list[RagSearchHit]: ...

    @abstractmethod
    def is_ready(self) -> bool: ...

    def readiness_error(self) -> str | None:
        return None

    def reset(self) -> None:
        return None


class InMemoryRagAdapter(RagAdapter):
    def __init__(self) -> None:
        self._rows: list[tuple[RagChunk, list[float]]] = []

    def add_chunks(self, chunks: list[RagChunk], vectors: list[list[float]]) -> int:
        for chunk, vector in zip(chunks, vectors, strict=True):
            self._rows.append((chunk, vector))
        return len(chunks)

    def search(
        self,
        vector: list[float],
        *,
        top_k: int,
        filters: dict[str, Any] | None = None,
        source_scope: str | None = None,
    ) -> list[RagSearchHit]:
        scored: list[RagSearchHit] = []
        for chunk, stored in self._rows:
            if not _matches(chunk, filters=filters, source_scope=source_scope):
                continue
            scored.append(RagSearchHit(
                content=chunk.content,
                source=chunk.source,
                chunk_id=chunk.chunk_id,
                score=_cosine(vector, stored),
                metadata=chunk.metadata,
            ))
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]

    def is_ready(self) -> bool:
        return bool(self._rows)

    def reset(self) -> None:
        self._rows.clear()


class LanceDbRagAdapter(RagAdapter):
    def __init__(self, config: RagConfig):
        self.config = config
        self._missing_error: str | None = None
        try:
            import lancedb  # type: ignore
        except ImportError:
            self._missing_error = "LanceDB 未安装，请安装依赖 `lancedb` 后再初始化知识库。"
            self._lancedb = None
        else:
            self._lancedb = lancedb

    def add_chunks(self, chunks: list[RagChunk], vectors: list[list[float]]) -> int:
        if self._lancedb is None:
            raise RuntimeError(self._missing_error or "LanceDB unavailable")
        if not chunks:
            return 0
        self.config.db_path.mkdir(parents=True, exist_ok=True)
        db = self._lancedb.connect(str(self.config.db_path))
        rows = [_row_from_chunk(chunk, vector) for chunk, vector in zip(chunks, vectors, strict=True)]
        try:
            table = db.open_table(self.config.table)
        except Exception:
            db.create_table(self.config.table, data=rows)
        else:
            table.add(rows)
        return len(rows)

    def search(
        self,
        vector: list[float],
        *,
        top_k: int,
        filters: dict[str, Any] | None = None,
        source_scope: str | None = None,
    ) -> list[RagSearchHit]:
        if self._lancedb is None:
            raise RuntimeError(self._missing_error or "LanceDB unavailable")
        if not self.config.db_path.exists():
            return []
        db = self._lancedb.connect(str(self.config.db_path))
        try:
            table = db.open_table(self.config.table)
        except Exception:
            return []
        raw_rows = table.search(vector).limit(max(top_k * 5, top_k)).to_list()
        hits = []
        for row in raw_rows:
            chunk = _chunk_from_row(row)
            if not _matches(chunk, filters=filters, source_scope=source_scope):
                continue
            distance = float(row.get("_distance", 0.0) or 0.0)
            hits.append(RagSearchHit(
                content=chunk.content,
                source=chunk.source,
                chunk_id=chunk.chunk_id,
                score=1.0 / (1.0 + max(0.0, distance)),
                metadata=chunk.metadata,
            ))
        hits.sort(key=lambda item: item.score, reverse=True)
        return hits[:top_k]

    def is_ready(self) -> bool:
        if self._lancedb is None or not self.config.db_path.exists():
            return False
        try:
            db = self._lancedb.connect(str(self.config.db_path))
            db.open_table(self.config.table)
        except Exception:
            return False
        return True

    def readiness_error(self) -> str | None:
        if self._lancedb is None:
            return self._missing_error
        return None

    def reset(self) -> None:
        if self._lancedb is None:
            return
        self.config.db_path.mkdir(parents=True, exist_ok=True)
        db = self._lancedb.connect(str(self.config.db_path))
        try:
            db.drop_table(self.config.table)
        except Exception:
            return


def _row_from_chunk(chunk: RagChunk, vector: list[float]) -> dict[str, Any]:
    return {
        "vector": vector,
        "content": chunk.content,
        "source": chunk.source,
        "chunk_id": chunk.chunk_id,
        "metadata_json": json.dumps(chunk.metadata, ensure_ascii=False),
    }


def _chunk_from_row(row: dict[str, Any]) -> RagChunk:
    metadata_raw = row.get("metadata_json") or "{}"
    try:
        metadata = json.loads(metadata_raw)
    except (TypeError, json.JSONDecodeError):
        metadata = {}
    return RagChunk(
        content=str(row.get("content") or ""),
        source=str(row.get("source") or ""),
        chunk_id=str(row.get("chunk_id") or ""),
        metadata=metadata if isinstance(metadata, dict) else {},
    )


def _matches(
    chunk: RagChunk,
    *,
    filters: dict[str, Any] | None,
    source_scope: str | None,
) -> bool:
    if source_scope and source_scope not in chunk.source:
        return False
    for key, expected in (filters or {}).items():
        if chunk.metadata.get(key) != expected:
            return False
    return True


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a <= 0 or norm_b <= 0:
        return 0.0
    return dot / (norm_a * norm_b)
