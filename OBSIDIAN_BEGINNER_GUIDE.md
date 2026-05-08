# Obsidian Integration Guide for Beginners

This quick guide helps you use your local Jira brain inside Obsidian with a simple, beginner-friendly workflow.

## What you need

- Obsidian installed
- This project already set up
- Your local brain generated with the CLI

## Step 1: Generate your local brain files

From the project root, run:

```bash
source .venv/bin/activate
local-jira-brain sync --max-results 500 --output-dir data/brain
```

This creates:
- `data/brain/brain.md`
- `data/brain/chunks.jsonl`
- `data/brain/brain.index`
- `data/brain/brain.metadata.json`

For Obsidian, `brain.md` is the main file to start with.

## Step 2: Open your vault in Obsidian

You have two easy options:

1. Open the full project folder as a vault.
2. Open only `data/brain` as a dedicated vault.

If you are starting out, option 2 is simpler and cleaner.

## Step 3: Start reading and organizing

- Open `brain.md`.
- Use Obsidian search (`Cmd + O` or search panel) to find issue keys, status, people, and terms.
- Create your own notes that summarize patterns, decisions, and recurring incidents.

Tip: Keep one note called "Daily Learnings" and add short bullets from what you discover.

## Step 4: Create links for better navigation

Obsidian becomes much more useful with internal links.

Examples:

- `[[ABC-123]]` for a ticket note
- `[[Authentication incidents]]` for a topic note

You can create small topic notes and link related tickets manually.

## Step 5: Suggested beginner structure

Inside your vault, use this structure:

- `00 Inbox/` for raw ideas
- `10 Tickets/` for important ticket notes
- `20 Topics/` for themes (auth, payments, infra)
- `30 Playbooks/` for fixes and runbooks

This keeps your knowledge easy to browse over time.

## Step 6: Keep data fresh

Re-run sync daily or weekly:

```bash
source .venv/bin/activate
local-jira-brain sync --max-results 500 --output-dir data/brain
```

Then review changes in Obsidian and update your topic/playbook notes.

## Optional plugins (helpful, not required)

- Dataview: query note metadata
- Kanban: lightweight workflow boards
- Calendar: review notes by day

Start without plugins first. Add them only when your base workflow feels stable.

## Troubleshooting

- If Obsidian does not show files, confirm you opened the correct folder.
- If `brain.md` is missing, run the sync command again and check terminal output.
- If Jira fetch fails, verify `.env` values (`JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT_KEY`).

## Next step (recommended)

When you are ready, add a new command that exports one Markdown file per Jira issue. That improves backlinks and graph view significantly in Obsidian.
