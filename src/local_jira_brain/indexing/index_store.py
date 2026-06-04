from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..core.models import BrainChunk


def save_chunks_jsonl(chunks: list[BrainChunk], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(chunk.model_dump_json() + "\n")


def save_markdown_brain(chunks: list[BrainChunk], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    by_issue: dict[str, list[BrainChunk]] = {}
    for chunk in chunks:
        by_issue.setdefault(chunk.issue_key, []).append(chunk)

    lines = ["# Local Jira Brain", ""]
    for issue_key in sorted(by_issue.keys()):
        lines.append(f"## {issue_key}")
        lines.append("")
        for chunk in by_issue[issue_key]:
            lines.append(f"### {chunk.source} ({chunk.chunk_id})")
            lines.append("")
            lines.append(chunk.content)
            lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def save_faiss_index(
    vectors: list[list[float]],
    chunks: list[BrainChunk],
    output_dir: Path,
    embedding_provider: str = "sentence-transformers",
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
) -> None:
    if not vectors:
        return

    try:
        import faiss
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("faiss-cpu and numpy are required for FAISS indexing.") from exc

    matrix = np.array(vectors, dtype="float32")
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)

    output_dir.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(output_dir / "brain.index"))

    metadata: list[dict[str, Any]] = [c.model_dump() for c in chunks]
    (output_dir / "brain.metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_dir / "brain.index.meta.json").write_text(
        json.dumps(
            {
                "embedding_provider": embedding_provider,
                "embedding_model": embedding_model,
                "dimension": int(matrix.shape[1]),
                "count": int(matrix.shape[0]),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def load_faiss_index(index_path: Path):
    try:
        import faiss
    except ImportError as exc:
        raise RuntimeError("faiss-cpu is required for FAISS retrieval.") from exc

    if not index_path.exists():
        raise FileNotFoundError(f"FAISS index not found: {index_path}")
    return faiss.read_index(str(index_path))


def load_chunks_metadata(path: Path) -> list[BrainChunk]:
    if not path.exists():
        raise FileNotFoundError(f"Metadata file not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [BrainChunk.model_validate(item) for item in raw]


def load_index_metadata(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def search_index(index, query_vector: list[float], top_k: int = 8) -> list[tuple[int, float]]:
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("numpy is required for FAISS retrieval.") from exc

    query = np.array([query_vector], dtype="float32")
    scores, indices = index.search(query, top_k)

    result: list[tuple[int, float]] = []
    for idx, score in zip(indices[0].tolist(), scores[0].tolist()):
        if idx < 0:
            continue
        result.append((int(idx), float(score)))
    return result
