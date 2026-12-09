---
name: repo-logs
description: Manage STANDARDS-QUEUE.md, PROBLEMS-FOR-FUTURE-ME.md, and docs/anti-patterns.md capture, confirmation, and drain workflows.
---

# Repository Tracking Logs

## 1. Short-Horizon Queue (`STANDARDS-QUEUE.md`)
Maintain a temporary top-level `STANDARDS-QUEUE.md` in repository roots for immediate refactors, lint cleanups, and `zed-standards` updates spotted mid-feature.

- **Capture Trigger (`"queue standard: <details>"` or `"sync queue: <details>"`)**:
  - Immediately append a single imperative bullet to `STANDARDS-QUEUE.md` without derailing the active coding task.
- **Drain & Sync Workflow (`"drain the queue"` or `"sync standards"` in a fresh Mistral Small 4 thread)**:
  1. Execute each bullet in `STANDARDS-QUEUE.md` (editing `~/Projects/zed-standards/agents.md` or `~/Projects/zed-standards/skills/` directly—symlinked repos inherit updates automatically; run the `zed-standards` install script only if a target repo is missing its symlinks).
  2. Run `/home/eric/.local/bin/ruff check --fix .` and `/home/eric/.local/bin/ruff format .` if Python files changed.
  3. Clear completed bullets from `STANDARDS-QUEUE.md` (delete the file if empty) before running `"mark it"`.
  4. If `~/Projects/zed-standards` was modified, run `"mark it"` inside `~/Projects/zed-standards` so central standards changes are sealed in `jj`.

## 2. Deferred Technical Debt (`PROBLEMS-FOR-FUTURE-ME.md`)
Maintain a top-level `PROBLEMS-FOR-FUTURE-ME.md` in repository roots for non-immediate issues, deferred technical debt, transition cleanups, and future architectural tasks.

- **Entry Format**:
  1. **Dated Entries**: Mark every entry with its creation date (`YYYY-MM-DD`).
  2. **Context & Triggers**: State the problem, why it is deferred (for example, a backward-compatibility transition window), and the trigger or criteria for resolving or deleting it.
- **Triggers**:
  - **Explicit (`"problem for future me: <details>"` or `"defer to future me: <details>"`)**: Immediately append the dated entry to `PROBLEMS-FOR-FUTURE-ME.md`.
  - **Ambiguous / Thinking Out Loud**: Do not log silently. Ask: *"Would you like me to log that in `PROBLEMS-FOR-FUTURE-ME.md`?"*

## 3. Anti-Pattern Documentation (`docs/anti-patterns.md`)
Maintain `docs/anti-patterns.md` alongside design and architecture specs to record rejected patterns, architectural traps, and false assumptions.

- **Format**: Document **The Anti-Pattern**, **Why It Fails / Root Cause**, and **The Approved Pattern / Alternative**. Use `---` dividers and `### N. Title` headings.
- **Triggers**:
  - **Explicit (`"Anti-pattern: <description>"`)**: Synthesize and record the entry directly.
  - **Conversational (`"That is an anti-pattern"` or `"This is an anti-pattern"`)**:
    1. Infer the anti-pattern, its failure mode, and the approved alternative from the preceding conversation.
    2. Present the draft entry to the operator and ask for confirmation before saving it to `docs/anti-patterns.md`.
