from __future__ import annotations

from local_jira_brain.core.config import Settings
from local_jira_brain.core.models import JiraIssue
from local_jira_brain.jira.client import JiraClient


def fetch_issues(
    settings: Settings,
    jql: str,
    max_results: int,
    include_epic_children: bool,
    epic_children_max_results: int,
) -> list[JiraIssue]:
    client = JiraClient(
        base_url=settings.jira_base_url,
        email=settings.jira_email,
        api_token=settings.jira_api_token,
    )

    project_key_for_access = settings.jira_project_key if not jql.strip() else _extract_project_key_from_jql(jql)
    client.validate_access(project_key=project_key_for_access)

    issues = client.search_issues(jql, max_results=max_results)

    if include_epic_children and issues:
        epic_keys = sorted({issue.key for issue in issues if issue.issue_type.lower() == "epic"})
        if epic_keys:
            by_key = {issue.key: issue for issue in issues}
            for epic_key in epic_keys:
                for child_issue in client.get_epic_children(epic_key, max_results=epic_children_max_results):
                    by_key.setdefault(child_issue.key, child_issue)
            issues = list(by_key.values())

    return issues


def _extract_project_key_from_jql(jql: str) -> str | None:
    import re

    match = re.search(r"\bproject\s*=\s*([A-Za-z][A-Za-z0-9_\-]*)", jql, flags=re.IGNORECASE)
    if not match:
        return None
    return match.group(1)
