# Project Guidelines

## Overview
- This repository is a Python 3.10+ CLI for fetching Jira issues and building local retrieval artifacts for local chat/query.
- Keep changes aligned with the existing pipeline: fetch, normalize, chunk, embed, index, and query/chat.

## Code Style
- Keep code simple, explicit, and typed where practical.
- Follow the existing module boundaries under `src/local_jira_brain/`.
- Prefer small focused functions over broad utility layers.
- Avoid adding dependencies unless the current stack cannot solve the problem cleanly.

## Build and Test
- Install development dependencies with `pip install -e .[dev]` inside the local virtual environment.
- Run focused checks first when possible, then `pytest` for broader validation.
- Keep Ruff compatibility in mind when editing Python files.

## Data and Security
- Treat `.env`, Jira credentials, and ticket content as sensitive.
- Do not expose secrets or copy private data into docs, tests, or logs.
- Avoid destructive operations on `data/` unless the task explicitly requires regenerating artifacts.
- Preserve traceability between generated outputs and the original Jira issue records.

## Repository Conventions
- Source code lives in `src/local_jira_brain/` and tests live in `tests/`.
- CLI behavior should remain clear and stable unless a task explicitly changes it.
- Prefer deterministic data processing over prompt-only behavior for ingestion, chunking, and indexing.
- Update README or usage docs when a change alters commands, outputs, or expected setup.
