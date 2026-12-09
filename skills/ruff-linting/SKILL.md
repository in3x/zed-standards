---
name: ruff-linting
description: Python linting and formatting with /home/eric/.local/bin/ruff.
---

# Ruff Linting & Formatting

## Execution Rules
- Always invoke Ruff via `/home/eric/.local/bin/ruff`. Do not invoke bare `ruff`.
- Run in a fresh Mistral Small 4 thread after Python changes or while draining `STANDARDS-QUEUE.md`.

## Standard Pass
```bash
/home/eric/.local/bin/ruff check --fix .
/home/eric/.local/bin/ruff format .
```

## Verification
- If `check --fix` leaves unfixable diagnostics, fix them at the root cause rather than suppressing rules blindly.
- Re-run `/home/eric/.local/bin/ruff check .` after edits so the working copy is clean before `"mark it"`.
