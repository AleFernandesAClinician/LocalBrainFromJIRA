from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from .config import load_settings
from .embeddings import Embedder
from .ingest import build_chunks_from_issues, load_issues_jsonl, save_issues_jsonl
from .index_store import save_chunks_jsonl, save_faiss_index, save_markdown_brain
from .jira_client import JiraClient
from .logging import configure_logging

app = typer.Typer(help="Build a local AI brain from Jira tickets.")
console = Console()


@app.command()
def fetch(
    jql: str = typer.Option("", help="Custom JQL. If empty, uses project key from .env."),
    max_results: int = typer.Option(500, min=1, max=5000),
    out_file: Path = typer.Option(Path("data/issues.jsonl")),
    env_file: str | None = typer.Option(None),
    verbose: bool = typer.Option(False),
) -> None:
    """Fetch old Jira tickets and comments into a local JSONL file."""
    configure_logging(verbose)
    settings = load_settings(env_file)

    final_jql = jql.strip() or f"project = {settings.jira_project_key} ORDER BY created ASC"
    if not settings.jira_project_key and not jql.strip():
        raise typer.BadParameter("Set JIRA_PROJECT_KEY in .env or provide --jql.")

    client = JiraClient(
        base_url=settings.jira_base_url,
        email=settings.jira_email,
        api_token=settings.jira_api_token,
    )

    console.print(f"[cyan]Fetching issues with JQL:[/cyan] {final_jql}")
    issues = client.search_issues(final_jql, max_results=max_results)
    save_issues_jsonl(issues, out_file)
    console.print(f"[green]Saved {len(issues)} issues to {out_file}[/green]")


@app.command()
def build(
    in_file: Path = typer.Option(Path("data/issues.jsonl")),
    output_dir: Path = typer.Option(Path("data/brain")),
    chunk_size: int = typer.Option(1200, min=200, max=5000),
    overlap: int = typer.Option(200, min=0, max=1000),
    with_embeddings: bool = typer.Option(True),
    model_name: str = typer.Option("sentence-transformers/all-MiniLM-L6-v2"),
    verbose: bool = typer.Option(False),
) -> None:
    """Build local-brain artifacts from previously fetched Jira issues."""
    configure_logging(verbose)

    if not in_file.exists():
        raise typer.BadParameter(f"Input file not found: {in_file}")

    issues = load_issues_jsonl(in_file)
    chunks = build_chunks_from_issues(issues, chunk_size=chunk_size, overlap=overlap)

    output_dir.mkdir(parents=True, exist_ok=True)
    chunks_file = output_dir / "chunks.jsonl"
    markdown_file = output_dir / "brain.md"

    save_chunks_jsonl(chunks, chunks_file)
    save_markdown_brain(chunks, markdown_file)
    console.print(f"[green]Saved {len(chunks)} chunks.[/green]")

    if with_embeddings:
        console.print("[cyan]Generating embeddings and FAISS index...[/cyan]")
        embedder = Embedder(model_name=model_name)
        vectors = embedder.encode([chunk.content for chunk in chunks])
        save_faiss_index(vectors, chunks, output_dir)
        console.print("[green]Saved FAISS index + metadata.[/green]")

    console.print(f"[bold green]Local brain ready in {output_dir}[/bold green]")


@app.command()
def sync(
    jql: str = typer.Option("", help="Custom JQL. If empty, uses project key from .env."),
    max_results: int = typer.Option(500, min=1, max=5000),
    output_dir: Path = typer.Option(Path("data/brain")),
    with_embeddings: bool = typer.Option(True),
    env_file: str | None = typer.Option(None),
    verbose: bool = typer.Option(False),
) -> None:
    """Fetch issues from Jira and build the local brain in one command."""
    configure_logging(verbose)
    tmp_issues = output_dir.parent / "issues.jsonl"

    fetch(jql=jql, max_results=max_results, out_file=tmp_issues, env_file=env_file, verbose=verbose)
    build(in_file=tmp_issues, output_dir=output_dir, with_embeddings=with_embeddings, verbose=verbose)


if __name__ == "__main__":
    app()
