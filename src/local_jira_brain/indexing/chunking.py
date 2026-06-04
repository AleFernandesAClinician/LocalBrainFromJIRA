from __future__ import annotations

from ..core.models import BrainChunk, JiraIssue


def issue_to_chunks(issue: JiraIssue, chunk_size: int = 1200, overlap: int = 200) -> list[BrainChunk]:
    blocks: list[tuple[str, str]] = [
        (
            "ticket",
            "\n".join(
                [
                    f"KEY: {issue.key}",
                    f"SUMMARY: {issue.summary}",
                    f"TYPE: {issue.issue_type}",
                    f"EPIC_KEY: {issue.epic_key}",
                    f"PARENT_KEY: {issue.parent_key}",
                    f"STATUS: {issue.status}",
                    f"CREATED: {issue.created.isoformat() if issue.created else ''}",
                    f"UPDATED: {issue.updated.isoformat() if issue.updated else ''}",
                    f"REPORTER: {issue.reporter}",
                    f"ASSIGNEE: {issue.assignee}",
                    f"LABELS: {', '.join(issue.labels)}",
                    f"DESCRIPTION:\n{issue.description}",
                ]
            ),
        )
    ]

    for idx, comment in enumerate(issue.comments, start=1):
        blocks.append(
            (
                f"comment-{idx}",
                "\n".join(
                    [
                        f"ISSUE: {issue.key}",
                        f"COMMENT_ID: {comment.id}",
                        f"AUTHOR: {comment.author}",
                        f"CREATED: {comment.created}",
                        f"BODY:\n{comment.body}",
                    ]
                ),
            )
        )

    result: list[BrainChunk] = []
    for source, text in blocks:
        result.extend(_split_text(issue_key=issue.key, source=source, text=text, chunk_size=chunk_size, overlap=overlap))
    return result


def _split_text(issue_key: str, source: str, text: str, chunk_size: int, overlap: int) -> list[BrainChunk]:
    text = text.strip()
    if not text:
        return []

    chunks: list[BrainChunk] = []
    start = 0
    idx = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        content = text[start:end].strip()
        if content:
            chunks.append(
                BrainChunk(
                    chunk_id=f"{issue_key}:{source}:{idx}",
                    issue_key=issue_key,
                    source=source,
                    content=content,
                    metadata={"start": start, "end": end},
                )
            )
        if end >= len(text):
            break
        start = max(0, end - overlap)
        idx += 1

    return chunks
