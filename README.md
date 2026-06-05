# local-jira-brain

Local Jira assistant: fetches Jira tickets (read-only), builds a local index, and serves a local chat API/UI.

## Quick start (2 commands)

1. Install Python dependencies:

```bash
make install-deps
```

2. Run everything locally (clean data + fetch + rebuild + API):

```bash
make run-local
```

Then open:

- `http://127.0.0.1:8000/demo`

## Required setup

### 1) Jira credentials

Create `.env` (or copy `.env.example`) with:

- `JIRA_BASE_URL`
- `JIRA_EMAIL`
- `JIRA_API_TOKEN`
- `JIRA_PROJECT_KEY`

### 2) Ollama (local)

Install Ollama (macOS):

```bash
brew install --cask ollama
```

Start Ollama service:

```bash
ollama serve
```

Download required chat model:

```bash
ollama pull qwen2.5:1.5b
```

Optional (if you switch to Ollama embeddings in Makefile vars):

```bash
ollama pull nomic-embed-text
```

## Make commands

- `make install-deps`: creates `.venv` and installs project dependencies.
- `make fetch`: only fetch Jira tickets into `data/issues.jsonl`.
- `make clean-data`: removes all local artifacts under `data/`.
- `make clean-index`: removes current local index in `data/brain`.
- `make run-server`: starts API with current index (does not rebuild index).
- `make run-local`: runs the full pipeline (clean data, fetch, rebuild index, and server).

## Default profile

The repository now uses an **ULTRA_FAST** default profile out of the box:

- Chat model: `qwen2.5:1.5b`
- Retrieval: `top_k=1`
- Short generation for speed-first responses
- Fast timeout with retrieval fallback if Ollama is still warming up

If you change model settings, restart API with:

```bash
make run-server
```

## Useful overrides

Use Make vars only when needed:

```bash
make fetch JQL="project = CP2026 ORDER BY updated DESC" MAX_RESULTS=1000
make run-local CHAT_MODEL=qwen2.5:1.5b HOST=127.0.0.1 PORT=8000
```
