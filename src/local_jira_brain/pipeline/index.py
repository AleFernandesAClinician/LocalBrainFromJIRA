from __future__ import annotations

from pathlib import Path

from local_jira_brain.indexing.chunking import issue_to_chunks
from local_jira_brain.indexing.embeddings import Embedder, OllamaEmbedder
from local_jira_brain.indexing.index_store import save_chunks_jsonl, save_faiss_index, save_markdown_brain
from local_jira_brain.ingest import load_issues_jsonl
from local_jira_brain.indexing.vector_store import save_chroma_index


def build_index_from_issues_file(
    in_file: Path,
    output_dir: Path,
    backend: str,
    collection_name: str,
    chunk_size: int,
    overlap: int,
    embedding_provider: str,
    model_name: str,
    ollama_base_url: str,
) -> int:
    issues = load_issues_jsonl(in_file)
    chunks = []
    for issue in issues:
        chunks.extend(issue_to_chunks(issue, chunk_size=chunk_size, overlap=overlap))

    output_dir.mkdir(parents=True, exist_ok=True)
    save_chunks_jsonl(chunks, output_dir / "chunks.jsonl")
    save_markdown_brain(chunks, output_dir / "brain.md")

    embedder = _make_embedder(embedding_provider, model_name, ollama_base_url)
    vectors = embedder.encode([chunk.content for chunk in chunks])

    if backend == "faiss":
        save_faiss_index(
            vectors,
            chunks,
            output_dir,
            embedding_provider=embedding_provider,
            embedding_model=model_name,
        )
    elif backend == "chroma":
        save_chroma_index(
            vectors,
            chunks,
            output_dir,
            collection_name=collection_name,
            embedding_provider=embedding_provider,
            embedding_model=model_name,
        )
    else:
        raise ValueError("backend must be 'chroma' or 'faiss'")

    return len(chunks)


def _make_embedder(embedding_provider: str, model_name: str, ollama_base_url: str):
    if embedding_provider == "sentence-transformers":
        return Embedder(model_name=model_name)
    if embedding_provider == "ollama":
        return OllamaEmbedder(model_name=model_name, base_url=ollama_base_url)
    raise ValueError("embedding_provider must be 'sentence-transformers' or 'ollama'")
