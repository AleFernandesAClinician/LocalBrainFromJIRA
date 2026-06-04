from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..core.models import BrainChunk


def save_chroma_index(
    vectors: list[list[float]],
    chunks: list[BrainChunk],
    output_dir: Path,
    collection_name: str = "jira_tickets",
    embedding_provider: str = "sentence-transformers",
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
) -> None:
    if not vectors:
        return

    try:
        import chromadb
        from chromadb.config import Settings
    except ImportError as exc:
        raise RuntimeError("chromadb is required for Chroma indexing.") from exc

    chroma_dir = output_dir / "chroma"
    chroma_dir.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=Settings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    ids = [chunk.chunk_id for chunk in chunks]
    documents = [chunk.content for chunk in chunks]
    metadatas = [_chunk_to_chroma_metadata(chunk) for chunk in chunks]

    # Rebuild collection for deterministic refreshes.
    if ids:
        try:
            collection.delete(ids=ids)
        except Exception:
            pass

    collection.add(ids=ids, embeddings=vectors, documents=documents, metadatas=metadatas)

    index_meta = {
        "backend": "chroma",
        "collection_name": collection_name,
        "embedding_provider": embedding_provider,
        "embedding_model": embedding_model,
        "dimension": len(vectors[0]),
        "count": len(vectors),
    }
    (output_dir / "brain.chroma.meta.json").write_text(
        json.dumps(index_meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def query_chroma_index(
    output_dir: Path,
    collection_name: str,
    query_vector: list[float],
    top_k: int = 8,
) -> list[tuple[BrainChunk, float]]:
    try:
        import chromadb
        from chromadb.config import Settings
    except ImportError as exc:
        raise RuntimeError("chromadb is required for Chroma retrieval.") from exc

    chroma_dir = output_dir / "chroma"
    if not chroma_dir.exists():
        raise FileNotFoundError(f"Chroma directory not found: {chroma_dir}")

    client = chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=Settings(anonymized_telemetry=False),
    )
    collection = client.get_collection(name=collection_name)

    result = collection.query(
        query_embeddings=[query_vector],
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )

    documents = (result.get("documents") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]

    retrieved: list[tuple[BrainChunk, float]] = []
    for doc, meta, distance in zip(documents, metadatas, distances):
        metadata = dict(meta or {})
        chunk = BrainChunk(
            chunk_id=str(metadata.get("chunk_id", "")),
            issue_key=str(metadata.get("issue_key", "")),
            source=str(metadata.get("source", "ticket")),
            content=str(doc or ""),
            metadata={
                "start": metadata.get("start"),
                "end": metadata.get("end"),
            },
        )
        score = 1.0 - float(distance)
        retrieved.append((chunk, score))

    return retrieved


def _chunk_to_chroma_metadata(chunk: BrainChunk) -> dict[str, Any]:
    data: dict[str, Any] = {
        "chunk_id": chunk.chunk_id,
        "issue_key": chunk.issue_key,
        "source": chunk.source,
    }
    start = chunk.metadata.get("start")
    end = chunk.metadata.get("end")
    if isinstance(start, int):
        data["start"] = start
    if isinstance(end, int):
        data["end"] = end
    return data
