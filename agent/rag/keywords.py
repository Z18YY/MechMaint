from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import RagChunk, RagSearchHit

_LATIN_TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.+\-]*")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")


@dataclass(frozen=True)
class KeywordIndexStats:
    ready: bool
    path: str
    documents: int = 0
    terms: int = 0


class KeywordIndex:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._loaded = False
        self._docs: list[dict[str, Any]] = []
        self._idf: dict[str, float] = {}
        self._avgdl = 0.0

    def rebuild(self, chunks: list[RagChunk]) -> int:
        docs = []
        doc_freq: Counter[str] = Counter()
        total_len = 0
        for chunk in chunks:
            text = _index_text(chunk)
            terms = _tokenize(text)
            counts = Counter(terms)
            total_len += len(terms)
            for term in counts:
                doc_freq[term] += 1
            docs.append({
                "chunk_id": chunk.chunk_id,
                "source": chunk.source,
                "content": chunk.content,
                "metadata": chunk.metadata,
                "term_counts": dict(counts),
                "length": len(terms),
            })
        total = len(docs)
        idf = {
            term: math.log(1 + (total - freq + 0.5) / (freq + 0.5))
            for term, freq in doc_freq.items()
        }
        payload = {
            "version": 1,
            "documents": docs,
            "idf": idf,
            "avgdl": (total_len / total) if total else 0.0,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self._docs = docs
        self._idf = idf
        self._avgdl = float(payload["avgdl"])
        self._loaded = True
        return total

    def add_chunks(self, chunks: list[RagChunk]) -> int:
        existing = self.chunks()
        existing_ids = {chunk.chunk_id for chunk in existing}
        merged = existing + [chunk for chunk in chunks if chunk.chunk_id not in existing_ids]
        return self.rebuild(merged)

    def chunks(self) -> list[RagChunk]:
        self._load()
        return [
            RagChunk(
                content=str(doc.get("content") or ""),
                source=str(doc.get("source") or ""),
                chunk_id=str(doc.get("chunk_id") or ""),
                metadata=doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {},
            )
            for doc in self._docs
        ]

    def search(self, query: str, *, top_k: int) -> list[RagSearchHit]:
        self._load()
        terms = _tokenize(query)
        if not terms or not self._docs:
            return []
        scored: list[RagSearchHit] = []
        query_terms = set(terms)
        max_score = 0.0
        raw: list[tuple[dict[str, Any], float]] = []
        for doc in self._docs:
            counts = doc.get("term_counts") if isinstance(doc.get("term_counts"), dict) else {}
            score = _bm25_score(
                query_terms,
                counts,
                doc_len=int(doc.get("length") or 0),
                avgdl=self._avgdl,
                idf=self._idf,
            )
            if score <= 0:
                continue
            max_score = max(max_score, score)
            raw.append((doc, score))
        if max_score <= 0:
            return []
        raw.sort(key=lambda item: item[1], reverse=True)
        for doc, score in raw[:top_k]:
            normalized = score / max_score
            metadata = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
            enriched = {**metadata, "keyword_score": normalized}
            scored.append(RagSearchHit(
                content=str(doc.get("content") or ""),
                source=str(doc.get("source") or ""),
                chunk_id=str(doc.get("chunk_id") or ""),
                score=normalized,
                metadata=enriched,
            ))
        return scored

    def is_ready(self) -> bool:
        self._load()
        return bool(self._docs)

    def stats(self) -> KeywordIndexStats:
        self._load()
        return KeywordIndexStats(
            ready=bool(self._docs),
            path=str(self.path),
            documents=len(self._docs),
            terms=len(self._idf),
        )

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8") or "{}")
        except (OSError, json.JSONDecodeError):
            return
        docs = payload.get("documents") if isinstance(payload, dict) else None
        idf = payload.get("idf") if isinstance(payload, dict) else None
        self._docs = docs if isinstance(docs, list) else []
        self._idf = idf if isinstance(idf, dict) else {}
        self._avgdl = float(payload.get("avgdl") or 0.0) if isinstance(payload, dict) else 0.0


def _index_text(chunk: RagChunk) -> str:
    title = str(chunk.metadata.get("title") or "")
    category = str(chunk.metadata.get("category") or "")
    return f"{category}\n{title}\n{chunk.content}"


def _tokenize(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = _LATIN_TOKEN_RE.findall(lowered)
    for block in _CJK_RE.findall(lowered):
        chars = [char for char in block if char.strip()]
        tokens.extend(chars)
        tokens.extend("".join(chars[i:i + 2]) for i in range(max(0, len(chars) - 1)))
        tokens.extend("".join(chars[i:i + 3]) for i in range(max(0, len(chars) - 2)))
    return tokens


def _bm25_score(
    query_terms: set[str],
    counts: dict[str, Any],
    *,
    doc_len: int,
    avgdl: float,
    idf: dict[str, float],
) -> float:
    k1 = 1.5
    b = 0.75
    if doc_len <= 0:
        return 0.0
    denom_len = 1 - b + b * (doc_len / max(avgdl, 1.0))
    score = 0.0
    for term in query_terms:
        tf = float(counts.get(term) or 0.0)
        if tf <= 0:
            continue
        score += float(idf.get(term) or 0.0) * ((tf * (k1 + 1)) / (tf + k1 * denom_len))
    return score
