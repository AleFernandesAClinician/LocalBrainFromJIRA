from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


@dataclass(slots=True)
class Settings:
    jira_base_url: str
    jira_email: str
    jira_api_token: str
    jira_project_key: str
    output_dir: Path = Path("./data")


def load_settings(env_file: str | None = None) -> Settings:
    if env_file:
        load_dotenv(env_file)
    else:
        load_dotenv()

    return Settings(
        jira_base_url=os.getenv("JIRA_BASE_URL", "").rstrip("/"),
        jira_email=os.getenv("JIRA_EMAIL", ""),
        jira_api_token=os.getenv("JIRA_API_TOKEN", ""),
        jira_project_key=os.getenv("JIRA_PROJECT_KEY", ""),
        output_dir=Path(os.getenv("LOCAL_BRAIN_OUTPUT_DIR", "./data")),
    )
