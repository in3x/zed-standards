# Bag of Parts (`bag-of-parts`)

A centralized repository serving two complementary purposes:
1. **AI Agent Standards & Skills**: Personal engineering standards, architectural axioms, and modular agent skills for use across projects in the Zed editor.
2. **Shared Developer Platform Library (`lib/`)**: Reusable POSIX/Bash operational primitives (platform detection, deterministic site selection, safe file deployment, Diceware secrets, and healthcheck telemetry) for administrative scripts across all repositories.

---

## Why Use This Package?

Anyone with an LLM can generate code. But speed without engineering discipline produces brittle scripts, undocumented traps, and silent technical debt. 

**This repository exists to enforce real software engineering, maintain consistent architectural standards, and maintain an uncompromising production focus across all projects.**

### 1. The "Hit by a Bus" Principle
Software should never rely on folklore, hidden developer state, or unwritten conventions in someone's head. If the primary author gets hit by a bus tomorrow, another engineer—or an AI agent—must be able to open any project, understand its topology, configure it deterministically, and operate it safely.

### 2. Beyond Naive Code Generation: Standards that Scale
Rather than letting AI agents guess or reinvent arbitrary patterns on every prompt, `bag-of-skills` provides modular **Agent Skills** and `bag-of-parts` provides the shared platform libraries that encode battle-tested engineering axioms:

* **Zero-Magic Configuration**: The two-stage configuration pattern (`conf/` upstream templates $\rightarrow$ `site-conf/<site>/` concrete profiles) eliminates hostname guessing, hidden state files, and environment variable side effects. A CLI argument (`$1`) always wins, with an interactive numbered menu fallback.
* **Institutional Memory via Anti-Patterns**: Architectural dead ends and rejected approaches are cataloged in [`docs/anti-patterns.md`](docs/anti-patterns.md) so neither human engineers nor coding agents repeat past mistakes.
* **Intentional, Visible Technical Debt**: When real-world deadlines or transition windows require deferring a cleanup, it is never buried in code comments or forgotten in an external tracker. It is logged in [`PROBLEMS-FOR-FUTURE-ME.md`](PROBLEMS-FOR-FUTURE-ME.md) with a date, context, and clear resolution trigger.
* **Respectful Host Hygiene**: Never silently mutate global user files. Tools use clean `~/.bashrc.d` drop-in loaders (requiring explicit operator confirmation), self-contained `/opt/<project>` roots, and maintain a strict separation between lean runtime artifacts and workstation developer tools.

### 3. Production-First Reliability
Every primitive in the shared platform library (`lib/`) and every skill is built for production operations: safe atomic deployments, cryptographic image verification, clean systemd lifecycle management, and deterministic peer-to-peer version control synchronization.

---

## How Do I Get Started?

Choose your operating setup from the three primary topologies below:

* **[Level 1: Local Client & Local Development](#level-1-local-client--local-development)**  
  Single machine running both the Zed editor and local development (Linux / macOS). One command links global skills and developer libraries.

* **[Level 2: Windows Client & Remote WSL / Linux Development](#level-2-windows-client--remote-wsl--linux-development)**  
  Windows workstation running the Zed editor GUI, connecting to a local WSL environment or remote Linux VM where code authoring, terminals, and version control live.

* **[Level 3: Three-Tier Development & Staging Topology](#level-3-three-tier-hybrid-target-echo-windows--wsl--remote-target)**  
  Windows client $\rightarrow$ WSL/Linux VM for authoring, staging, and Jujutsu VCS $\rightarrow$ remote test machine or hypervisor (TrueNAS, XCP-ng, RHEL) for live deployment and daemon debugging.

* **[Headless Servers & CI/CD Runners](#headless-servers--cicd-runners)**  
  Production servers and automated CI pipelines requiring only the shared runtime library (`dev-bootstrap`) without AI skills or editor configuration.

---

## Setup & Operating Topologies

### Level 1: Local Client & Local Development
*Single machine running both the Zed GUI and local development (Linux / macOS).*

Clone the repository and run the full local installer:

```bash
mkdir -p ~/Projects
git clone git@github.com:in3x/bag-of-skills.git ~/Projects/bag-of-skills
git clone git@github.com:in3x/bag-of-parts.git ~/Projects/bag-of-parts

# bag-of-skills links global skills (~/.agents/skills) and AGENTS.md (~/.config/zed)
~/Projects/bag-of-skills/install.py --global

# bag-of-parts links the platform library and CLIs (~/.local/lib/dev-bootstrap, ~/.local/bin)
cd ~/Projects/bag-of-parts && ./install.py --global
```
*(See each repo's installer reference for all flags; each installer only installs its own files)*

---

### Level 2: Windows Client & Remote WSL / Linux Development
*Zed GUI runs on a Windows workstation; code authoring, terminals, and VCS run inside a remote Linux VM or WSL.*

Because the Windows Zed client does not read global paths on the remote Linux host (`~/.config/zed`), standards are linked directly into each project workspace root on the remote machine:

1. **Bootstrap the Dev Host / WSL** (executed once locally on the remote Linux VM / WSL):
   ```bash
   mkdir -p ~/Projects
   git clone git@github.com:in3x/bag-of-parts.git ~/Projects/bag-of-parts
   bash ~/Projects/bag-of-parts/admin/host-bootstrap.sh
   source ~/.bashrc
   ```
   *(See [`admin/host-bootstrap.sh` Reference](#adminhost-bootstrapsh) for details)*

2. **Onboard Any Project Workspace** (executed in each cloned project):
   ```bash
   cd ~/Projects/my-app
   ~/Projects/bag-of-skills/install.py --project .
   ~/Projects/bag-of-parts/install.py --project .
   ```
   bag-of-skills links `.agents/skills` and `AGENTS.md`; bag-of-parts links `admin/dependencies.sh`. Both keep working copies clean via `.git/info/exclude` or `.gitignore`.  
   *(To unlink: run each repo's installer with `--clean .`)**

---

### Level 3: Three-Tier Hybrid Target Echo (Windows → WSL → Remote Target)
*Code on Dev Host (e.g. Windows), Test & Debug on Target system, e.g. linux vm or physical server*

When developing on a Dev Host (e.g. Ubuntu or WSL), but targeting deployment and debugging on a separate Target Node (e.g. Red Hat, or VM on TrueNAS, or XCP-ng):

```text
[ Windows Client (Desktop GUI) ]
       ├── SSH / WSL to Dev Host, e.g. Ubuntu  -> Code authoring & jj VCS
       └── SSH to Target Node, e.g. linux appliance -> Service inspection & daemon debugging
                    │
   Sync from Dev Host to Target Node (sub-second over LAN/SSH, ZERO GitHub round-tripping)
                    ▼
[ Target Node (e.g. Appliance) ]
   • Platform Library: Provisioned via rsync + headless bootstrap
   • Target Workspace: Synchronized from Dev Host via rsync (or jj peer remote)
```

1. **Initialize the Target Node (Platform Library Setup)**:
   From your Dev Host (WSL), push `bag-of-parts` and run the headless bootstrap remotely:
   ```bash
   # 1. Sync bag-of-parts to the target node
   rsync -avz --exclude='.git' --exclude='.jj' ~/Projects/bag-of-parts/ target-node:~/Projects/bag-of-parts/

   # 2. Wire ~/.local/lib/dev-bootstrap on the target node
   ssh target-node "bash ~/Projects/bag-of-parts/admin/host-bootstrap.sh --lib-only"
   ```

2. **Sync Project Code to the Target Node**:
   Use target-switch to sync your active working tree from the Dev Host to the target node:
   ```bash
   cd <project repo>
   target-switch <debug-host>
   ```

3. **Execution & The "Changes in WSL" Rule**:
   - **Dev Host, e.g. Ubuntu/WSL**: The single source of truth. All code authoring, configuration adjustments, and version control (`jj`) happen exclusively here.
   - **Target Node, e.g. almost any linux**: Used strictly for runtime validation: running deployment scripts (`sudo ./admin/<pkg>-deploy.sh`), monitoring logs (`journalctl -u my-daemon -f`), and running tests).
   - **Feedback Loop**: When a test fails or a policy needs adjusting on the target node, make all edits on the Dev Host (WSL), re-sync to the target node, and re-test. Never leave ad-hoc, untracked changes on the target node.

4. **Switching Between Multiple Test Target Hosts ([`admin/target-switch.sh`](#admintarget-switchsh))**:
   When testing across multiple remote systems, managing separate JJ remotes creates friction. The `target-switch.sh` tool manages a single floating **`target`** remote in Jujutsu, automates host bootstrap, and cryptographically verifies the remote tree.

   ```bash
   # Switch active target to <target-host> and sync main bookmark
   target-switch <target-host>

   # Switch to <target-host> and sync a specific feature bookmark
   target-switch <target-host> -b feature-auth

   # Interactive menu fallback (selects from ~/.ssh/config)
   target-switch
   ```

---

### Headless Servers & CI/CD Runners
*Production servers, test benches, or CI/CD runners where AI editor skills are not needed.*

```bash
# Install only the shared platform library (~/.local/lib/dev-bootstrap):
./install.py --lib-only

# Or provision the whole host in headless mode:
bash ./admin/host-bootstrap.sh --lib-only
```

---

## Command & CLI Reference

Comprehensive documentation for all executable tools provided by this repository.

### `install.py`
The bag-of-parts installer: stateless placement of the platform library and CLI entrypoints. For project workspaces it links only `admin/dependencies.sh` (skills and AGENTS.md belong to `bag-of-skills/install.py`). For stateful config migration use [`deploy.py`](#deploypy).

**Usage:**
```bash
./install.py [OPTIONS] [PROJECT_PATH]
```

**Options & Flags:**
| Option | Profile | Description |
| :--- | :--- | :--- |
| `-p, --project <path>` | **Audience A** | Links `admin/dependencies.sh` into the specified project workspace and runs a pre-flight dependency audit. Registers exclusions in `.git/info/exclude` (or `.gitignore` for Jujutsu). Defaults to `.` if `<path>` is omitted. Skills/AGENTS.md are linked by `bag-of-skills/install.py`, not here. |
| `-g, --global, -a, --all` | **Audience A** | Full host install of bag-of-parts only: platform library to `~/.local/lib/dev-bootstrap` and CLIs to `~/.local/bin`. |
| `-l, --lib-only, --headless` | **Audience B** | Headless server install: links **only** the shared platform library and CLIs into `~/.local`. Omits editor skills and AI prompts entirely. |
| `-c, --clean <path>` | Maintenance | Safely unlinks `bag-of-parts` symlinks (`admin/dependencies.sh`) from a project workspace while strictly preserving any project-authored files. Defaults to `.`. |
| `--clean-global` | Maintenance | Removes the global `~/.local/lib/dev-bootstrap` symlink, CLI symlinks, and the `dev_bootstrap.pth` registration. |
| `-h, --help` | General | Displays usage help and examples. |

**Examples:**
```bash
# Onboard current repository:
./install.py --project .

# Onboard specific project:
./install.py --project ~/Projects/my-app

# Headless server library setup:
./install.py --lib-only

# Safely unlink bag-of-parts from a project:
./install.py --clean ~/Projects/my-app

# Remove global library/CLI artifacts:
./install.py --clean-global
```

---

### `admin/dependencies.sh`
Audits and manages developer workstation dependencies across system tools, user-mode development packages, and Python libraries.

**Usage:**
```bash
./admin/dependencies.sh [OPTIONS]
```

**Options & Modes:**
| Option | Description |
| :--- | :--- |
| *(default / `-c, --check`)* | Audits dependencies (`python3`, `git`, `ssh`, `xorriso`, `jj`, `ruff`, `tomlkit`) and reports status/versions without making changes. Exits `0` if all satisfied, `1` if anything is missing. |
| `-i, --install, -u, --update`| Automatically installs or updates missing user-mode packages (`jj`, `tomlkit`, `ruff`) into `~/.local` without requiring root/sudo privileges. |
| `-q, --quiet` | Quiet mode: silences output unless dependencies are missing (ideal for script pre-flight checks). |
| `-h, --help` | Displays usage instructions and examples. |

---

### `admin/target-switch.sh`
Manages the floating `target` remote for Jujutsu (`jj`), switches test hosts, synchronizes workspaces, and cryptographically verifies remote commit trees.

**Usage:**
```bash
~/Projects/bag-of-parts/admin/target-switch.sh [OPTIONS] [USER@][TARGET_HOST]
```

**Options & Flags:**
| Option | Description |
| :--- | :--- |
| `-c, --current, --show` | Display the currently active target host and exit. |
| `-b, --bookmark <NAME>` | Tracking bookmark to push and synchronize (default: `main`). |
| `-p, --project <PATH>`  | Local project repository path (default: current directory). |
| `-u, --user <USER>`     | Remote SSH username override. |
| `-r, --remote-dir <DIR>`| Custom remote base directory override. |
| `--no-nag`              | Skip workstation tool update checks. |
| `-h, --help`            | Show usage help. |

---

### `admin/host-bootstrap.sh`
Prepares a target Linux machine (VM, remote dev server, or physical host) by installing required developer tooling and wiring environment paths. Run directly on the machine being provisioned.

**Usage:**
```bash
bash ~/Projects/bag-of-parts/admin/host-bootstrap.sh [OPTIONS] [JJ_OPTIONS]
```

**Options & Modes:**
| Option | Description |
| :--- | :--- |
| *(default / `--all`)* | **[Audience A]** Full interactive development host setup: installs `jj`, provisions `~/.bashrc.d` with `~/.local/bin` PATH loader, and symlinks `~/.local/lib/dev-bootstrap`. |
| `-l, --lib-only, --headless` | **[Audience B]** Headless production server setup: installs `jj` and the shared platform library (`~/.local/lib/dev-bootstrap`), skipping interactive editor conveniences. |
| `-h, --help` | Displays usage instructions and forwarded options. |

---

### `site-profile` (Global CLI)
Manages external site profiles and secrets under `~/.config/<project>/` with automatic repository root discovery, interactive menus, schema validation, and legacy in-repo migration support.

**Usage:**
```bash
site-profile [OPTIONS] [SITE]
```

**Options & Flags:**
| Option | Description |
| :--- | :--- |
| `[SITE]` | Target site identifier for initialization or Run N merge. |
| `-M, --merge <FILE> [SITE]` | Merge a skeletal configuration or secrets file onto the template, keeping structure/comments intact, using site data as authoritative, and marking removed fields with `### removed` (supports `merge <file>` subcommand syntax; combine with `--secret` to merge secrets). |
| `-o, --output <FILE>` | Output merged configuration to an explicit destination path (use `-` for stdout preview). |
| `-e, --edit [SITE]` | Open and edit active site configuration (`~/.config/<project>/site-conf/<site>/<project>.conf`) in `$EDITOR`. |
| `-s, --secrets, --secret [SITE]` | Open and edit external secrets (`~/.config/<project>/secrets/<site>.toml`) in `$EDITOR` (or target secrets when combined with `--merge`). |
| `-p, --path [SITE]` | Print active filesystem paths for the current repository and site. |
| `-l, --list` | List existing configured site profiles. |
| `-v, --validate [SITE]` | Validate profile syntax, template completeness, and `0600` file permissions. |
| `-m, --migrate [SITE]` | Migrate legacy in-repo `site-conf/` profiles and tokens to XDG `~/.config/<project>/`. |
| `-b, --backup [DIR]` | Back up XDG profiles and secrets to a timestamped `0600` tar.gz archive. |
| `-r, --restore <FILE>` | Restore profiles and secrets from a backup archive. |
| `-t, --template <PATH>` | Explicit template file path override. |
| `--site-conf <DIR>` | Explicit site configuration directory override. |
| `--secrets-file <PATH>` | Explicit secrets file path override. |
| `-V, --version` | Display installed version of `site-profile`. |
| `-h, --help` | Show usage help. |

#### Quick Guide: Config Merging & Schema Versions (AI;DR)

**How Merging Works:**
* **Template gives the structure**: Upstream comments, headers, order, and new fields stay pristine.
* **Your values are authoritative**: What you put in your config stays in your config.
* **Nothing is silently deleted**: If an old key drops out of the upstream template, it is kept and marked:
  ```toml
  ### removed [schema 1.4]
  old_setting = "value"
  ```
* **Merge secrets the exact same way**: Add `--secret` (or `-s`):
  ```bash
  site-profile --merge my-secrets.toml --secret prod
  ```

**How Version Numbers Work (`MAJOR.SEQUENCE`):**
Instead of confusing 3-number SemVer, templates and tools use a simple two-number scheme: `schema_version = "MAJOR.SEQUENCE"` (e.g. `1.4`):
* **Same Major (`1.2 -> 1.4`)**: Safe. Only backward-compatible tweaks and new keys. Merges run unattended without breaking your machine.
* **Major Bump (`1.x -> 2.0`)**: Breaking change. Something structural changed; `site-profile` warns you to review the diff before proceeding.

👉 **Transitioning an older project?** Follow the step-by-step Repository Modernization Runbook in the `site-conf-pattern` skill (in `bag-of-skills/skills/site-conf-pattern/SKILL.md`, §8).

---

### `deploy.py`
Stateful deployer implementing the `admin-lifecycle` standard: `deploy --migrate <app>` creates a timestamped `0600` backup, merges the `conf/` template skeleton with the authoritative on-disk config via `dev_bootstrap.merge`, advances `schema_version`, and restarts the service. `install.py` only places artifacts and runs a pre-flight schema audit; daemons/CLIs fail closed (exit 2) on a stale schema via `dev_bootstrap.schema`.

**Usage:**
```bash
./deploy.py --migrate <app> [--config PATH] [--template PATH] [--service UNIT] [--no-restart]
./deploy.py <app> --audit-only   # Pre-flight schema audit; changes nothing
```

---

### `admin/fleet-audit.py`
Audits projects in `~/Projects` for compliance with the bag-of-skills / bag-of-parts standards (symlinked skills, external XDG site configurations, zero in-repo secrets, and global `site-profile` usage).

**Usage:**
```bash
./admin/fleet-audit.py [OPTIONS]
```

**Options & Flags:**
| Option | Description |
| :--- | :--- |
| `--dir <DIR>` | Parent directory containing project checkouts to audit (default: `/home/eric/Projects`). |
| `--reminder, --guide` | Print the copy-paste modernization prompt for low-powered LLMs instead of scanning. |
| `-h, --help` | Show usage help. |

---

### `admin/jj-install.py`
A single-purpose installer and auto-upgrader for Jujutsu (`jj`). Queries the GitHub API for releases, detects CPU architecture, cryptographically verifies archive integrity against GitHub release asset digests or checksum manifests, and performs atomic binary replacement.

**Usage:**
```bash
./admin/jj-install.py [OPTIONS]
```

**Options & Flags:**
| Option | Description |
| :--- | :--- |
| `-v, --version <TAG>` | Install a specific version tag (e.g. `v0.47.1` or `0.47.1`). |
| `-f, --force` | Force re-download and reinstall even if the installed version is current. |
| `--user` | Install to `~/.local/bin` (default for non-root users). |
| `--system` | Install system-wide to `/usr/local/bin` (requires root/sudo). |
| `-d, --dir <PATH>` | Custom destination directory for the `jj` binary. |

---

## Architectural Highlights & Axioms

1. **Jujutsu (`jj`) First**: Default version control tool for all repositories.
2. **Deterministic Site Selection**: No guesswork or shared-disk symlinks; strictly CLI argument `$1` with an interactive numbered menu fallback.
3. **Dual-Mode Target Hierarchy**:
   - **Root/System**: Executables to `/opt/<project>/bin`, configs to `/etc/<project>/`.
   - **User Mode**: Executables to `~/.local/bin`, configs to `~/.config/<project>/`.
4. **Transparent Dotfile Management**: Never modify `~/.bashrc` silently. Always explain what, why, and how it benefits the user before prompting for confirmation to wire up `~/.bashrc.d`.
5. **Zero-Secret XDG Config Architecture**: Upstream `conf/` templates merge non-destructively into external XDG profiles (`~/.config/<project>/site-conf/<site>/`) via the global `site-profile` utility. Concrete secrets never enter the repository.
6. **Lean Invariants in `AGENTS.md` + On-Demand Skill Bundles**: Universal invariants are kept lean in `AGENTS.md` to conserve context window tokens, while specialized skills bundle complete, executable packaging recipes (`build-zipapp.sh`, clean-slate testing runbooks) summoned strictly on demand.
7. **Deferred Technical Debt Tracking (`PROBLEMS-FOR-FUTURE-ME.md`)**: Repositories maintain an explicit, top-level dated log (`PROBLEMS-FOR-FUTURE-ME.md`) capturing intentional technical debt, transition workarounds, and future cleanup triggers directly alongside the codebase.
8. **Workstation Dependency Auditing (`admin/dependencies.sh`)**: Maintains a strict boundary between target runtime artifacts (zero-dependency, stdlib only) and workstation developer tooling (managed user-mode tools: `tomlkit`, `ruff`, `jj`, `xorriso`).
9. **Epoch-Sequence Versioning (`MAJOR.SEQUENCE`)**: Tools, skills, and config templates avoid 3-tier SemVer bikeshedding with a pragmatic two-number schema (`MAJOR.SEQUENCE`, e.g. `1.4`). Same major means backward-compatible unattended updates; bumped major signals a breaking boundary requiring human review.
**Token Efficiency & Hybrid AI Workflow**: The "Director & Actor" model eliminates token anxiety: flat-rate subscriptions handle open-ended ideation and documentation at no extra cost, while usage-metered models handle surgical code execution and commits. See [`docs/token-efficiency-guide.md`](docs/token-efficiency-guide.md).

---

## Repository Contents

```text
bag-of-parts/
├── install.py                 # Stateless installer: platform library + CLIs (Python stdlib)
├── deploy.py                  # Stateful deployer: --migrate with backups, merge, schema gate
├── admin/
│   ├── dependencies.sh        # Workstation & platform dependency auditor & user installer
│   ├── fleet-audit.py         # Multi-project standards compliance auditor (Python)
│   ├── fleet-audit.sh         # Shell runner for fleet-audit.py
│   ├── jj-install.py          # Jujutsu (jj) installer & auto-upgrader (Python)
│   ├── target-switch.sh       # Multi-host target switcher & floating remote synchronizer
│   └── host-bootstrap.sh      # Host bootstrap script (installs jj, ~/.bashrc.d, dev-bootstrap)
├── to-be-deleted/             # Legacy shell scripts staged for retirement
├── templates/                 # Reference wrappers and boilerplates for project onboarding
│   └── admin/
│       ├── site-profile.py    # Reference migration runner
│       └── site-profile.sh    # Reference shell wrapper
├── lib/                       # Shared platform libraries
│   ├── sh/                    # Pure Bash library (symlinked to ~/.local/lib/dev-bootstrap)
│   │   ├── lib-common.sh      # Loader for all platform primitives
│   │   ├── lib-platform.sh    # OS & CPU architecture detection (amd64, arm64, musl targets)
│   │   ├── lib-site.sh        # Deterministic site resolution (CLI argument or interactive menu)
│   │   ├── lib-deploy.sh      # Safe interactive file deployment (diff inspection, chmod/chown)
│   │   ├── lib-secret.sh      # Shell wrapper around diceware CLI & proof-of-capture ceremony
│   │   ├── lib-cidata.sh      # NoCloud Cloud-Init ISO generation helper
│   │   └── lib-telemetry.sh   # Healthchecks.io & NTFY push telemetry helpers
│   └── python/                # Pure Python package (PEP 621, registered via .pth file)
│       ├── pyproject.toml
│       └── dev_bootstrap/
│           ├── __init__.py
│           ├── paths.py       # Repo discovery, project naming, and XDG base paths
│           ├── security.py    # chmod/chown enforcement, secure_write, atomic backups
│           ├── schema.py      # Fail-closed schema_version startup gate (exit 2 on stale schema)
│           ├── merge.py       # Comment-preserving INI/TOML line merge engine
│           ├── migration.py   # Legacy credential scanner, extraction, and line removal
│           ├── archive.py     # 0600 backup tarball creation, inspection, and restore
│           ├── secret.py      # Diceware passphrase generator & proof-of-capture ceremony
│           ├── site_profile.py# CLI entry point, interactive menus, action dispatcher
│           └── wordlists/     # Canonical EFF large wordlist (7,776 words)
├── docs/
│   ├── design.md                      # Client/remote architecture and distribution design notes
│   ├── anti-patterns.md               # Catalog of rejected patterns, traps, and approved alternatives
│   └── remote-development-workflow.md # Peer Jujutsu sync & direct SSH deployment workflow
├── PROBLEMS-FOR-FUTURE-ME.md      # Dated log tracking deferred technical debt and cleanup triggers
└── README.md
```

Agent skills (`skills/`) and `AGENTS.md` live in the sibling [`bag-of-skills`](https://github.com/in3x/bag-of-skills) repository and are linked per-project by `bag-of-skills/install.py`.

---

## Deferred Technical Debt & "Problems for Future Me"

To maintain engineering momentum without losing track of necessary cleanups, repositories adhere to the **`PROBLEMS-FOR-FUTURE-ME.md`** standard:

- **Why It Exists:** During rapid development or cross-machine migrations, you frequently introduce temporary workarounds or compatibility bridges (such as backward-compatible fallback checks while secondary machines catch up). If buried in code comments, these temporary measures become permanent clutter. If logged in external issue trackers, they lose direct context with the code.
- **The Human Benefit:** A human developer or operator can open `PROBLEMS-FOR-FUTURE-ME.md` at any time to understand *what* is deferred, *when* it was logged, *why* it exists, and the exact *trigger* for deleting or resolving it—without needing to parse internal agent instruction files.
- **Entry Standards:** Every entry must be dated (`YYYY-MM-DD`) and include the problem description, reason for deferral, and resolution criteria.

---

## Distribution Notes & Packaging Rationale

*(Or: "Why isn't this packaged as a `.deb` or `.rpm`?")*

If you are inspecting how the headless platform library (`lib/` $\rightarrow$ `dev-bootstrap`) is distributed and wondering why we didn't just build native `.deb` or `.rpm` packages with repository metadata:

1. **The PGP & Repository Hosting Tax**:
   Maintaining dual packaging pipelines for Debian/Ubuntu (`apt`, `.deb`, GPG keyrings) and RHEL/Rocky/CentOS (`dnf`, `.rpm`, `createrepo`, RPM signing) for a lightweight set of POSIX/Bash libraries creates massive operational friction. Dealing with expired signing keys, distro repository hosting, and custom `/etc/apt/sources.list.d/` or `/etc/yum.repos.d/` drops was consciously deferred as *"a problem for future me."*

2. **Heterogeneous & Air-Gapped Target Fleets**:
   Our operational targets span Ubuntu development seats, Debian appliances, RHEL/Rocky servers with active SELinux, and isolated lab nodes without direct outbound internet access. A self-extracting tarball bundle (`dev-bootstrap.tar.gz`) combined with standard `curl` and `tar` operates reliably across all distros without package manager locks or internet repository dependencies.

3. **Two-Stage Workflow: Testing vs. Production**:
   - **Rapid Testing & Debugging**: During active development, code is synchronized directly from WSL to target hosts using `rsync` for sub-second, zero-commit iteration.
   - **Cold Standalone Deployment**: When a project's standalone deployment script (e.g. `install.py` runs on an unprovisioned or out-of-date target, it detects the missing or outdated library, notifies the operator with full transparency, and offers to download and extract the verified headless release kit to `/usr/local/lib/dev-bootstrap` (system mode) or `~/.local/lib/dev-bootstrap` (user mode).

4. **Semantic In-Place Upgrades Without Dependency Rot**:
   Instead of attempting complex multi-version garbage collection without a package database:
   - **Minor/Patch updates** (`1.1.0` $\rightarrow$ `1.2.0`) are strictly backward-compatible and upgrade in-place, preserving a single `.bak` directory for instant rollback.
   - **Major versions** (`v1/`, `v2/`) live in side-by-side directories only if breaking API shifts ever occur, ensuring older projects remain undisturbed without leaving orphaned patch directories behind.
