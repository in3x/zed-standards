# Problems for Future Me

This file tracks deferred technical debt, transition migrations, and future cleanups for `zed-standards`.

---

### [2026-12-08] Remove Legacy Migration Checks for `.agents/skills` Symlink

- **Issue**: `install.sh` currently contains legacy detection and migration logic for upgrading `.agents/skills` from a real directory of individual symlinks to a single directory symlink (`.agents/skills -> zed-standards/skills`).
- **Why Deferred**: Repositories are echoed across multiple workstations and test hosts that haven't all executed the new `install.sh` yet.
- **Action for Future Me**: Once all active repositories and mirrored machines have been migrated to the single directory symlink model, simplify `install.py` by removing the legacy directory inspection loop.

---

### [2026-12-08] Delete Staged Legacy Shell Installers (`to-be-deleted/`)

- **Issue**: `install.sh` and `admin/jj-install.sh` have been superseded by canonical Python implementations (`install.py` and `admin/jj-install.py`) to eliminate dual-maintenance overhead. The legacy bash scripts have been moved to `to-be-deleted/`.
- **Why Deferred**: Preserved during a transition window to allow verifying that all workstation workflows, remote target switch operations, and mirrored environments run cleanly on `install.py` and `admin/jj-install.py`.
- **Trigger / Criteria for Future Me**: Once confirmed across all test environments, permanently delete `to-be-deleted/` (`rm -rf to-be-deleted/`).
