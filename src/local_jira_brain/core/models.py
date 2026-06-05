from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class JiraComment(BaseModel):
    id: str
    author: str = "unknown"
    created: datetime | None = None
    body: str = ""


class JiraIssue(BaseModel):
    key: str
    summary: str = ""
    description: str = ""
    issue_type: str = ""
    epic_key: str = ""
    parent_key: str = ""
    status: str = ""
    reporter: str = ""
    assignee: str = ""
    labels: list[str] = Field(default_factory=list)
    created: datetime | None = None
    updated: datetime | None = None
    comments: list[JiraComment] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class BrainChunk(BaseModel):
    chunk_id: str
    issue_key: str
    source: str
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
