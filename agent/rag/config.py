from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import RagConfig

_CONFIG_FILE = "rag_config.json"

DEFAULT_RAG_CONFIG: dict[str, Any] = {
    "backend": "lancedb",
    "db_path": "memory/rag/lancedb",
    "table": "knowledge_chunks",
    "embedding": {
        "provider": "local_hash",
        "model": "local-hash-v1",
        "dimension": 384,
        "apiBase": "",
        "batchSize": 64,
    },
    "retrieval": {
        "top_k": 5,
        "score_threshold": 0.0,
        "mode": "hybrid",
        "semantic_weight": 0.65,
        "keyword_weight": 0.35,
    },
    "chunking": {
        "chunk_size": 1200,
        "chunk_overlap": 160,
    },
    "ingestion": {
        "source_dir": "knowledge",
        "file_glob": "*.jsonl",
    },
    "keyword_index_path": "memory/rag/keyword_index.json",
}


def load_rag_config(root: Path) -> RagConfig:
    root = Path(root).resolve()
    raw = json.loads(json.dumps(DEFAULT_RAG_CONFIG))
    errors: list[str] = []
    path = root / _CONFIG_FILE
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8") or "{}")
            if isinstance(loaded, dict):
                _deep_merge(raw, loaded)
            else:
                errors.append("rag_config.json must contain a JSON object; using defaults")
        except json.JSONDecodeError as exc:
            errors.append(f"rag_config.json is invalid JSON: {exc}; using defaults")
            _backup_corrupt(path)
        except OSError as exc:
            errors.append(f"rag_config.json could not be read: {exc}; using defaults")

    db_path, path_error = _safe_path(root, str(raw.get("db_path") or DEFAULT_RAG_CONFIG["db_path"]))
    if path_error:
        errors.append(path_error)
        db_path, _ = _safe_path(root, str(DEFAULT_RAG_CONFIG["db_path"]))

    embedding = raw.get("embedding") if isinstance(raw.get("embedding"), dict) else {}
    retrieval = raw.get("retrieval") if isinstance(raw.get("retrieval"), dict) else {}
    chunking = raw.get("chunking") if isinstance(raw.get("chunking"), dict) else {}
    ingestion = raw.get("ingestion") if isinstance(raw.get("ingestion"), dict) else {}
    source_dir, source_error = _safe_path(
        root,
        str(ingestion.get("source_dir") or DEFAULT_RAG_CONFIG["ingestion"]["source_dir"]),
    )
    if source_error:
        errors.append(source_error.replace("rag_config db_path", "rag_config source_dir"))
        source_dir, _ = _safe_path(root, str(DEFAULT_RAG_CONFIG["ingestion"]["source_dir"]))
    keyword_index_path, keyword_error = _safe_path(
        root,
        str(raw.get("keyword_index_path") or DEFAULT_RAG_CONFIG["keyword_index_path"]),
    )
    if keyword_error:
        errors.append(keyword_error.replace("rag_config db_path", "rag_config keyword_index_path"))
        keyword_index_path, _ = _safe_path(root, str(DEFAULT_RAG_CONFIG["keyword_index_path"]))

    return RagConfig(
        backend=str(raw.get("backend") or "lancedb"),
        db_path=db_path,
        table=str(raw.get("table") or "knowledge_chunks"),
        embedding_provider=str(embedding.get("provider") or "local_hash"),
        embedding_model=str(embedding.get("model") or "local-hash-v1"),
        embedding_dimension=max(8, int(embedding.get("dimension") or 384)),
        embedding_api_base=str(embedding.get("apiBase") or embedding.get("api_base") or ""),
        embedding_batch_size=max(1, int(embedding.get("batchSize") or embedding.get("batch_size") or 64)),
        top_k=max(1, int(retrieval.get("top_k") or 5)),
        score_threshold=float(retrieval.get("score_threshold") or 0.0),
        retrieval_mode=str(retrieval.get("mode") or "hybrid"),
        semantic_weight=max(0.0, float(retrieval.get("semantic_weight") or 0.65)),
        keyword_weight=max(0.0, float(retrieval.get("keyword_weight") or 0.35)),
        chunk_size=max(200, int(chunking.get("chunk_size") or 1200)),
        chunk_overlap=max(0, int(chunking.get("chunk_overlap") or 160)),
        source_dir=source_dir,
        file_glob=str(ingestion.get("file_glob") or "*.jsonl"),
        keyword_index_path=keyword_index_path,
        errors=tuple(errors),
    )


def _safe_path(root: Path, value: str) -> tuple[Path, str | None]:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return path, f"rag_config db_path is outside workspace: {value}"
    return path, None


def _backup_corrupt(path: Path) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    target = path.with_name(f"{path.name}.corrupt-{stamp}")
    try:
        shutil.copyfile(path, target)
    except OSError:
        return


def _deep_merge(target: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_merge(target[key], value)
        else:
            target[key] = value
    return target
