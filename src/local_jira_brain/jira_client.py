from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from .models import JiraComment, JiraIssue

logger = logging.getLogger(__name__)


class JiraClientError(RuntimeError):
    pass


class JiraClient:
    def __init__(self, base_url: str, email: str, api_token: str, timeout_seconds: int = 30) -> None:
        if not base_url or not email or not api_token:
            raise JiraClientError("Jira credentials are missing. Check environment variables.")

        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()
        self.session.auth = (email, api_token)
        self.session.headers.update({"Accept": "application/json"})

    @retry(
        retry=retry_if_exception_type(requests.RequestException),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        stop=stop_after_attempt(4),
        reraise=True,
    )
    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        response = self.session.get(url, params=params, timeout=self.timeout_seconds)
        response.raise_for_status()
        return response.json()

    @retry(
        retry=retry_if_exception_type(requests.RequestException),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        stop=stop_after_attempt(4),
        reraise=True,
    )
    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        response = self.session.post(url, json=payload, timeout=self.timeout_seconds)
        response.raise_for_status()
        return response.json()

    def search_issues(self, jql: str, max_results: int = 500) -> list[JiraIssue]:
        start_at = 0
        next_page_token: str | None = None
        page_size = 50
        collected: list[JiraIssue] = []

        fields = [
            "summary",
            "description",
            "comment",
        ]

        while len(collected) < max_results:
            payload = self._search_page(
                jql=jql,
                max_results=min(page_size, max_results - len(collected)),
                fields=fields,
                next_page_token=next_page_token,
                start_at=start_at,
            )
            issues = payload.get("issues", [])
            if not issues:
                break

            for issue in issues:
                collected.append(self._parse_issue(issue))

            start_at += len(issues)
            next_page_token = payload.get("nextPageToken")
            logger.info("Fetched %s issues so far", len(collected))

            if payload.get("isLast") is True:
                break
            if payload.get("total") is not None and start_at >= payload.get("total", 0):
                break
            if payload.get("total") is None and not next_page_token:
                break

        return collected

    def _search_page(
        self,
        jql: str,
        max_results: int,
        fields: list[str],
        next_page_token: str | None,
        start_at: int,
    ) -> dict[str, Any]:
        try:
            # Enhanced search endpoint with cursor pagination.
            params: dict[str, Any] = {
                "jql": jql,
                "maxResults": max_results,
                "fields": ",".join(fields),
            }
            if next_page_token:
                params["nextPageToken"] = next_page_token
            return self._get("/rest/api/3/search/jql", params=params)
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response is not None else None
            if status_code in {404, 410}:
                # Legacy fallback for tenants still on the classic search endpoint.
                return self._get(
                    "/rest/api/3/search",
                    params={
                        "jql": jql,
                        "startAt": start_at,
                        "maxResults": max_results,
                        "fields": ",".join(fields),
                    },
                )
            raise

    def _parse_issue(self, issue: dict[str, Any]) -> JiraIssue:
        fields = issue.get("fields", {})

        comments = []
        comment_entries = fields.get("comment", {}).get("comments", [])
        for comment in comment_entries:
            author = ((comment.get("author") or {}).get("displayName") or "unknown").strip()
            comments.append(
                JiraComment(
                    id=str(comment.get("id", "")),
                    author=author,
                    created=_parse_datetime(comment.get("created")),
                    body=_extract_text(comment.get("body")),
                )
            )

        return JiraIssue(
            key=issue.get("key", ""),
            summary=fields.get("summary") or "",
            description=_extract_text(fields.get("description")),
            issue_type=((fields.get("issuetype") or {}).get("name") or ""),
            status=((fields.get("status") or {}).get("name") or ""),
            reporter=((fields.get("reporter") or {}).get("displayName") or ""),
            assignee=((fields.get("assignee") or {}).get("displayName") or ""),
            labels=fields.get("labels") or [],
            created=_parse_datetime(fields.get("created")),
            updated=_parse_datetime(fields.get("updated")),
            comments=comments,
            raw=issue,
        )


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        if value.endswith("Z"):
            value = value.replace("Z", "+00:00")
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _extract_text(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    # Jira Cloud often stores rich text in Atlassian Document Format.
    if isinstance(value, dict):
        return _extract_text(value.get("content", []))

    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
                nested = item.get("content")
                if nested:
                    nested_text = _extract_text(nested)
                    if nested_text:
                        parts.append(nested_text)
            elif isinstance(item, str) and item.strip():
                parts.append(item.strip())
        return "\n".join([p for p in parts if p]).strip()

    return str(value)
