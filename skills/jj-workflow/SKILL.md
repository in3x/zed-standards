---
name: jj-workflow
description: Jujutsu (jj) inspection rules and "mark it", "record it", "ship it", "land it", and "bookmark and push" shorthand workflows.
---

# Jujutsu (`jj`) Workflow

## Core Rules
- Use Jujutsu (`jj`) as the default VCS tool rather than raw `git`.
- Always pass `--no-pager` (or set `PAGER=cat`) for read-only Jujutsu commands (`jj --no-pager status`, `jj --no-pager log`, `jj --no-pager diff`) so interactive pagers do not hang.
- Run `jj` locally inside WSL on the canonical repository only; never run `jj` over SSH on remote test hosts.
- Describe working copy revisions with clear, concise messages in the imperative mood.
- Do not commit changes or modify remote state unless explicitly instructed.

## Workflow Shorthand

### `"mark it"` or `"record it"`
1. Inspect changes: `jj --no-pager status` and `jj --no-pager diff --stat`
2. Describe the active change: `jj describe -m "<message>"`
3. Seal the revision and open a fresh working copy: `jj new`
4. Advance tracking bookmark to the sealed revision: `jj bookmark set <branch> -r @-` (defaulting to `main`)

### `"ship it"`, `"land it"`, or `"bookmark and push"`
1. Inspect changes: `jj --no-pager status` and `jj --no-pager diff --stat`
2. Describe the active change: `jj describe -m "<message>"`
3. Seal the revision and open a fresh working copy: `jj new`
4. Advance tracking bookmark to the sealed revision: `jj bookmark set <branch> -r @-` (defaulting to `main`)
5. Push updated bookmark and commits to remote: `jj git push --remote origin --bookmark <branch>` (defaulting to `main`)

---
name: jj-workflow
description: Jujutsu (jj) inspection rules and "mark it", "record it", "ship it", "land it", and "bookmark and push" shorthand workflows.
---

# Jujutsu (`jj`) Workflow

## Core Rules
- Use Jujutsu (`jj`) as the default VCS tool rather than raw `git`.
- Always pass `--no-pager` (or set `PAGER=cat`) for read-only Jujutsu commands (`jj --no-pager status`, `jj --no-pager log`, `jj --no-pager diff`) so interactive pagers do not hang.
- Run `jj` locally inside WSL on the canonical repository only; never run `jj` over SSH on remote test hosts.
- Describe working copy revisions with clear, concise messages in the imperative mood.
- Do not commit changes or modify remote state unless explicitly instructed.

## Workflow Shorthand

### `"mark it"` or `"record it"`
1. Inspect changes: `jj --no-pager status` and `jj --no-pager diff --stat`
2. Describe the active change: `jj describe -m "<message>"`
3. Seal the revision and open a fresh working copy: `jj new`
4. Advance tracking bookmark to the sealed revision: `jj bookmark set <branch> -r @-` (defaulting to `main`)

### `"ship it"`, `"land it"`, or `"bookmark and push"`
1. Inspect changes: `jj --no-pager status` and `jj --no-pager diff --stat`
2. Describe the active change: `jj describe -m "<message>"`
3. Seal the revision and open a fresh working copy: `jj new`
4. Advance tracking bookmark to the sealed revision: `jj bookmark set <branch> -r @-` (defaulting to `main`)
5. Push updated bookmark and commits to remote: `jj git push --remote origin --bookmark <branch>` (defaulting to `main`)

- When instructed to **`"sync it"`** or **`"pull it"`** (defaulting `<branch>` to `main`):
  1. Inspect current working copy state: `jj --no-pager status`
  2. Fetch latest commits from `origin`: `jj git fetch`
  3. Rebase current working copy (`@`) onto the updated remote branch: `jj rebase -d <branch>@origin`
  4. Align local tracking bookmark with remote: `jj bookmark set <branch> -r <branch>@origin`
  5. Confirm clean state: `jj --no-pager log -r 'ancestors(@, 5)'`
