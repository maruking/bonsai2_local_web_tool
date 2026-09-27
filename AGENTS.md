<!-- MARU common-ai-development template v1 -->
# Common Agent Rules

This file is the project-root `AGENTS.md`. It applies to work in this repository. Direct instructions from ★maru take precedence.

## Read order

1. Read this `AGENTS.md`.
2. Read `PROJECT_CONTEXT.md` for this project's architecture and runtime.
3. Read the active Step YAML under `project_control/steps/` when Step Tracker is in use.
4. Read only the documents needed for the task.
5. Consult Shared Knowledge only when relevant and available.

Do not load every project document on every task. Do not use an `AGENTS.md` under a document archive as the project's agent rules.

## Work and data safety

- Inspect the current Git branch and working tree before editing. Preserve unexplained changes.
- Keep source assets, models, workflows, user documents, and existing records intact unless ★maru explicitly requests a change.
- Prefer focused reads, small edits, and deterministic local tools. Avoid whole-drive scans, unnecessary model hashes, and LLM calls for exact filesystem work.
- Use the project's existing architecture and tests. Run the smallest meaningful validation for the change.
- Keep project-specific paths, architecture, and runtime details in `PROJECT_CONTEXT.md`, not in this common file.

## Git and remote

- Create a local commit after implementation and validation when the task calls for code changes.
- Do not create a hosted remote repository, push, publish, or open a PR without ★maru's instruction.
- Do not change an existing remote URL without a reviewed project bootstrap action.

## Step status

- Record implementation completion as `VERIFY`. Do not mark your own work `DONE`.
- Move a prior `VERIFY` Step to `DONE` only after ★maru accepts it and starts the next Step.

This file is a real file, not a symbolic link. Template updates require preview and ★maru approval; never overwrite it automatically.
