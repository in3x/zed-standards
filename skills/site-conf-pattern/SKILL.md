---
name: site-conf-pattern
version: "1.4"
requires_core: ">= 1.4"
description: Standards and techniques for managing external site configurations and secrets under ~/.config/<project>/ using the global site-profile executable, deprecating repo-local site-conf/ and enforcing the zero-secret repository standard.
---

# Site-Conf Pattern Standard (External State & Secret Decoupling)

The `site-conf-pattern` supersedes legacy repo-local `site-conf/` architectures by permanently migrating concrete infrastructure profiles and credentials to the user's XDG configuration directory (`~/.config/<project>/`). The skill keeps its original name so existing repository links continue to resolve.

---

## 1. Why Repo-Local `site-conf/` is an Anti-Pattern

In the legacy model, concrete profiles lived inside the git repository worktree at `project-root/site-conf/<site>/` (with `.gitignore` masking them).

In production practice, this introduces critical operational vulnerabilities:

1. **Accidental VCS Ingestion**: A stray `git add -f .`, automated git rebase, or IDE staging operation can accidentally commit production IPs, MAC addresses, and tokens.
2. **Archive & Backup Leakage**: Standard commands (`tar -czf repo.tar.gz .`, `rsync`, or workspace zip transfers) routinely bundle ignored files unless explicitly instructed otherwise.
3. **Symlink Trap**: Attempting to solve this with a symlink inside the repository (`site-conf -> ~/.config/...`) fails because archiving tools (`tar -h`, `rsync -L`) dereference symlinks and package the secret contents anyway.
4. **Ephemeral Code Worktrees**: Developers and operators frequently blow away, branch, or re-clone repositories. Storing production instance data in the working tree couples code lifecycle to infrastructure state.

Repo-local `site-conf/` is therefore accepted only as a legacy migration source (modified solely to remove migrated credentials) or an isolated unit-test fixture. It is never the destination for new profiles or secrets, and Run N refuses to create backups of repo-local files that still contain credentials.

---

## 2. Repository Hygiene: No Local Site-Profile Wrappers

- `site-profile` is installed **globally** at `~/.local/bin/site-profile` (symlinked from `zed-standards/lib/python/dev_bootstrap/site_profile.py`).
- Repositories **MUST NOT** contain `admin/site-profile.sh` or `admin/site-profile.py`.
- If an older repository contains `admin/site-profile.sh` or `admin/site-profile.py`, remove them during migration:
  ```bash
  rm -f admin/site-profile.sh admin/site-profile.py admin/merge-toml.py
  ```
- The global `site-profile` auto-discovers the repository root, project name, and templates by walking up from the current working directory. No per-repo configuration is needed.

---

## 3. The Approved XDG Architecture

The repository becomes **100% stateless code and templates**:

```text
Repository (Git/JJ - 100% Stateless):
<project-root>/
├── conf/
│   ├── <project>.conf           # Canonical non-secret upstream template
│   └── secrets.toml             # Upstream secret template with placeholders
└── src/                         # Pure engine code

User State (XDG Config - Outside Repository):
~/.config/<project>/             # Directory permissions 0700
├── site-conf/                   # Concrete non-secret machine specs (0755 / 0644)
│   └── <site>/
│       └── <project>.conf       # IP, MAC, disk, mounts, and other non-secret specs
├── secrets/                     # Real credentials (directories 0700, files 0600)
│   └── <site>.toml              # Tokens, passwords, and private connect keys
└── backups/                     # Optional default backup destination (0700)
    └── <project>-sites-*.tar.gz # Backup archives strictly 0600
```

### Core Invariants

1. **Zero Secrets in Repository**: No API keys, passwords, tokens, or backups containing them ever touch the repository directory.
2. **Zero Symlinks in Repository**: No symlinks pointing to external secrets or configs exist inside the git worktree.
3. **Deterministic Resolution**: Tools resolve the explicit CLI path, then `~/.config/<project>/`, then the legacy local fallback. No hostname guessing or environment-variable site selection.
4. **Permissions Are Mandatory**: Secret directories are `0700`, secret files are `0600`, and every backup or merge backup is `0600`. Non-secret profiles use `0755` directories and `0644` files.
5. **Global Executable**: `site-profile` lives in `~/.local/bin/` and works from any repository directory via auto-discovery.

---

## 4. Auto-Discovery & Resolution Hierarchy

### Repository Root Discovery

The global `site-profile` walks up from `Path.cwd()` to find the first directory containing `.git`, `.jj`, or `conf/`. The project name is inferred from that directory's name.

### Template Discovery

If `--template` is not explicitly passed, `site-profile` inspects `<repo_root>/conf/` and automatically selects:
1. `<project>.conf`
2. `<project>.ini`
3. `app.ini` / `app.conf`
4. First non-secrets file in `conf/`

### Site Profiles

```text
1. Explicit CLI argument: --site-conf-dir <path>
2. Primary XDG location: ~/.config/<project>/site-conf/<site>/
3. Local test/legacy fallback: <project-root>/site-conf/<site>/
```

Existing profiles are searched in the order above. By default, Run 1 initializes under the XDG root; a repo-local destination is used only when explicitly supplied for an isolated test. The local fallback is never preferred over an existing XDG profile.

A positional `<site>` (or the site argument to a lifecycle flag) selects a profile directly. If omitted, an interactive numbered menu lists available profiles. Non-interactive execution must supply the site explicitly.

### Secrets

```text
1. Explicit CLI argument: --secrets-file <path>
2. Primary XDG location: ~/.config/<project>/secrets/<site>.toml (chmod 0600)
3. Legacy fallback: site-conf/<site>/secrets.toml or site-conf/<site>/api-token
```

The legacy fallback is for validation and migration only. `--secrets` is the editor action; `--secrets-file` is the explicit path override. New or edited secrets must always be outside the repository.

---

## 5. Two-Stage Profile Lifecycle

Every project adopting this pattern uses the global `site-profile` executable:

- **Run 1 (Initialization)**: `site-profile <site>` copies the selected non-secret template from `conf/` into the external `site-conf/<site>/` and initializes `secrets/<site>.toml` from `conf/secrets.toml` with `0600` permissions.
- **Run N (Merge)**: Running against an existing profile adds new upstream sections and keys without overwriting site values or existing comments. Changed files receive unique `0600` backups and are replaced atomically.
- **Secret Separation**: Secret templates are never copied into profile directories. Runtime code reads the non-secret profile and external secrets separately.

---

## 6. Template & Schema Versioning Standard (`MAJOR.SEQUENCE`)

Downstream project configuration templates (`conf/<project>.conf`) adhere to the **`MAJOR.SEQUENCE`** versioning standard:

```toml
# Configuration Schema Version: <MAJOR>.<SEQUENCE>
# Major: Breaking structural migrations requiring operator review
# Sequence: Backward-compatible additions, new default keys, and fixes
schema_version = "1.0"
```

### Versioning Rules & Merge Semantics
1. **`SEQUENCE` bumps (`1.0 -> 1.1 -> 1.2`)**:
   - Backward-compatible upstream changes (new optional fields, updated defaults, comment improvements).
   - `site-profile` performs automated unattended merge and advances `site.schema_version` to the template version.
2. **`MAJOR` bumps (`1.4 -> 2.0`)**:
   - Breaking structural migrations (renamed keys without fallback, section re-architectures).
   - `site-profile` emits a prominent warning alerting the operator to review breaking changes:
     `[!] Warning: Major schema jump detected for '<site>' (1.x -> 2.0).`
3. **Removed Fields & Sections**:
   - When keys or sections present in the site config have been removed upstream, they are preserved and annotated with their removal epoch:
     ```toml
     ### removed [schema 1.4]
     deprecated_option = "obsolete"
     ```
   - Running merges repeatedly never stacks duplicate `### removed` markers. If an element is re-added upstream, the marker automatically clears.

---

## 7. Command/CLI Reference

The global executable is [`~/.local/bin/site-profile`](#localbin-site-profile), symlinked from `zed-standards/lib/python/dev_bootstrap/site_profile.py`. It uses only the Python standard library and requires Python 3.11+ for `tomllib`.

All commands run with the invoking **user's privileges**. Do not use `sudo`: root would select root's home and XDG directory. Commands create or modify only the explicit paths and the invoking user's `~/.config/<project>/` state.

| Exact syntax | Purpose and side effects |
| :--- | :--- |
| `site-profile <site>` | Run 1 initialization or Run N comment-preserving merge. Auto-discovers repo root, project name, and one template. Creates external profiles/secrets and `0600` merge backups as needed. |
| `site-profile --merge <file> [<site>]` / `site-profile merge <file> [<site>]` / `site-profile -M <file> [<site>]` | Merge a skeletal configuration onto the template, keeping template comments and structure intact, taking authoritative data from the skeletal config, adding new template fields, and marking removed fields with `### removed`. Auto-infers `<site>` if omitted. |
| `site-profile --merge <file> --secret [<site>]` / `site-profile merge <file> -s [<site>]` | Merge a skeletal secrets file onto `conf/secrets.toml`, enforcing `0700` parent and `0600` secret file permissions with timestamped `0600` backups on update. |
| `site-profile --merge <file> -o -` | Preview merged configuration directly on stdout without creating or updating files on disk. |
| `site-profile --template <template> <site>` / `site-profile -t <template> <site>` | Override template auto-discovery for initialization or merge. The explicit file must be a regular, non-secret file. |
| `site-profile --site-conf-dir <profile-root> <site>` / `site-profile --site-conf <profile-root> <site>` | Override the profile root containing `<site>/` directories. Use only for an explicit external destination or an isolated local test; XDG remains the default. |
| `site-profile --secrets-file <file> <site>` | Override the exact external secrets filename. Its parent directory is enforced as `0700` and the file as `0600`. |
| `site-profile --edit [<site>]` / `site-profile -e [<site>]` | Initialize if necessary, open the active site configuration (`<project>.conf`) in `$EDITOR` (default `nano`), and enforce parent `0755` and file `0644`. |
| `site-profile --secrets [<site>]` / `site-profile -s [<site>]` | Initialize if necessary, open the external secret in `$EDITOR` (default `nano`), then enforce parent `0700` and file `0600` even if the editor changes them. |
| `site-profile --validate [<site>]` | Parse TOML profiles/secrets, reject symlinks and repo-local credentials, and audit profile, secret, and backup permissions. Returns nonzero on any error; it does not silently repair drift. |
| `site-profile --migrate <site>` | Move legacy `api-token`, legacy `secrets.toml` values, and sensitive TOML assignments into external secrets. Removes migrated source values only after the external write succeeds; stores any source backups externally with `0600`. |
| `site-profile --backup [<out-dir>]` | Package only `site-conf/` and `secrets/` into a UTC-timestamped, unique gzip tarball. Creates a private `0700` output directory and a `0600` archive. With no argument, uses `~/.config/<project>/backups/`. |
| `site-profile --restore <archive.tar.gz>` | Validate archive paths and file types, restore profiles/secrets without following archive links, overwrite matching files, and enforce all directory/file modes. The archive itself is enforced to `0600`. |
| `site-profile --path [<site>]` | Print exact active filesystem paths for profiles and secrets. |
| `site-profile --list` | List all existing site profiles (XDG and legacy). |
| `site-profile -V` / `site-profile --version` | Display the installed version of `site-profile`. |

Examples (substitute the angle-bracket values for the local environment):

```bash
cd <project-root>
site-profile <site>
site-profile --merge <skeletal-config> [<site>]
site-profile --merge <skeletal-secrets> --secret [<site>]
site-profile merge <skeletal-config> [<site>]
site-profile --merge <skeletal-config> -o -
site-profile --template conf/<project>.conf <site>
site-profile --validate <site>
site-profile --secrets <site>
site-profile --migrate <legacy-site>
site-profile --backup <backup-dir>
site-profile --restore <backup-dir>/<project>-sites-backup.tar.gz
site-profile --path <site>
site-profile --list
```

---

## 8. Repository Modernization & Transition Runbook

Use this runbook to upgrade an older repository to the current zero-secret XDG and schema-versioned merge standard.

### Monotonic Versioning Lifecycle: Automatic vs. Explicit

| Layer | Increment Type | Mechanism & Responsibility |
| :--- | :--- | :--- |
| **Upstream Template** (`conf/<project>.conf`) | **Explicit** | When authoring changes in git: <br>• Backward-compatible addition/tweak $\rightarrow$ bump sequence (`1.0` $\rightarrow$ `1.1`). <br>• Breaking structural rewrite $\rightarrow$ bump major (`2.0`). |
| **Site Configs** (`~/.config/<project>/site-conf/`) | **Automatic** | `site-profile <site>` or `site-profile --merge`: <br>Automatically reads the template version and advances `schema_version` in the site config. **Operators never edit this number manually.** |
| **Platform Tooling** (`site-profile`, `dev_bootstrap`) | **Explicit** | Hardcoded `__version__ = "1.4"`. Increments when platform CLI capabilities land. |
| **Skills Frontmatter** (`skills/*/SKILL.md`) | **Explicit** | Hardcoded `version: "1.4"`. Increments when architectural runbooks evolve. |

---

### Step-by-Step Repository Modernization Checklist

#### 1. Remove Legacy In-Repo Wrappers
Older repositories often included repository-local copies of `site-profile`. Delete them so the global executable (`~/.local/bin/site-profile`) is always used:
```bash
cd <project-root>
rm -f admin/site-profile.sh admin/site-profile.py admin/merge-toml.py
```

#### 2. Stamp the Upstream Template
Open `conf/<project>.conf` and add `schema_version = "1.0"` at the top (before table headers):
```toml
# Configuration Schema Version: <MAJOR>.<SEQUENCE>
schema_version = "1.0"

# ... rest of canonical template ...
```

#### 3. Migrate Any In-Repo Secrets
If the repository still has legacy in-repo credentials (`site-conf/<site>/api-token` or `site-conf/<site>/secrets.toml`):
```bash
site-profile --migrate <site>
```
This extracts secrets into `~/.config/<project>/secrets/<site>.toml` (`0600`) and removes credentials from the git worktree.

#### 4. Run the Authoritative Merge
Run the global `site-profile` against the site profile:
```bash
site-profile <site>
```
What happens automatically:
1. Backs up existing config to `<file>.bak-<timestamp>` (`0600`).
2. Adopts upstream template structure, comments, and section layout.
3. Automatically stamps `schema_version = "1.0"` into the site config.
4. Preserves all concrete operator values (IPs, MACs, custom overrides).
5. Annotates any removed fields with `### removed [schema 1.0]` right above the field.

#### 5. Verify Permissions & Integrity
```bash
site-profile --validate <site>
site-profile -V
```

#### 6. Workspace Hygiene
Ensure the repository ignores legacy `site-conf/` and symlinks skills:
```bash
# Add site-conf/ to .gitignore if present
echo "site-conf/" >> .gitignore

# Verify .agents/skills is symlinked
ln -sfn /home/eric/Projects/zed-standards/skills .agents/skills
```

---

## 9. Disaster Recovery & Workstation Migration Protocol

With this pattern, moving to a new workstation or recovering from disaster is straightforward:

```bash
# On the old workstation:
cd <project-root>
site-profile --backup <safe-external-backup-dir>

# On the new workstation:
git clone <repository-url> <project-root>
cd <project-root>
site-profile --restore <safe-external-backup-dir>/<project>-sites-backup.tar.gz

# Verify:
site-profile --validate <site>
<project> status <site>
```

All non-secret machine specifications, IP reservations, MAC addresses, and external credentials are restored with their mandatory permissions. Keep the `0600` backup archive on encrypted or otherwise access-controlled external storage.
