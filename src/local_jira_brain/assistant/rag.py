from __future__ import annotations

import re

from ..core.models import BrainChunk


_URL_RE = re.compile(r"https?://[^\s)\]>]+")


def collect_context(chunks: list[BrainChunk], scored_indices: list[tuple[int, float]]) -> str:
    lines: list[str] = []
    for rank, (idx, score) in enumerate(scored_indices, start=1):
        chunk = chunks[idx]
        lines.extend(
            [
                f"[DOC {rank}]",
                f"issue_key: {chunk.issue_key}",
                f"chunk_id: {chunk.chunk_id}",
                f"source: {chunk.source}",
                f"score: {score:.4f}",
                chunk.content,
                "",
            ]
        )
    return "\n".join(lines).strip()


def extract_links_from_chunks(chunks: list[BrainChunk], scored_indices: list[tuple[int, float]]) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()
    for idx, _ in scored_indices:
        chunk = chunks[idx]
        for url in _URL_RE.findall(chunk.content):
            if url in seen:
                continue
            seen.add(url)
            links.append(url)
    return links


def unique_issue_keys(chunks: list[BrainChunk], scored_indices: list[tuple[int, float]]) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()
    for idx, _ in scored_indices:
        issue_key = chunks[idx].issue_key
        if issue_key in seen:
            continue
        seen.add(issue_key)
        keys.append(issue_key)
    return keys


def build_answer_messages(question: str, context: str) -> list[dict[str, str]]:
    system_prompt = (
        "You answer questions about Jira tickets using only the retrieved context. "
        "If the context is insufficient, say clearly what is missing. "
        "Always include concise evidence references using [DOC n] tags. "
        "When the user asks for changes over time, summarize by date and status transitions if available. "
        "Use human-friendly language and provide a short bullet list of the main tickets involved. "
        "If links are present in context, include them in the answer."
    )

    user_prompt = (
        f"Question:\n{question}\n\n"
        "Retrieved context:\n"
        f"{context}\n\n"
        "Return a concise, factual answer grounded in the context above."
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
