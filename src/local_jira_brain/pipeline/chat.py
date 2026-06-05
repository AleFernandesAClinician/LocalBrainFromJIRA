from __future__ import annotations

from pathlib import Path

from local_jira_brain.assistant.ollama_client import OllamaClient
from local_jira_brain.assistant.rag import (
    build_answer_messages,
    collect_context,
    extract_links_from_chunks,
    unique_issue_keys,
)
from local_jira_brain.indexing.embeddings import Embedder, OllamaEmbedder
from local_jira_brain.indexing.index_store import load_chunks_metadata, load_faiss_index, load_index_metadata, search_index
from local_jira_brain.indexing.vector_store import query_chroma_index


def ask_from_local_index(
    question: str,
    brain_dir: Path,
    backend: str,
    collection_name: str,
    top_k: int,
    embed_provider: str,
    embed_model: str,
    chat_model: str,
    ollama_base_url: str,
) -> tuple[str, list[str], list[str]]:
    embedder = _make_embedder(embed_provider, embed_model, ollama_base_url)
    query_vector = embedder.encode([question])[0]

    if backend == "faiss":
        index = load_faiss_index(brain_dir / "brain.index")
        chunks = load_chunks_metadata(brain_dir / "brain.metadata.json")
        index_meta = load_index_metadata(brain_dir / "brain.index.meta.json")
        expected_dim = int(index_meta.get("dimension", 0)) if index_meta else 0
        if expected_dim and len(query_vector) != expected_dim:
            raise ValueError("Embedding dimension mismatch. Rebuild index with matching embed model.")
        scored = search_index(index, query_vector, top_k=top_k)
        context = collect_context(chunks, scored)
        issue_keys = unique_issue_keys(chunks, scored)
        links = extract_links_from_chunks(chunks, scored)
    elif backend == "chroma":
        retrieved = query_chroma_index(
            output_dir=brain_dir,
            collection_name=collection_name,
            query_vector=query_vector,
            top_k=top_k,
        )
        chunks = [chunk for chunk, _ in retrieved]
        scored = [(idx, score) for idx, (_, score) in enumerate(retrieved)]
        context = collect_context(chunks, scored)
        issue_keys = unique_issue_keys(chunks, scored)
        links = extract_links_from_chunks(chunks, scored)
    else:
        raise ValueError("backend must be 'faiss' or 'chroma'")

    client = OllamaClient(base_url=ollama_base_url)
    messages = build_answer_messages(question, context)
    answer = client.chat(model=chat_model, messages=messages)
    return answer, issue_keys, links


def _make_embedder(embedding_provider: str, model_name: str, ollama_base_url: str):
    if embedding_provider == "sentence-transformers":
        return Embedder(model_name=model_name)
    if embedding_provider == "ollama":
        return OllamaEmbedder(model_name=model_name, base_url=ollama_base_url)
    raise ValueError("embedding_provider must be 'sentence-transformers' or 'ollama'")
