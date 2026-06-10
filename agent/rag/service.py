from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loguru import logger

from .adapters import LanceDbRagAdapter, RagAdapter
from .config import load_rag_config
from .embedding import EmbeddingProvider, OpenAICompatibleEmbeddingProvider
from .ingestion import KnowledgeLoadResult, load_jsonl_knowledge_dir
from .keywords import KeywordIndex
from .models import RagChunk, RagConfig, RagIngestResult, RagSearchHit, RagSearchResult


class RagService:
    def __init__(
        self,
        root: Path,
        *,
        config: RagConfig | None = None,
        adapter: RagAdapter | None = None,
        embedder: EmbeddingProvider | None = None,
        keyword_index: KeywordIndex | None = None,
        semantic_enabled: bool | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        self.config = config or load_rag_config(self.root)
        explicit_embedder = embedder is not None
        self.embedder = embedder if embedder is not None else self._build_embedder()
        self.semantic_enabled = (
            bool(semantic_enabled)
            if semantic_enabled is not None
            else self.embedder is not None
            and (explicit_embedder or self.config.embedding_provider != "local_hash")
        )
        self.adapter = adapter or LanceDbRagAdapter(self.config)
        self.keyword_index = keyword_index or KeywordIndex(self.config.keyword_index_path)

    def search(
        self,
        query: str,
        *,
        top_k: int | None = None,
        filters: dict[str, Any] | None = None,
        source_scope: str | None = None,
    ) -> RagSearchResult:
        text = (query or "").strip()
        if not text:
            return RagSearchResult(ok=False, message="Query is empty.")
        if self.config.errors:
            return RagSearchResult(ok=False, message="RAG config errors: " + "; ".join(self.config.errors))

        limit = top_k or self.config.top_k
        candidate_limit = max(limit * 5, 20)
        keyword_hits = self.keyword_index.search(text, top_k=candidate_limit)
        keyword_hits = [
            hit for hit in keyword_hits
            if _matches(hit, filters=filters, source_scope=source_scope)
        ]

        semantic_hits: list[RagSearchHit] = []
        semantic_error = ""
        semantic_ready = self.semantic_enabled and self.embedder is not None and self.adapter.is_ready()
        if semantic_ready:
            try:
                semantic_hits = self.adapter.search(
                    self.embedder.embed(text),
                    top_k=candidate_limit,
                    filters=filters,
                    source_scope=source_scope,
                )
            except Exception as exc:
                semantic_error = str(exc)
                logger.warning(f"knowledge semantic search failed: {exc}")
        elif self.semantic_enabled:
            semantic_error = self.adapter.readiness_error() or "semantic vector index is not ready"

        if not semantic_hits and not keyword_hits:
            if semantic_error and not self.keyword_index.is_ready():
                return RagSearchResult(
                    ok=False,
                    message=(
                        "RAG knowledge store is not initialized (未初始化) or semantic "
                        f"index is unavailable: {semantic_error}"
                    ),
                )
            return RagSearchResult(
                ok=False,
                message="RAG knowledge store is not initialized (未初始化) or no relevant chunks were found.",
            )

        merged = self._merge_hits(
            semantic_hits,
            keyword_hits,
            top_k=limit,
            semantic_enabled=semantic_ready,
        )
        filtered = [hit for hit in merged if hit.score >= self.config.score_threshold]
        if not filtered:
            return RagSearchResult(ok=False, message="No relevant chunks passed the score threshold.")
        mode = "hybrid" if semantic_ready else "keyword"
        note = "" if semantic_ready else " semantic retrieval disabled; keyword retrieval used."
        return RagSearchResult(
            ok=True,
            message=f"{mode} search returned {len(filtered)} knowledge chunks.{note}",
            hits=filtered,
        )

    def ingest_path(self, path: Path | str, *, tags: list[str] | None = None) -> RagIngestResult:
        source_path = self._resolve(path)
        text_path = _sidecar_path(source_path) or source_path
        text = _read_text_like(text_path)
        if not text.strip():
            return RagIngestResult(source=str(source_path), chunks_added=0)
        chunks = self._build_chunks(source_path, text, tags=tags or [])
        semantic_added = self._add_semantic_chunks(chunks)
        keyword_indexed = self.keyword_index.add_chunks(chunks)
        return RagIngestResult(
            source=str(source_path),
            chunks_added=semantic_added or len(chunks),
            records_read=len(chunks),
            files_read=1,
            semantic_enabled=self.semantic_enabled,
            keyword_indexed=keyword_indexed,
        )

    def ingest_knowledge_dir(
        self,
        path: Path | str | None = None,
        *,
        rebuild: bool = False,
    ) -> RagIngestResult:
        source_dir = self._resolve_dir(path or self.config.source_dir)
        loaded = load_jsonl_knowledge_dir(source_dir, file_glob=self.config.file_glob)
        if rebuild:
            self.adapter.reset()
        semantic_added = self._add_semantic_chunks(loaded.chunks)
        keyword_indexed = (
            self.keyword_index.rebuild(loaded.chunks)
            if rebuild
            else self.keyword_index.add_chunks(loaded.chunks)
        )
        return RagIngestResult(
            source=str(source_dir),
            chunks_added=semantic_added or len(loaded.chunks),
            records_read=loaded.total_records,
            files_read=len(loaded.files),
            bad_lines=loaded.bad_lines,
            semantic_enabled=self.semantic_enabled,
            keyword_indexed=keyword_indexed,
        )

    def knowledge_sources(self) -> KnowledgeLoadResult:
        return load_jsonl_knowledge_dir(self.config.source_dir, file_glob=self.config.file_glob)

    def status(self) -> dict[str, Any]:
        sources = self.knowledge_sources()
        keyword_stats = self.keyword_index.stats()
        semantic_ready = self.semantic_enabled and self.adapter.is_ready()
        return {
            "sources": {
                "root": sources.root,
                "files": [item.__dict__ for item in sources.files],
                "categories": [item.__dict__ for item in sources.categories],
                "totalRecords": sources.total_records,
                "badLines": sources.bad_lines,
            },
            "index": {
                "backend": self.config.backend,
                "dbPath": str(self.config.db_path),
                "table": self.config.table,
                "semanticReady": semantic_ready,
                "keywordReady": keyword_stats.ready,
                "keywordDocuments": keyword_stats.documents,
                "keywordTerms": keyword_stats.terms,
                "keywordIndexPath": keyword_stats.path,
                "retrievalMode": "hybrid" if semantic_ready else "keyword",
            },
            "embedding": {
                "provider": self.config.embedding_provider,
                "model": self.config.embedding_model,
                "dimension": self.config.embedding_dimension,
                "apiBase": self.config.embedding_api_base,
                "semanticEnabled": self.semantic_enabled,
                "requiresApiKey": self.config.embedding_provider != "local_hash",
            },
        }

    def _add_semantic_chunks(self, chunks: list[RagChunk]) -> int:
        if not chunks or not self.semantic_enabled or self.embedder is None:
            return 0
        vectors = self.embedder.embed_many([_embedding_text(chunk) for chunk in chunks])
        return self.adapter.add_chunks(chunks, vectors)

    def _build_chunks(self, source_path: Path, text: str, *, tags: list[str]) -> list[RagChunk]:
        pieces = _chunk_text(
            text,
            chunk_size=self.config.chunk_size,
            overlap=self.config.chunk_overlap,
        )
        created_at = datetime.now(timezone.utc).isoformat()
        source = str(source_path)
        out = []
        for idx, content in enumerate(pieces):
            chunk_id = _chunk_id(source, idx, content)
            out.append(RagChunk(
                content=content,
                source=source,
                chunk_id=chunk_id,
                metadata={
                    "source": source,
                    "title": source_path.name,
                    "created_at": created_at,
                    "tags": list(tags),
                    "chunk_index": idx,
                },
            ))
        return out

    def _resolve(self, path: Path | str) -> Path:
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = self.root / p
        p = p.resolve()
        try:
            p.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"RAG ingest path outside workspace: {path}") from exc
        if not p.is_file():
            raise ValueError(f"RAG ingest path is not a file: {path}")
        return p

    def _resolve_dir(self, path: Path | str) -> Path:
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = self.root / p
        p = p.resolve()
        try:
            p.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"RAG ingest path outside workspace: {path}") from exc
        if not p.is_dir():
            raise ValueError(f"RAG ingest path is not a directory: {path}")
        return p

    def _build_embedder(self) -> EmbeddingProvider | None:
        if self.config.embedding_provider == "local_hash":
            return None
        api_key = _embedding_api_key(self.root, self.config.embedding_provider)
        if not api_key:
            logger.warning(
                "RAG semantic embedding disabled: missing API key for {}",
                self.config.embedding_provider,
            )
            return None
        return OpenAICompatibleEmbeddingProvider(
            api_key=api_key,
            api_base=self.config.embedding_api_base or None,
            model=self.config.embedding_model,
            dimension=self.config.embedding_dimension,
            batch_size=self.config.embedding_batch_size,
        )

    def _merge_hits(
        self,
        semantic_hits: list[RagSearchHit],
        keyword_hits: list[RagSearchHit],
        *,
        top_k: int,
        semantic_enabled: bool,
    ) -> list[RagSearchHit]:
        merged: dict[str, dict[str, Any]] = {}
        for hit in semantic_hits:
            merged[hit.chunk_id] = {"hit": hit, "semantic": float(hit.score), "keyword": 0.0}
        for hit in keyword_hits:
            item = merged.setdefault(
                hit.chunk_id,
                {"hit": hit, "semantic": 0.0, "keyword": 0.0},
            )
            item["keyword"] = max(float(item.get("keyword") or 0.0), float(hit.score))
        total_weight = max(self.config.semantic_weight + self.config.keyword_weight, 0.0001)
        semantic_weight = self.config.semantic_weight / total_weight
        keyword_weight = self.config.keyword_weight / total_weight
        out: list[RagSearchHit] = []
        for item in merged.values():
            hit = item["hit"]
            semantic_score = float(item.get("semantic") or 0.0)
            keyword_score = float(item.get("keyword") or 0.0)
            if semantic_enabled:
                score = semantic_weight * semantic_score + keyword_weight * keyword_score
                mode = "hybrid"
            else:
                score = keyword_score
                mode = "keyword"
            out.append(RagSearchHit(
                content=hit.content,
                source=hit.source,
                chunk_id=hit.chunk_id,
                score=score,
                metadata={
                    **hit.metadata,
                    "semantic_score": semantic_score,
                    "keyword_score": keyword_score,
                    "hybrid_score": score,
                    "retrieval_mode": mode,
                },
            ))
        out.sort(key=lambda hit: hit.score, reverse=True)
        return out[:top_k]


def _embedding_text(chunk: RagChunk) -> str:
    title = str(chunk.metadata.get("title") or "")
    return f"{title}\n{chunk.content}".strip()


def _embedding_api_key(root: Path, provider: str) -> str:
    env_name = f"{provider.upper()}_API_KEY"
    if value := os.getenv(env_name):
        return value
    try:
        raw = json.loads((root / "model_config.json").read_text(encoding="utf-8") or "{}")
    except (OSError, json.JSONDecodeError):
        return ""
    providers = raw.get("providers") if isinstance(raw, dict) else {}
    item = providers.get(provider) if isinstance(providers, dict) else {}
    return str(item.get("apiKey") or "") if isinstance(item, dict) else ""


def _matches(
    hit: RagSearchHit,
    *,
    filters: dict[str, Any] | None,
    source_scope: str | None,
) -> bool:
    if source_scope and source_scope not in hit.source:
        return False
    for key, expected in (filters or {}).items():
        if hit.metadata.get(key) != expected:
            return False
    return True


def _sidecar_path(path: Path) -> Path | None:
    if path.name.endswith(".txt"):
        return None
    sidecar = path.with_name(path.name + ".txt")
    return sidecar if sidecar.is_file() else None


def _read_text_like(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore
        except ImportError:
            return ""
        try:
            reader = PdfReader(str(path))
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception:
            return ""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ""


def _chunk_text(text: str, *, chunk_size: int, overlap: int) -> list[str]:
    normalized = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").splitlines())
    normalized = normalized.strip()
    if not normalized:
        return []
    chunks = []
    start = 0
    step = max(1, chunk_size - min(overlap, chunk_size - 1))
    while start < len(normalized):
        end = min(len(normalized), start + chunk_size)
        chunks.append(normalized[start:end].strip())
        if end >= len(normalized):
            break
        start += step
    return [chunk for chunk in chunks if chunk]


def _chunk_id(source: str, idx: int, content: str) -> str:
    digest = hashlib.sha256(f"{source}:{idx}:{content}".encode()).hexdigest()[:16]
    return f"{Path(source).stem}-{idx}-{digest}"
