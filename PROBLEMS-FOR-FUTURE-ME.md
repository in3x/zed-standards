# Problems for Future Me

This file tracks deferred technical debt, transition migrations, and future cleanups for `zed-standards`.

---

### [2026-12-08] Remove Legacy Migration Checks for `.agents/skills` Symlink

- **Issue**: `install.sh` currently contains legacy detection and migration logic for upgrading `.agents/skills` from a real directory of individual symlinks to a single directory symlink (`.agents/skills -> zed-standards/skills`).
- **Why Deferred**: Repositories are echoed across multiple workstations and test hosts that haven't all executed the new `install.sh` yet.
- **Action for Future Me**: Once all active repositories and mirrored machines have been migrated to the single directory symlink model, simplify `install.py` by removing the legacy directory inspection loop.

---
