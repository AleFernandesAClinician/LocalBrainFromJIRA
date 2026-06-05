---
description: "Use when handling secrets, Jira credentials, local artifacts, exported ticket content, shell commands, data generation, or any change that could affect safe operation of this project. Keywords: security, secrets, credentials, .env, Jira token, data safety, safe commands."
name: "Project Security Instructions"
applyTo: ["**/.env", "**/.env.*", "src/**/*.py", "tests/**/*.py", "README.md"]
---
# Security Instructions

- Treat `.env`, Jira API tokens, email addresses, and ticket content as sensitive. Never paste real secrets into code, tests, docs, logs, or examples.
- Prefer `.env.example` for configuration examples and keep placeholders non-sensitive.
- Do not print or store full credentials in terminal commands, fixtures, or debugging output.
- Avoid destructive shell commands against `data/` unless the task explicitly requires regeneration or cleanup.
- Keep file writes scoped to the requested output paths. Do not overwrite user data or generated vault content without a clear reason.
- When adding network behavior, keep it explicit, documented, and minimal. Do not send repository data to third-party services by default.
- If a change affects retrieval artifacts such as chunks or indexes, preserve traceability back to the source issue records.
- Prefer local processing and redaction-aware logging when working with Jira issue bodies or comments.
- For tests and examples, use synthetic values and avoid copying real ticket text unless the repository already includes sanitized samples for that purpose.
- If a task requires revealing or entering a real secret, require the developer to supply it directly in their own environment rather than embedding it in the workspace.