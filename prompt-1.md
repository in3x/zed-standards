You are a precision coding agent working in `~/Projects/zed-standards`.

### Objectives
1. Modernize `lib/python/dev_bootstrap/site_profile.py` (symlinked as `~/.local/bin/site-profile`) to be context-aware and auto-discovering, completely eliminating the need for `admin/site-profile.sh` wrappers in individual repositories.
2. Update `skills/site-conf-pattern/SKILL.md` to reflect the global `~/.local/bin/site-profile` workflow and the XDG layout (`~/.config/<project>/`).
3. Log the architectural split of `zed-standards` into `PROBLEMS-FOR-FUTURE-ME.md`.
4. Ensure all standard platform executables are symlinked into `~/.local/bin/`.

### Strict Constraints
- **Stdlib-Only**: Use Python 3.11+ standard library only (`tomllib`, `argparse`, `pathlib`, `tarfile`, `os`, `sys`, `subprocess`, `tempfile`, `datetime`).
- **Security**: Strictly enforce `0700` on secrets directories, `0600` on secrets files, and `0600` on backups.
- **No Git Commits**: Do not run `git commit` or `jj commit`.
- **Ruff**: Run `/home/eric/.local/bin/ruff check --fix .` and `/home/eric/.local/bin/ruff format .`.

---

### Step-by-Step Implementation

#### Step 1: Upgrade `lib/python/dev_bootstrap/site_profile.py`
Refactor `site_profile.py` so `-t/--template` and `-s/--site-conf` are **optional overrides**, not required flags:

1. **Auto-Discovery of Repository Root & Project Name**:
   - Starting from `Path.cwd()`, walk up parent directories to locate the project root (first directory containing `.git`, `.jj`, or a `conf/` folder).
   - Infer `PROJECT_NAME = repo_root.name`.
2. **Auto-Discovery of Template (`conf/`)**:
   - If `--template` is not explicitly passed, inspect `repo_root / "conf"`.
   - Automatically select `<project>.conf` (or `<project>.ini` / `app.ini`). If multiple templates exist and none matches `<project>.*`, pick the first or show a numbered selection.
3. **XDG Directory Resolution Hierarchy**:
   - Primary Site Conf: `~/.config/<project>/site-conf/<site>/`
   - Primary Secrets: `~/.config/<project>/secrets/<site>.toml` (`chmod 0600`)
   - Fallback: `repo_root / "site-conf/<site>"` (for older unmigrated repos or local tests).
4. **Lifecycle Features**:
   - `site-profile [SITE]`: Run 1 create from `conf/` template or Run N comment-preserving merge.
   - `-s, --secrets [SITE]`: Open external secrets in `$EDITOR` (or `nano`), enforcing `0600` on save.
   - `-v, --validate [SITE]`: Validate syntax and assert `0600` permissions.
   - `-m, --migrate [SITE]`: Extract legacy in-repo `site-conf/<site>/api-token` into external secrets.
   - `-b, --backup [OUT_DIR]`: Create timestamped tarball of `~/.config/<project>/` (`chmod 0600`).
   - `-r, --restore <ARCHIVE>`: Restore archive enforcing `0700`/`0600` permissions.
   - `-p, --path [SITE]`: Print exact active filesystem paths for profiles and secrets.
   - `-l, --list`: List existing site profiles.

#### Step 2: Update `skills/site-conf-pattern/SKILL.md`
Overwrite `skills/site-conf-pattern/SKILL.md` with the new standard:
- **Global Executable Standard**: `site-profile` lives globally in `~/.local/bin/site-profile`. Repositories do **not** maintain local `admin/site-profile.sh` scripts.
- **Workflow**: An operator simply `cd`s into any repo and runs `site-profile <site>`.
- **Zero-Secret Rule**: All concrete profiles live in `~/.config/<project>/site-conf/` and credentials in `~/.config/<project>/secrets/<site>.toml`.
- Document the anti-pattern of repo-local `site-conf/` and the lifecycle flags (`--secrets`, `--validate`, `--backup`, `--restore`, `--migrate`).

#### Step 3: Wire Executables in `~/.local/bin`
Ensure symlinks exist and are executable in `~/.local/bin/`:
```bash
ln -sfn /home/eric/Projects/zed-standards/lib/python/dev_bootstrap/site_profile.py /home/eric/.local/bin/site-profile
chmod +x /home/eric/Projects/zed-standards/lib/python/dev_bootstrap/site_profile.py
```

#### Step 4: Record in `PROBLEMS-FOR-FUTURE-ME.md`
In `~/Projects/zed-standards/PROBLEMS-FOR-FUTURE-ME.md` (create it if missing), append:
```markdown
---

### [2026-12-25] Split zed-standards into Policy/Skills Spec vs. Runtime Platform Tooling

- **Issue**: `zed-standards` is acting both as an architectural specification/skills repo and as a hard runtime dependency containing executable Python/Bash tooling (`site-profile`, `target-switch`, `diceware`, `fleet-audit`, `lib/sh`).
- **Context & Vision**: Separate the repository into two distinct domains:
  1. `zed-standards` (Specification Layer): Pure documentation, markdown agent skills, and `AGENTS.md` guidelines.
  2. `zed-platform` or `zed-core` (Runtime Engine): The shared Python and Bash tooling installed globally into `~/.local/bin` and `~/.local/lib`.
- **Why Deferred**: Core tools are currently stable and working via symlinks in `~/.local/bin`.
- **Trigger for Future Me**: When additional shared daemons or libraries are added, or when packaging `zed-platform` as a formal pipx / zipapp package.
```

#### Step 5: Verification & Linting
1. Test command auto-discovery:
   ```bash
   cd /home/eric/Projects/vm-provisioner
   site-profile --help
   site-profile --list
   ```
2. Run `/home/eric/.local/bin/ruff check --fix .` and `/home/eric/.local/bin/ruff format .`.
3. Output a summary of changes.

### Explicit Requirement: Elimination of In-Repo Admin Wrappers

1. **In `skills/site-conf-pattern/SKILL.md`**:
   Add a dedicated section:
   ```markdown
   ## Repository Hygiene: No Local Site-Profile Wrappers
   - `site-profile` is installed globally in `~/.local/bin/site-profile`.
   - Repositories MUST NOT contain `admin/site-profile.sh` or `admin/site-profile.py`.
   - If an older repository contains `admin/site-profile.sh` or `admin/site-profile.py`, remove them during migration (`rm -f admin/site-profile.sh admin/site-profile.py`).
   ```

2. **In `admin/fleet-audit.py`**:
   Update the `site_profile` check:
   - If `admin/site-profile.sh` or `admin/site-profile.py` is present in any target repository, mark that check as `[WARN]` with message: `Legacy in-repo admin/site-profile detected (delete it)`.
   - Status only passes `[PASS]` when `site-profile` is invoked globally and no local wrapper remains in `admin/`.

3. **In the `--reminder` Output**:
   Ensure the step-by-step instructions explicitly include the removal step:
   ```text
   # Step in migration checklist:
   rm -f admin/site-profile.sh admin/site-profile.py admin/merge-toml.py
   ```
