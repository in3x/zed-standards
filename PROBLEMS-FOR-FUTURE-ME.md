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
