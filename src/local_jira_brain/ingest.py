from __future__ import annotations

import json
from pathlib import Path

from .core.models import BrainChunk, JiraIssue
from .indexing.chunking import issue_to_chunks


def save_issues_jsonl(issues: list[JiraIssue], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for issue in issues:
            f.write(issue.model_dump_json() + "\n")


def load_issues_jsonl(path: Path) -> list[JiraIssue]:
    issues: list[JiraIssue] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            issues.append(JiraIssue.model_validate(json.loads(line)))
    return issues


def build_chunks_from_issues(issues: list[JiraIssue], chunk_size: int = 1200, overlap: int = 200) -> list[BrainChunk]:
    chunks: list[BrainChunk] = []
    for issue in issues:
        chunks.extend(issue_to_chunks(issue, chunk_size=chunk_size, overlap=overlap))
    return chunks
