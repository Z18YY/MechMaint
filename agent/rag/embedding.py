from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod

_TOKEN_RE = re.compile(r"[\w\u4e00-\u9fff]+", re.UNICODE)


class EmbeddingProvider(ABC):
    @property
    @abstractmethod
    def dimension(self) -> int: ...

    @abstractmethod
    def embed(self, text: str) -> list[float]: ...

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(text) for text in texts]


class HashEmbeddingProvider(EmbeddingProvider):
    """Small deterministic local embedder for offline tests and bootstrap use.

    It is not a semantic embedding model. It gives the RAG layer a safe default
    and keeps ingestion/search contracts testable before a real embedding
    provider is configured.
    """

    def __init__(self, dimension: int = 384):
        self._dimension = max(8, int(dimension))

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, text: str) -> list[float]:
        values = [0.0] * self._dimension
        tokens = _TOKEN_RE.findall((text or "").lower())
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self._dimension
            sign = -1.0 if digest[4] % 2 else 1.0
            values[idx] += sign
        norm = math.sqrt(sum(v * v for v in values))
        if norm <= 0:
            return values
        return [v / norm for v in values]


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimension: int,
        api_base: str | None = None,
        batch_size: int = 64,
    ) -> None:
        from openai import OpenAI

        self._model = model
        self._dimension = int(dimension)
        self._batch_size = max(1, int(batch_size))
        self._client = OpenAI(
            api_key=api_key,
            base_url=api_base or None,
            max_retries=0,
        )

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, text: str) -> list[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start:start + self._batch_size]
            response = self._client.embeddings.create(model=self._model, input=batch)
            for item in response.data:
                vector = [float(value) for value in item.embedding]
                if self._dimension and len(vector) != self._dimension:
                    raise ValueError(
                        f"Embedding dimension mismatch: expected {self._dimension}, got {len(vector)}"
                    )
                vectors.append(vector)
        return vectors
