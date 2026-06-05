from __future__ import annotations

from datetime import datetime
import logging
import re
from typing import Any
from urllib.parse import quote

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from ..core.models import JiraComment, JiraIssue

logger = logging.getLogger(__name__)
ISSUE_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]+-\d+$")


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

    def search_issues(self, jql: str, max_results: int = 500) -> list[JiraIssue]:
        start_at = 0
        next_page_token: str | None = None
        page_size = 50
        collected: list[JiraIssue] = []

        fields = self._default_fields()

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

    def validate_access(self, project_key: str | None = None) -> None:
        try:
            self._get("/rest/api/3/myself", params={})
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response is not None else None
            if status_code in {401, 403}:
                raise JiraClientError(
                    "Jira API authentication failed (401/403). Check JIRA_EMAIL and "
                    "JIRA_API_TOKEN in your .env."
                ) from exc
            raise

        if not project_key:
            return

        try:
            self._get(f"/rest/api/3/project/{project_key}", params={})
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response is not None else None
            if status_code in {401, 403, 404}:
                raise JiraClientError(
                    f"API user cannot access project '{project_key}' (HTTP {status_code}). "
                    "Verify project key and Browse Projects permission."
                ) from exc
            raise

    def get_epic_children(self, epic_key: str, max_results: int = 500) -> list[JiraIssue]:
        """Fetch issues that belong to an Epic key.

        Prefers Jira Agile endpoint and falls back to JQL variants for compatibility.
        """
        fields = self._default_fields()
        page_size = 50
        start_at = 0
        collected: list[JiraIssue] = []

        try:
            while len(collected) < max_results:
                payload = self._get(
                    f"/rest/agile/1.0/epic/{quote(epic_key)}/issue",
                    params={
                        "startAt": start_at,
                        "maxResults": min(page_size, max_results - len(collected)),
                        "fields": ",".join(fields),
                    },
                )
                issues = payload.get("issues", [])
                if not issues:
                    break

                for issue in issues:
                    parsed = self._parse_issue(issue)
                    if not parsed.epic_key:
                        parsed.epic_key = epic_key
                    collected.append(parsed)

                start_at += len(issues)
                total = payload.get("total")
                if total is not None and start_at >= total:
                    break
                if len(issues) < page_size:
                    break

            return collected
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response is not None else None
            if status_code not in {400, 404, 405}:
                raise

        jql_variants = [
            f"parentEpic = {epic_key}",
            f'"Epic Link" = {epic_key}',
            f"parent = {epic_key}",
        ]
        for jql in jql_variants:
            try:
                return self.search_issues(jql, max_results=max_results)
            except requests.HTTPError as exc:
                status_code = exc.response.status_code if exc.response is not None else None
                if status_code == 400:
                    continue
                raise

        return []

    @staticmethod
    def _default_fields() -> list[str]:
        return [
            "summary",
            "description",
            "comment",
            "parent",
            "issuetype",
            "status",
            "reporter",
            "assignee",
            "labels",
            "created",
            "updated",
        ]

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
        issue_key = issue.get("key", "")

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
            key=issue_key,
            summary=fields.get("summary") or "",
            description=_extract_text(fields.get("description")),
            issue_type=((fields.get("issuetype") or {}).get("name") or ""),
            epic_key=_extract_epic_key(fields, issue_key),
            parent_key=((fields.get("parent") or {}).get("key") or ""),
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


def _extract_epic_key(fields: dict[str, Any], issue_key: str) -> str:
    issue_type_name = ((fields.get("issuetype") or {}).get("name") or "").strip().lower()
    if issue_type_name == "epic" and issue_key:
        return issue_key

    candidates: list[Any] = [
        fields.get("parentEpic"),
        fields.get("epic"),
        fields.get("Epic Link"),
        fields.get("epic link"),
        fields.get("customfield_10014"),
    ]

    for value in fields.values():
        if isinstance(value, dict) and "epic" in " ".join(value.keys()).lower():
            candidates.append(value)

    for candidate in candidates:
        key = _extract_issue_key(candidate)
        if key:
            return key
    return ""


def _extract_issue_key(value: Any) -> str:
    if isinstance(value, dict):
        for sub_key in ("key", "id", "value"):
            item = value.get(sub_key)
            if isinstance(item, str) and ISSUE_KEY_RE.match(item.strip()):
                return item.strip()
        return ""

    if isinstance(value, str):
        candidate = value.strip()
        if ISSUE_KEY_RE.match(candidate):
            return candidate

    return ""
