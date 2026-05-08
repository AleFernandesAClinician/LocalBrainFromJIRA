from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import BrainChunk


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


def save_faiss_index(vectors: list[list[float]], chunks: list[BrainChunk], output_dir: Path) -> None:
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
