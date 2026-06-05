from __future__ import annotations

from pathlib import Path

import typer

from .core.config import load_settings
from .core.logging import configure_logging
from .ingest import save_issues_jsonl
from .pipeline.chat import ask_from_local_index
from .pipeline.fetch import fetch_issues as fetch_issues_pipeline
from .pipeline.index import build_index_from_issues_file
from .server.api import create_app

app = typer.Typer(help="Build a local AI brain from Jira tickets")


@app.command()
def fetch(
    env_file: str | None = typer.Option(None, help="Path to .env file"),
    jql: str | None = typer.Option(None, help="Override JQL query"),
    out_file: Path = typer.Option(Path("data/issues.jsonl"), help="Where to write issue JSONL"),
    max_results: int = typer.Option(100, min=1, max=1000, help="Max issues to fetch"),
    include_epic_children: bool = typer.Option(
        True,
        "--include-epic-children/--no-include-epic-children",
        help="Expand epic issues by fetching child tickets.",
    ),
    epic_children_max_results: int = typer.Option(
        200,
        min=1,
        max=1000,
        help="Max child tickets fetched per epic.",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    configure_logging(verbose)
    settings = load_settings(env_file)

    query = jql or f'project = "{settings.jira_project_key}" ORDER BY updated DESC'

    issues = fetch_issues_pipeline(
        settings=settings,
        jql=query,
        max_results=max_results,
        include_epic_children=include_epic_children,
        epic_children_max_results=epic_children_max_results,
    )

    out_file.parent.mkdir(parents=True, exist_ok=True)
    save_issues_jsonl(issues, out_file)
    typer.echo(f"Fetched {len(issues)} issues into {out_file}")


@app.command("build-index")
def build_index(
    in_file: Path = typer.Option(Path("data/issues.jsonl"), help="Input issues JSONL"),
    output_dir: Path = typer.Option(Path("data/brain"), help="Output directory for artifacts"),
    backend: str = typer.Option("chroma", help="Index backend: chroma|faiss"),
    collection_name: str = typer.Option("jira_tickets", help="Chroma collection name"),
    chunk_size: int = typer.Option(1200, min=200, max=4000),
    overlap: int = typer.Option(150, min=0, max=800),
    embedding_provider: str = typer.Option(
        "sentence-transformers",
        help="Embedding provider: sentence-transformers|ollama",
    ),
    model_name: str = typer.Option(
        "sentence-transformers/all-MiniLM-L6-v2",
        help="Embedding model name",
    ),
    ollama_base_url: str = typer.Option("http://127.0.0.1:11434", help="Local Ollama base URL"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    configure_logging(verbose)
    chunk_count = build_index_from_issues_file(
        in_file=in_file,
        output_dir=output_dir,
        backend=backend,
        collection_name=collection_name,
        chunk_size=chunk_size,
        overlap=overlap,
        embedding_provider=embedding_provider,
        model_name=model_name,
        ollama_base_url=ollama_base_url,
    )
    typer.echo(f"Indexed {chunk_count} chunks in {output_dir}")


@app.command()
def ask(
    question: str = typer.Argument(..., help="Question about your Jira knowledge base"),
    brain_dir: Path = typer.Option(Path("data/brain"), help="Directory with index artifacts"),
    backend: str = typer.Option("chroma", help="Index backend: chroma|faiss"),
    collection_name: str = typer.Option("jira_tickets", help="Chroma collection name"),
    top_k: int = typer.Option(1, min=1, max=20),
    embed_provider: str = typer.Option("sentence-transformers", help="sentence-transformers|ollama"),
    embed_model: str = typer.Option(
        "sentence-transformers/all-MiniLM-L6-v2",
        help="Embedding model",
    ),
    chat_model: str = typer.Option("qwen2.5:1.5b", help="Local Ollama model for response generation"),
    ollama_base_url: str = typer.Option("http://127.0.0.1:11434", help="Local Ollama base URL"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    configure_logging(verbose)

    answer, issue_keys, links = ask_from_local_index(
        question=question,
        brain_dir=brain_dir,
        backend=backend,
        collection_name=collection_name,
        top_k=top_k,
        embed_provider=embed_provider,
        embed_model=embed_model,
        chat_model=chat_model,
        ollama_base_url=ollama_base_url,
    )

    typer.echo("\nAnswer:\n")
    typer.echo(answer)

    if issue_keys:
        typer.echo("\nIssue keys used:")
        for key in issue_keys:
            typer.echo(f"- {key}")

    if links:
        typer.echo("\nLinks:")
        for link in links:
            typer.echo(f"- {link}")


@app.command("serve-api")
def serve_api(
    brain_dir: Path = typer.Option(Path("data/brain"), help="Directory with local index artifacts"),
    backend: str = typer.Option("chroma", help="Index backend: chroma|faiss"),
    collection_name: str = typer.Option("jira_tickets", help="Chroma collection name"),
    embed_provider: str = typer.Option("sentence-transformers", help="sentence-transformers|ollama"),
    embed_model: str = typer.Option(
        "sentence-transformers/all-MiniLM-L6-v2",
        help="Embedding model",
    ),
    chat_model: str = typer.Option("qwen2.5:1.5b", help="Local Ollama model for response generation"),
    ollama_base_url: str = typer.Option("http://127.0.0.1:11434", help="Local Ollama base URL"),
    host: str = typer.Option("127.0.0.1", help="Bind host"),
    port: int = typer.Option(8000, min=1, max=65535, help="Bind port"),
    preload: bool = typer.Option(True, "--preload/--no-preload", help="Warm up local resources at startup"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    configure_logging(verbose)

    try:
        import uvicorn
    except ImportError as exc:
        raise RuntimeError("uvicorn is required for serve-api command.") from exc

    api_app = create_app(
        brain_dir=brain_dir,
        backend=backend,
        collection_name=collection_name,
        embed_provider=embed_provider,
        embed_model=embed_model,
        chat_model=chat_model,
        ollama_base_url=ollama_base_url,
        preload=preload,
    )
    uvicorn.run(api_app, host=host, port=port)


@app.command()
def sync(
    env_file: str | None = typer.Option(None, help="Path to .env file"),
    jql: str | None = typer.Option(None, help="Override JQL query"),
    issues_file: Path = typer.Option(Path("data/issues.jsonl"), help="Output issues JSONL"),
    output_dir: Path = typer.Option(Path("data/brain"), help="Directory for artifacts"),
    backend: str = typer.Option("chroma", help="Index backend: chroma|faiss"),
    collection_name: str = typer.Option("jira_tickets", help="Chroma collection name"),
    max_results: int = typer.Option(100, min=1, max=1000),
    include_epic_children: bool = typer.Option(
        True,
        "--include-epic-children/--no-include-epic-children",
        help="Expand epic issues by fetching child tickets.",
    ),
    epic_children_max_results: int = typer.Option(
        200,
        min=1,
        max=1000,
        help="Max child tickets fetched per epic.",
    ),
    chunk_size: int = typer.Option(1200, min=200, max=4000),
    overlap: int = typer.Option(150, min=0, max=800),
    embedding_provider: str = typer.Option(
        "sentence-transformers",
        help="Embedding provider: sentence-transformers|ollama",
    ),
    model_name: str = typer.Option(
        "sentence-transformers/all-MiniLM-L6-v2",
        help="Embedding model name",
    ),
    ollama_base_url: str = typer.Option("http://127.0.0.1:11434", help="Local Ollama base URL"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    configure_logging(verbose)
    settings = load_settings(env_file)

    query = jql or f'project = "{settings.jira_project_key}" ORDER BY updated DESC'
    issues = fetch_issues_pipeline(
        settings=settings,
        jql=query,
        max_results=max_results,
        include_epic_children=include_epic_children,
        epic_children_max_results=epic_children_max_results,
    )

    issues_file.parent.mkdir(parents=True, exist_ok=True)
    save_issues_jsonl(issues, issues_file)

    chunk_count = build_index_from_issues_file(
        in_file=issues_file,
        output_dir=output_dir,
        backend=backend,
        collection_name=collection_name,
        chunk_size=chunk_size,
        overlap=overlap,
        embedding_provider=embedding_provider,
        model_name=model_name,
        ollama_base_url=ollama_base_url,
    )

    typer.echo(f"Synced {len(issues)} issues and indexed {chunk_count} chunks.")
