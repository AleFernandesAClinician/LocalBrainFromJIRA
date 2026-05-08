# local-jira-brain

Python project to connect to Jira, read old tickets and comments, and generate a local brain that can be used with AI tools such as GitHub Copilot.

## Feasibility

Yes, it is viable. This project generates local artifacts:
- `issues.jsonl`: normalized raw tickets.
- `chunks.jsonl`: chunked text for retrieval.
- `brain.md`: readable knowledge base.
- `brain.index` + `brain.metadata.json`: FAISS vector index for local RAG.

## Requirements

- Python 3.10+
- Jira Cloud credentials (email + API token)

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

For development and tests:

```bash
pip install -e .[dev]
```

## Configuration

1. Copy `.env.example` to `.env`
2. Fill in your variables:
   - `JIRA_BASE_URL`
   - `JIRA_EMAIL`
   - `JIRA_API_TOKEN`
   - `JIRA_PROJECT_KEY`

## Usage

### 1) Fetch historical tickets

```bash
local-jira-brain fetch --max-results 500
```

Optionally with custom JQL:

```bash
local-jira-brain fetch --jql "project = CP2025 ORDER BY updated DESC" --max-results 2000
```

### 2) Build local brain

```bash
local-jira-brain build --in-file data/issues.jsonl --output-dir data/brain
```

### 3) Full pipeline

```bash
local-jira-brain sync --max-results 500 --output-dir data/brain
```

Disable embeddings (lighter):

```bash
local-jira-brain sync --with-embeddings false
```

## Copilot integration

You can use `data/brain/brain.md` and `data/brain/chunks.jsonl` as local context for prompts, and `brain.index` for a local RAG flow in helper scripts.

## Obsidian integration (beginner guide)

If you want a beginner-friendly setup for Obsidian, read:

- [OBSIDIAN_BEGINNER_GUIDE.md](OBSIDIAN_BEGINNER_GUIDE.md)

## Tests

```bash
pytest
```

## Current limitations

- Simplified Jira ADF parser.
- Does not include advanced deduplication or re-ranking.
- Does not yet implement an MCP server; this can be added as a next step.
