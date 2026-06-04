from __future__ import annotations

from pathlib import Path
from time import perf_counter
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field

from ..assistant.ollama_client import OllamaClient, OllamaClientError
from ..assistant.rag import build_answer_messages, extract_links_from_chunks
from ..core.config import load_settings
from ..indexing.embeddings import Embedder, OllamaEmbedder
from ..indexing.index_store import load_chunks_metadata, load_faiss_index, load_index_metadata, search_index
from ..indexing.vector_store import query_chroma_index


class QueryRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=1, ge=1, le=30)
    backend: str = Field(default="chroma")
    embed_provider: str = Field(default="sentence-transformers")
    embed_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2")
    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    collection_name: str = Field(default="jira_tickets")


class ChatRequest(QueryRequest):
    chat_model: str = Field(default="qwen2.5:1.5b")


class RetrievedItem(BaseModel):
    issue_key: str
    chunk_id: str
    source: str
    score: float
    content: str


class QueryResponse(BaseModel):
    retrieved: list[RetrievedItem]


class ChatResponse(BaseModel):
    answer: str
    evidence_issue_keys: list[str]
    links: list[str]
    tickets: list[dict[str, str]]
    retrieved: list[RetrievedItem]


def create_app(
    brain_dir: Path = Path("data/brain"),
    backend: str = "chroma",
    collection_name: str = "jira_tickets",
    embed_provider: str = "sentence-transformers",
    embed_model: str = "sentence-transformers/all-MiniLM-L6-v2",
    chat_model: str = "qwen2.5:1.5b",
    ollama_base_url: str = "http://127.0.0.1:11434",
    preload: bool = True,
) -> FastAPI:
    app = FastAPI(title="local-jira-brain API", version="0.1.0")
    jira_base_url = load_settings(None).jira_base_url
    demo_file = Path(__file__).resolve().parents[1] / "web" / "chat_demo.html"

    app.state.default_backend = backend
    app.state.default_collection_name = collection_name
    app.state.default_embed_provider = embed_provider
    app.state.default_embed_model = embed_model
    app.state.default_chat_model = chat_model
    app.state.default_ollama_base_url = ollama_base_url

    app.state.embedder_cache = {}
    app.state.chroma_collection_cache = {}
    app.state.faiss_cache = {}

    @app.on_event("startup")
    def warmup() -> None:
        if not preload:
            return
        # Warm default resources so the first real user query is fast.
        start = perf_counter()
        try:
            _get_embedder(
                app,
                provider=app.state.default_embed_provider,
                model=app.state.default_embed_model,
                ollama_base_url=app.state.default_ollama_base_url,
            )
        except Exception:
            # Startup should not crash if local model cache is missing.
            pass

        if app.state.default_backend == "chroma":
            try:
                _get_chroma_collection(app, brain_dir=brain_dir, collection_name=app.state.default_collection_name)
            except Exception:
                pass
        elif app.state.default_backend == "faiss":
            try:
                _get_faiss_resources(app, brain_dir=brain_dir)
            except Exception:
                pass

        elapsed_ms = (perf_counter() - start) * 1000
        print(f"[local-jira-brain] warmup completed in {elapsed_ms:.1f}ms")

    @app.get("/")
    def root() -> RedirectResponse:
        return RedirectResponse(url="/demo")

    @app.get("/demo")
    def demo() -> FileResponse:
        if not demo_file.exists():
            raise HTTPException(status_code=404, detail="Demo page not found.")
        return FileResponse(demo_file)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/query", response_model=QueryResponse)
    def query(payload: QueryRequest) -> QueryResponse:
        request_backend = payload.backend or app.state.default_backend
        request_collection = payload.collection_name or app.state.default_collection_name
        request_embed_provider = payload.embed_provider or app.state.default_embed_provider
        request_embed_model = payload.embed_model or app.state.default_embed_model
        request_ollama_base_url = payload.ollama_base_url or app.state.default_ollama_base_url

        retrieved = _retrieve(
            app=app,
            brain_dir=brain_dir,
            backend=request_backend,
            collection_name=request_collection,
            question=payload.question,
            top_k=payload.top_k,
            embed_provider=request_embed_provider,
            embed_model=request_embed_model,
            ollama_base_url=request_ollama_base_url,
        )
        return QueryResponse(retrieved=[item for item in retrieved])

    @app.post("/chat", response_model=ChatResponse)
    def chat(payload: ChatRequest) -> ChatResponse:
        request_backend = payload.backend or app.state.default_backend
        request_collection = payload.collection_name or app.state.default_collection_name
        request_embed_provider = payload.embed_provider or app.state.default_embed_provider
        request_embed_model = payload.embed_model or app.state.default_embed_model
        request_chat_model = payload.chat_model or app.state.default_chat_model
        request_ollama_base_url = payload.ollama_base_url or app.state.default_ollama_base_url

        retrieved = _retrieve(
            app=app,
            brain_dir=brain_dir,
            backend=request_backend,
            collection_name=request_collection,
            question=payload.question,
            top_k=payload.top_k,
            embed_provider=request_embed_provider,
            embed_model=request_embed_model,
            ollama_base_url=request_ollama_base_url,
        )

        client = OllamaClient(base_url=request_ollama_base_url, timeout_seconds=20)
        context = _context_from_retrieved(retrieved)
        messages = build_answer_messages(payload.question, context)
        try:
            answer = client.chat(model=request_chat_model, messages=messages, max_tokens=48)
        except OllamaClientError as exc:
            answer = _fallback_answer_from_retrieval(payload.question, retrieved, str(exc))

        issue_keys = _issue_keys_from_retrieved(retrieved)
        links = _links_from_retrieved(retrieved)
        tickets = _ticket_links_from_retrieved(retrieved, jira_base_url=jira_base_url)
        return ChatResponse(
            answer=answer,
            evidence_issue_keys=issue_keys,
            links=links,
            tickets=tickets,
            retrieved=[item for item in retrieved],
        )

    return app


def _retrieve(
    app: FastAPI,
    brain_dir: Path,
    backend: str,
    collection_name: str,
    question: str,
    top_k: int,
    embed_provider: str,
    embed_model: str,
    ollama_base_url: str,
) -> list[RetrievedItem]:
    try:
        embedder = _get_embedder(
            app,
            provider=embed_provider,
            model=embed_model,
            ollama_base_url=ollama_base_url,
        )
        query_vector = embedder.encode([question])[0]
    except (OllamaClientError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if backend == "faiss":
        index, chunks, index_meta = _get_faiss_resources(app, brain_dir=brain_dir)
        expected_dim = int(index_meta.get("dimension", 0)) if index_meta else 0
        if expected_dim and len(query_vector) != expected_dim:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Embedding dimension mismatch. Rebuild FAISS index with an embedding model "
                    "compatible with embed_model."
                ),
            )

        scored = search_index(index, query_vector, top_k=top_k)

        retrieved_items: list[RetrievedItem] = []
        for idx, score in scored:
            chunk = chunks[idx]
            retrieved_items.append(
                RetrievedItem(
                    issue_key=chunk.issue_key,
                    chunk_id=chunk.chunk_id,
                    source=chunk.source,
                    score=score,
                    content=chunk.content,
                )
            )
        return retrieved_items

    if backend == "chroma":
        try:
            collection = _get_chroma_collection(app, brain_dir=brain_dir, collection_name=collection_name)
            scored_chunks = _query_chroma_collection(collection=collection, query_vector=query_vector, top_k=top_k)
        except (FileNotFoundError, RuntimeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return [
            RetrievedItem(
                issue_key=chunk.issue_key,
                chunk_id=chunk.chunk_id,
                source=chunk.source,
                score=score,
                content=chunk.content,
            )
            for chunk, score in scored_chunks
        ]

    raise HTTPException(status_code=400, detail="backend must be 'faiss' or 'chroma'.")


def _context_from_retrieved(retrieved: list[RetrievedItem]) -> str:
    max_docs = 2
    max_chars_per_doc = 220

    seen_issue_keys: set[str] = set()
    lines: list[str] = []
    doc_index = 0
    for item in retrieved:
        if item.issue_key in seen_issue_keys:
            continue
        seen_issue_keys.add(item.issue_key)

        snippet = " ".join(item.content.split())
        if len(snippet) > max_chars_per_doc:
            snippet = snippet[:max_chars_per_doc].rstrip() + "..."

        doc_index += 1
        lines.extend(
            [
                f"[DOC {doc_index}]",
                f"issue_key: {item.issue_key}",
                snippet,
                "",
            ]
        )

        if doc_index >= max_docs:
            break

    return "\n".join(lines).strip()


def _fallback_answer_from_retrieval(question: str, retrieved: list[RetrievedItem], reason: str) -> str:
    if not retrieved:
        return (
            "I could not generate with Ollama in time and no relevant local evidence was found. "
            "Try a more specific question."
        )

    lines: list[str] = [
        "Ollama timed out, returning fast local retrieval summary.",
        f"Question: {question}",
        "Top evidence:",
    ]

    seen: set[str] = set()
    for item in retrieved:
        if item.issue_key in seen:
            continue
        seen.add(item.issue_key)
        snippet = item.content.replace("\n", " ").strip()
        if len(snippet) > 180:
            snippet = snippet[:177] + "..."
        lines.append(f"- {item.issue_key}: {snippet}")
        if len(seen) >= 2:
            break

    lines.append(f"Generation reason: {reason}")
    return "\n".join(lines)


def _issue_keys_from_retrieved(retrieved: list[RetrievedItem]) -> list[str]:
    seen: set[str] = set()
    keys: list[str] = []
    for item in retrieved:
        if item.issue_key in seen:
            continue
        seen.add(item.issue_key)
        keys.append(item.issue_key)
    return keys


def _links_from_retrieved(retrieved: list[RetrievedItem]) -> list[str]:
    from ..core.models import BrainChunk

    chunks = [
        BrainChunk(
            chunk_id=item.chunk_id,
            issue_key=item.issue_key,
            source=item.source,
            content=item.content,
            metadata={},
        )
        for item in retrieved
    ]
    scored = [(idx, item.score) for idx, item in enumerate(retrieved)]
    return extract_links_from_chunks(chunks, scored)


def _ticket_links_from_retrieved(retrieved: list[RetrievedItem], jira_base_url: str) -> list[dict[str, str]]:
    seen: set[str] = set()
    tickets: list[dict[str, str]] = []
    for item in retrieved:
        if item.issue_key in seen:
            continue
        seen.add(item.issue_key)
        url = f"{jira_base_url}/browse/{item.issue_key}" if jira_base_url else item.issue_key
        tickets.append({"issue_key": item.issue_key, "url": url})
    return tickets


def _get_embedder(app: FastAPI, provider: str, model: str, ollama_base_url: str):
    key = (provider, model, ollama_base_url if provider == "ollama" else "")
    cache: dict[tuple[str, str, str], Any] = app.state.embedder_cache
    if key in cache:
        return cache[key]

    if provider == "sentence-transformers":
        embedder = Embedder(model_name=model)
    elif provider == "ollama":
        embedder = OllamaEmbedder(model_name=model, base_url=ollama_base_url)
    else:
        raise HTTPException(status_code=400, detail="embed_provider must be 'sentence-transformers' or 'ollama'.")

    cache[key] = embedder
    return embedder


def _get_faiss_resources(app: FastAPI, brain_dir: Path):
    cache: dict[str, tuple[Any, Any, dict[str, Any]]] = app.state.faiss_cache
    key = str(brain_dir.resolve())
    if key in cache:
        return cache[key]

    chunks_path = brain_dir / "brain.metadata.json"
    index_meta_path = brain_dir / "brain.index.meta.json"
    index_path = brain_dir / "brain.index"

    index = load_faiss_index(index_path)
    chunks = load_chunks_metadata(chunks_path)
    index_meta = load_index_metadata(index_meta_path)
    cache[key] = (index, chunks, index_meta)
    return cache[key]


def _get_chroma_collection(app: FastAPI, brain_dir: Path, collection_name: str):
    cache: dict[tuple[str, str], Any] = app.state.chroma_collection_cache
    key = (str(brain_dir.resolve()), collection_name)
    if key in cache:
        return cache[key]

    try:
        import chromadb
        from chromadb.config import Settings
    except ImportError as exc:
        raise RuntimeError("chromadb is required for Chroma retrieval.") from exc

    chroma_dir = brain_dir / "chroma"
    if not chroma_dir.exists():
        raise FileNotFoundError(f"Chroma directory not found: {chroma_dir}")

    client = chromadb.PersistentClient(
        path=str(chroma_dir),
        settings=Settings(anonymized_telemetry=False),
    )
    cache[key] = client.get_collection(name=collection_name)
    return cache[key]


def _query_chroma_collection(collection, query_vector: list[float], top_k: int) -> list[tuple[Any, float]]:
    result = collection.query(
        query_embeddings=[query_vector],
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )

    documents = (result.get("documents") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]

    from ..core.models import BrainChunk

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
