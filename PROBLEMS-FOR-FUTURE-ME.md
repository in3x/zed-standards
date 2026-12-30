# Problems for Future Me

This file tracks deferred technical debt, transition migrations, and future cleanups for `zed-standards`.

---

### [2026-12-08] Remove Legacy Migration Checks for `.agents/skills` Symlink

- **Issue**: `install.sh` currently contains legacy detection and migration logic for upgrading `.agents/skills` from a real directory of individual symlinks to a single directory symlink (`.agents/skills -> zed-standards/skills`).
- **Why Deferred**: Repositories are echoed across multiple workstations and test hosts that haven't all executed the new `install.sh` yet.
- **Action for Future Me**: Once all active repositories and mirrored machines have been migrated to the single directory symlink model, simplify `install.py` by removing the legacy directory inspection loop.

---

### [2026-12-25] Split zed-standards into Policy/Skills Spec vs. Runtime Platform Tooling

- **Issue**: `zed-standards` is acting both as an architectural specification/skills repo and as a hard runtime dependency containing executable Python/Bash tooling (`site-profile`, `target-switch`, `diceware`, `fleet-audit`, `lib/sh`).
- **Context & Vision**: Separate the repository into two distinct domains:
  1. `zed-standards` (Specification Layer): Pure documentation, markdown agent skills, and `AGENTS.md` guidelines.
  2. `zed-platform` or `zed-core` (Runtime Engine): The shared Python and Bash tooling installed globally into `~/.local/bin` and `~/.local/lib`.
- **Why Deferred**: Core tools are currently stable and working via symlinks in `~/.local/bin`.
- **Trigger for Future Me**: When additional shared daemons or libraries are added, or when packaging `zed-platform` as a formal pipx / zipapp package.

---

### [2026-12-30] Universal Template & Configuration Merge Framework (`dev_bootstrap.merge`)

- **Context**: Several repositories (`updates-notify`, `ntfy-config`, etc.) attempt to implement ad-hoc configuration file merges in Bash (e.g. inside `deploy.sh`), leading to repetitive, brittle Bash code that mishandles scoping, clobbers live secrets, and misplaces schema version headers.
- **The Vision**:
  Centralize the comment-preserving, template-driven merge engine in `zed-standards` (`lib/python/dev_bootstrap/merge.py`) and expose it as a reusable CLI and library:
  1. **Template as Structural Skeleton**: The upstream template under `conf/` dictates the AST, section order, comments, docstrings, and line 1 `SCHEMA_VERSION`.
  2. **Config as Authoritative Data**: The live `.conf` / site profile supplies the actual values. Live credentials (tokens, secrets, topics) can never be overwritten by template defaults or placeholders.
  3. **New & Removed Key Semantics**:
     - New keys introduced in the template are placed in their proper logical section with upstream defaults or empty quotes ("").
     - Obsolete keys present in the config but removed from the template are retained and annotated with `### removed [schema X]`.
  4. **Headless / Deployment Mode**: Allow `site-profile --merge <template> <target>` to run headlessly as root during node deployment (e.g., merging into `/etc/<app>/99-local.conf`) without assuming operator user XDG paths.
- **Why Deferred**: `updates-notify`'s `deploy.sh` has an immediate surgical patch in place, allowing deployments to proceed while central platform tooling is planned.
- **Trigger for Future Me**: When refactoring project deployment scripts (`deploy.sh`) to delegate config migration to Python, or when extending `site-profile` for general system config drop-ins.
