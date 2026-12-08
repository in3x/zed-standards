# Zed Standards & Developer Platform Library

A centralized repository serving two complementary purposes:
1. **AI Agent Standards & Skills**: Personal engineering standards, architectural axioms, and modular agent skills for use across projects in the Zed editor.
2. **Shared Developer Platform Library (`lib/`)**: Reusable POSIX/Bash operational primitives (platform detection, deterministic site selection, safe file deployment, Diceware secrets, and healthcheck telemetry) for administrative scripts across all repositories.

## Repository Contents

```text
zed-standards/
├── AGENTS.md                  # Personal engineering standards & architectural axioms
├── install.sh                 # Linker script (Bash implementation)
├── install.py                 # Linker script (Python implementation, kept behaviorally aligned with install.sh)
├── admin/
│   ├── jj-install.sh          # Jujutsu (jj) installer & auto-upgrader (Bash)
│   ├── jj-install.py          # Jujutsu (jj) installer & auto-upgrader (Python mirror)
│   ├── target-switch.sh       # Multi-host target switcher & floating remote synchronizer
│   └── host-bootstrap.sh      # Host bootstrap script (installs jj, ~/.bashrc.d, dev-bootstrap)
├── lib/                       # Shared platform library (symlinked to ~/.local/lib/dev-bootstrap)
│   ├── lib-common.sh          # Loader for all platform primitives
│   ├── lib-platform.sh        # OS & CPU architecture detection (amd64, arm64, musl targets)
│   ├── lib-site.sh            # Deterministic site resolution (CLI argument or interactive menu)
│   ├── lib-deploy.sh          # Safe interactive file deployment (diff inspection, chmod/chown)
│   ├── lib-secret.sh          # Diceware passphrase generator & proof-of-capture ceremony
│   ├── lib-cidata.sh          # NoCloud Cloud-Init ISO generation helper
│   ├── lib-telemetry.sh       # Healthchecks.io & NTFY push telemetry helpers
│   └── site-profile.py        # Universal Stage 1 site profile manager & INI merge engine
├── docs/
│   ├── design.md                      # Client/remote architecture and distribution design notes
│   ├── anti-patterns.md               # Catalog of rejected patterns, traps, and approved alternatives
│   └── remote-development-workflow.md # Peer Jujutsu sync & direct SSH deployment workflow
├── skills/
│   ├── package-scaffolding/       # Standard directory layout, zipapp build bundle, root vs. user mode
│   ├── site-conf-pattern/         # Site-specific profile isolation & two-stage merge bundle
│   ├── vm-provisioner-pattern/    # Hypervisor-modular VM provisioning, 2/3-layer model, clean-slate testing
│   ├── script-conventions/        # Bash script naming, templates, ~/.bashrc.d provisioning
│   ├── python-script-conventions/ # Python script structure, PEP 723, CLI/menu site selection
│   ├── json-config-pattern/       # JSON configuration templates, jq/Python deep merges
│   ├── yaml-config-pattern/       # YAML templates, comment preservation, yq/ruamel.yaml
│   ├── toml-config-pattern/       # TOML configuration tables, tomlkit/tomllib patterns
│   └── soml-config-pattern/       # SOML (Sindre's Objectively Marvelous Language) conventions
├── PROBLEMS-FOR-FUTURE-ME.md      # Dated log tracking deferred technical debt and cleanup triggers
└── README.md
```

## Architectural Highlights

1. **Jujutsu (`jj`) First**: Default version control tool for all repositories.
2. **Deterministic Site Selection**: No guesswork or shared-disk symlinks; strictly CLI argument `$1` with an interactive numbered menu fallback.
3. **Dual-Mode Target Hierarchy**:
   - **Root/System**: Executables to `/opt/<project>/bin`, configs to `/etc/<project>/`.
   - **User Mode**: Executables to `~/.local/bin`, configs to `~/.config/<project>/`.
4. **Transparent Dotfile Management**: Never modify `~/.bashrc` silently. Always explain what, why, and how it benefits the user before prompting for confirmation to wire up `~/.bashrc.d`.
5. **Two-Stage Config Lifecycle**: Upstream `conf/` templates (Bash env, JSON, YAML, TOML, SOML) merge non-destructively into `site-conf/<site>/` via `site-profile` tools, which in turn deploy to system targets via deploy tools.
6. **Lean Invariants in `AGENTS.md` + On-Demand Skill Bundles**: Universal invariants are kept lean in `AGENTS.md` to conserve context window tokens, while specialized skills bundle complete, executable packaging recipes (`build-zipapp.sh`, `site-profile.sh`, clean-slate testing runbooks) summoned strictly on demand.
7. **Deferred Technical Debt Tracking (`PROBLEMS-FOR-FUTURE-ME.md`)**: Repositories maintain an explicit, top-level dated log (`PROBLEMS-FOR-FUTURE-ME.md`) capturing intentional technical debt, transition workarounds, and future cleanup triggers directly alongside the codebase—keeping debt visible to human operators without digging through agent configuration files.

## Deferred Technical Debt & "Problems for Future Me"

To maintain engineering momentum without losing track of necessary cleanups, repositories adhere to the **`PROBLEMS-FOR-FUTURE-ME.md`** standard:

- **Why It Exists:** During rapid development or cross-machine migrations, you frequently introduce temporary workarounds or compatibility bridges (such as backward-compatible fallback checks while secondary machines catch up). If buried in code comments, these temporary measures become permanent clutter. If logged in external issue trackers, they lose direct context with the code.
- **The Human Benefit:** A human developer or operator can open `PROBLEMS-FOR-FUTURE-ME.md` at any time to understand *what* is deferred, *when* it was logged, *why* it exists, and the exact *trigger* for deleting or resolving it—without needing to parse internal agent instruction files.
- **Entry Standards:** Every entry must be dated (`YYYY-MM-DD`) and include the problem description, reason for deferral, and resolution criteria.

## Operational Topologies & Workflows

This repository supports three distinct deployment configurations:

### Topology 1: Pure Local Workstation (Native Desktop Zed)
*Single machine running both the Zed GUI and local development (Linux / macOS).*

```bash
# Full local install: links global skills, AGENTS.md, and platform library (~/.local/lib/dev-bootstrap)
./install.sh --all
```
*(See [`install.sh` CLI Reference](#installsh) for all flags and options)*

---

### Topology 2: Two-Tier Client-Remote (Windows Client → Remote Dev Host)
*Zed GUI runs on a Windows workstation; code authoring, terminals, and VCS run inside a remote Linux VM or WSL.*

Because the Windows Zed client does not read global paths on the remote Linux host (`~/.config/zed`), standards are linked directly into each project workspace root on the remote machine:

1. **Bootstrap the Dev Host** (executed once locally on the remote Linux VM / WSL):
   ```bash
   mkdir -p ~/Projects
   git clone git@github.com:in3x/zed-standards.git ~/Projects/zed-standards
   bash ~/Projects/zed-standards/admin/host-bootstrap.sh
   source ~/.bashrc
   ```
   *(See [`admin/host-bootstrap.sh` Reference](#adminhost-bootstrapsh) for arguments)*

2. **Onboard Any Project Workspace** (executed in each cloned project):
   ```bash
   cd ~/Projects/my-app
   ~/Projects/zed-standards/install.sh --project .
   ```
   This links `.agents/skills/*` and `AGENTS.md` and keeps working copies clean via `.git/info/exclude` or `.gitignore`.
   *(To unlink: `~/Projects/zed-standards/install.sh --clean .` — see [`install.sh` Reference](#installsh))*

---

### Topology 3: Three-Tier Hybrid Target Echo (Windows Client → Dev Host → Target Node)
*Dev on Dev Host, e.g. Ubuntu/WSL (Window 1), Test & Debug on Target Node, e.g. RHEL with SELinux (Window 2).*

When developing on a Dev Host, e.g. Debian/Ubuntu or WSL (Tier 2), but targeting deployment and debugging on a Target Node, e.g. Red Hat/Rocky/CentOS (Tier 3), with SELinux enforcement:

```text
[ Windows Client (Desktop GUI) ]
       ├── Window 1 (SSH / WSL to Dev Host, e.g. Ubuntu)  -> Code authoring & jj VCS
       └── Window 2 (SSH to Target Node, e.g. RHEL)        -> Service inspection & daemon debugging
                    │
   Sync from Dev Host to Target Node (sub-second over LAN/SSH, ZERO GitHub round-tripping)
                    ▼
[ Target Node (e.g. RHEL / Appliance) ]
   • Platform Library: Provisioned via rsync + headless bootstrap (or release tarball)
   • Target Workspace: Synchronized from Dev Host via rsync (or jj peer remote)
```

1. **Initialize the Target Node (Platform Library Setup)**:
   A fresh target node needs the shared runtime library (`dev-bootstrap`). This can be provisioned in one of two ways:

   - **Path A: Direct Push from Dev Host via `rsync` (Primary / LAN / Air-Gapped)**:
     From your Dev Host (WSL), push `zed-standards` and run the headless bootstrap remotely:
     ```bash
     # 1. Sync zed-standards to the target node
     rsync -avz --exclude='.git' --exclude='.jj' ~/Projects/zed-standards/ target-node:~/Projects/zed-standards/

     # 2. Wire ~/.local/lib/dev-bootstrap on the target node
     ssh target-node "bash ~/Projects/zed-standards/admin/host-bootstrap.sh --lib-only"
     ```

   - **Path B: Release Tarball via `curl` (Standalone / Automated CI)**:
     If bootstrapping an independent or cloud target directly without pushing from a Dev Host:
     ```bash
     curl -fsSL https://github.com/<org>/zed-standards/releases/latest/download/dev-bootstrap.tar.gz | tar -xz -C /tmp
     sudo bash /tmp/dev-bootstrap/install.sh --lib-only
     ```

2. **Sync Project Code to the Target Node**:
   Choose the sync method suited to your task:

   - **Rapid Testing & Iteration (`rsync` - Recommended)**:
     Directly sync your active working tree from the Dev Host to the target node without needing `jj` installed on the target:
     ```bash
     rsync -avz --delete \
         --exclude='.git' \
         --exclude='.jj' \
         ~/Projects/my-app/ target-node:~/Projects/my-app/
     ```

   - **Peer Jujutsu Remote (For VCS Revision Tracking)**:
     If the target node has `jj` installed, link it as a direct SSH peer remote:
     ```bash
     # On Dev Host: register the Target Node as an SSH peer remote
     jj git remote add target-node ssh://target-node/home/user/Projects/my-app

     # Push working copy revisions directly:
     jj git push --remote target-node --bookmark main

     # On Target Node: checkout the updated revision
     ssh target-node "cd ~/Projects/my-app && jj --no-pager new main"
     ```

3. **Execution & The "Changes in WSL" Rule**:
   - **Window 1 (Dev Host, e.g. Ubuntu/WSL)**: The single source of truth. All code authoring, configuration adjustments, and version control (`jj`) happen exclusively here.
   - **Window 2 (Target Node, e.g. RHEL)**: Used strictly for runtime validation: running deployment scripts (`sudo ./admin/<pkg>-deploy.sh`), monitoring logs (`journalctl -u my-daemon -f`), and inspecting SELinux denials (`ausearch -m avc -ts recent`).
   - **Feedback Loop**: When a test fails or an SELinux policy needs adjusting on the target node, make all edits on the Dev Host (WSL), re-sync to the target node, and re-test. Never leave ad-hoc, untracked changes on the target node.

4. **Switching Between Multiple Test Target Hosts (`admin/target-switch.sh`)**:
   When testing across multiple remote nodes (e.g. `lake`, `pond`, `monk8`), managing separate JJ remotes creates friction and configuration clutter. The [`admin/target-switch.sh`](#admintarget-switchsh) tool manages a single, floating **`target`** remote in Jujutsu, automates host bootstrap, and cryptographically verifies the remote tree.

   **Per-Repository Isolation (Parallel Multi-Target Testing)**:
   Because Git and Jujutsu remotes are strictly local to each repository (`<repo>/.jj/repo/store/git/config`), `target-switch` operates on a per-workspace basis. You can set Repository A (`systemd-lic-server`) to target `monk8` while setting Repository B (`gitea-config`) to target `lake`, and test both in parallel with zero crosstalk or shared state leakage.

   ```mermaid
   flowchart TD
       A[Run target-switch host] --> B[Check WSL JJ Version & Cache Reminder]
       B --> C[Resolve Remote SSH User & Host]
       C --> D{JJ on Remote Target?}
       
       D -- Missing / Stale --> E[Stream admin/jj-install.sh via SSH]
       D -- Up to Date --> E2{Git on Target?}
       E --> E2
       E2 -- Missing --> E3[Error: Prompt to install git / git-core]
       E2 -- Present --> F{Project Exists on Target?}

       %% COLD SETUP
       F -- No --> G[Seed Project to Target via rsync]
       G --> H[Initialize JJ on Target: jj git init]
       H --> I[Register target Remote in WSL]
       I --> M[Post-Push Sanity & Drift Check]

       %% WARM SWITCH
       F -- Yes --> J[Update target Remote URL in WSL]
       J --> K[jj git push --remote target --bookmark main]
       K --> L[Advance Remote Copy: ssh host jj new main]
       L --> M

       %% VERIFICATION
       M --> N{Commit IDs Match & Tree Clean?}
       N -- Yes --> O[Display Verification Summary: Ready]
       N -- No --> P[Display Divergence Warning & Diff]
   ```

   **Quick Usage:**
   ```bash
   # Switch active target to monk8 and sync main bookmark
   ~/Projects/zed-standards/admin/target-switch.sh monk8

   # Switch to lake and sync a specific feature bookmark
   ~/Projects/zed-standards/admin/target-switch.sh lake -b feature-auth

   # Interactive menu fallback (selects from ~/.ssh/config)
   ~/Projects/zed-standards/admin/target-switch.sh
   ```

---

### Headless Server & CI/CD Pipelines (Audience B)
On production servers, test benches, or CI/CD runners where AI editor skills are not needed:

```bash
# Install only the shared platform library (~/.local/lib/dev-bootstrap):
./install.sh --lib-only

# Or provision the whole host in headless mode:
bash ./admin/host-bootstrap.sh --lib-only
```

---

## Apologies to Future Users: The Distribution Schema

*(Or: "Why isn't this packaged as a `.deb` or `.rpm`?")*

If you are inspecting how the headless platform library (`lib/` $\rightarrow$ `dev-bootstrap`) is distributed and wondering why we didn't just build native `.deb` or `.rpm` packages with proper repository metadata: **we hear you, and we apologize.**

Here is the deliberate engineering rationale (and pragmatic deferral) behind this schema:

1. **The PGP & Repository Hosting Tax**:
   Maintaining dual packaging pipelines for Debian/Ubuntu (`apt`, `.deb`, GPG keyrings) and RHEL/Rocky/CentOS (`dnf`, `.rpm`, `createrepo`, RPM signing) for a lightweight set of POSIX/Bash libraries creates massive operational friction. Dealing with expired signing keys, distro repository hosting, and custom `/etc/apt/sources.list.d/` or `/etc/yum.repos.d/` drops was consciously deferred as *"a problem for future me."*

2. **Heterogeneous & Air-Gapped Target Fleets**:
   Our operational targets span Ubuntu development seats, Debian appliances, RHEL/Rocky servers with active SELinux, and isolated lab nodes without direct outbound internet access. A self-extracting tarball bundle (`dev-bootstrap.tar.gz`) combined with standard `curl` and `tar` operates reliably across all distros without package manager locks or internet repository dependencies.

3. **Two-Stage Workflow: Testing vs. Production**:
   - **Rapid Testing & Debugging**: During active development, code is synchronized directly from WSL to target hosts (`lake`, `pond`, `monk8`) using `rsync` for sub-second, zero-commit iteration.
   - **Cold Standalone Deployment**: When a project's standalone deployment script (e.g. `cadence-deploy.sh`) runs on an unprovisioned or out-of-date target, it detects the missing or outdated library, notifies the operator with full transparency, and offers to download and extract the verified headless release kit to `/usr/local/lib/dev-bootstrap` (system mode) or `~/.local/lib/dev-bootstrap` (user mode).

4. **Semantic In-Place Upgrades Without Dependency Rot**:
   Instead of attempting complex multi-version garbage collection without a package database:
   - **Minor/Patch updates** (`1.1.0` $\rightarrow$ `1.2.0`) are strictly backward-compatible and upgrade in-place, preserving a single `.bak` directory for instant rollback.
   - **Major versions** (`v1/`, `v2/`) live in side-by-side directories only if breaking API shifts ever occur, ensuring older projects remain undisturbed without leaving orphaned patch directories behind.

---

## Command & CLI Reference

Comprehensive documentation for all executable tools provided by this repository.

### `install.sh`
The primary linker and environment provisioning entry point. Used for onboarding project workspaces, installing global standards, or deploying the shared platform library.

**Usage:**
```bash
./install.sh [OPTIONS] [PROJECT_PATH]
```

**Options & Flags:**
| Option | Profile | Description |
| :--- | :--- | :--- |
| `-p, --project <path>` | **Audience A** | Links `.agents/skills/*` and `AGENTS.md` into the specified project workspace. Registers `.agents/` and `AGENTS.md` in `.git/info/exclude` (or `.gitignore` for Jujutsu). Defaults to `.` if `<path>` is omitted. |
| `-a, --all, -g, --global` | **Audience A** | Full host install: links global skills to `~/.agents/skills`, `AGENTS.md` to `~/.config/zed`, and the shared platform library to `~/.local/lib/dev-bootstrap`. |
| `-l, --lib-only, --headless` | **Audience B** | Headless server install: links **only** the shared platform library to `~/.local/lib/dev-bootstrap`. Omits editor skills and AI prompts entirely. |
| `-c, --clean <path>` | Maintenance | Safely unlinks `zed-standards` symlinks (`.agents/skills/*` and `AGENTS.md`) from a project workspace while strictly preserving any project-authored files. Defaults to `.`. |
| `-h, --help` | General | Displays usage help and examples. |

**Examples:**
```bash
# Onboard current repository:
./install.sh --project .

# Onboard specific project:
./install.sh --project ~/Projects/my-app

# Headless server library setup:
./install.sh --lib-only

# Safely unlink standards from a project:
./install.sh --clean ~/Projects/my-app
```

---

### `admin/host-bootstrap.sh`
Prepares a target Linux machine (VM, remote dev server, or physical host) by installing required developer tooling and wiring environment paths. Run directly on the machine being provisioned.

**Usage:**
```bash
bash ~/Projects/zed-standards/admin/host-bootstrap.sh [OPTIONS] [JJ_OPTIONS]
```

**Options & Modes:**
| Option | Description |
| :--- | :--- |
| *(default / `--all`)* | **[Audience A]** Full interactive development host setup: installs `jj`, provisions `~/.bashrc.d` with `~/.local/bin` PATH loader, and symlinks `~/.local/lib/dev-bootstrap`. |
| `-l, --lib-only, --headless` | **[Audience B]** Headless production server setup: installs `jj` and the shared platform library (`~/.local/lib/dev-bootstrap`), skipping interactive editor conveniences. |
| `-h, --help` | Displays usage instructions and forwarded options. |

**Forwarded Jujutsu (`jj-install.sh`) Options:**
Any of these flags are passed directly through to the Jujutsu installer:
- `-v, --version <TAG>`: Install a specific Jujutsu version (e.g. `v0.47.1`).
- `-f, --force`: Force reinstall or update even if the current version matches.
- `--user`: Install to `~/.local/bin` (default for non-root users).
- `--system`: Install system-wide to `/usr/local/bin` (requires root/sudo).
- `-d, --dir <PATH>`: Custom destination directory for the `jj` binary.

**Examples:**
```bash
# Standard dev host setup:
bash ~/Projects/zed-standards/admin/host-bootstrap.sh

# Headless node setup:
bash ~/Projects/zed-standards/admin/host-bootstrap.sh --lib-only

# Force update Jujutsu to latest release:
bash ~/Projects/zed-standards/admin/host-bootstrap.sh --force
```

---

### `admin/jj-install.sh` / `admin/jj-install.py`
A single-purpose installer and auto-upgrader for Jujutsu (`jj`). Queries the GitHub API for releases, detects CPU architecture, and checks installed binary versions before downloading. The Python version mirrors the same flags and behavior. Per the language choice rule in `AGENTS.md`, either implementation may be primary depending on which has the security/readability/speed advantage for the task; keep the pair behaviorally aligned.

**Usage:**
```bash
./admin/jj-install.sh [OPTIONS]
python3 ./admin/jj-install.py [OPTIONS]
```

**Options & Flags:**
| Option | Description |
| :--- | :--- |
| `-v, --version <TAG>` | Install a specific version tag (e.g. `v0.47.1` or `0.47.1`). |
| `-f, --force` | Force re-download and reinstall even if the installed version is current. |
| `--user` | Target `~/.local/bin` (default for standard users). |
| `--system` | Target `/usr/local/bin` (default for root). |
| `-d, --dir <PATH>` | Explicit custom destination directory. |
| `-h, --help` | Displays usage summary. |

**Auto-Upgrade Behavior:**
If `jj` is already present, the installer extracts the current version (e.g. `0.46.0`), compares it against the latest release tag (e.g. `0.47.1`), and only downloads if an upgrade is available.

---

### `admin/target-switch.sh`
Manages the floating `target` remote in Jujutsu, handles switching between test environments (`lake`, `pond`, `monk8`), verifies remote `jj` installation, and cryptographically checks that the target commit tree matches WSL bit-for-bit.

**Usage:**
```bash
./admin/target-switch.sh [OPTIONS] [USER@][TARGET_HOST]
```

**Options & Flags:**
| Option | Description |
| :--- | :--- |
| `TARGET_HOST` | Hostname, SSH alias, or `user@host` (e.g., `lake`, `user@monk8`). If omitted, presents an interactive menu from `~/.ssh/config`. |
| `-u, --user <USER>` | Remote SSH username (optional; defaults to SSH config or current SSH user). |
| `-c, --current, --show` | Displays the currently active target (`user@host` or `host`) and exits. |
| `-p, --project <PATH>` | Local project repository path (defaults to current working directory). |
| `-b, --bookmark <NAME>` | Tracking bookmark to push/sync (default: `main`). |
| `-r, --remote-dir <DIR>` | Custom remote directory path (default: `/home/<user>/Projects/<project>`). |
| `--no-nag` | Suppresses the non-blocking check for Jujutsu updates on WSL. |
| `-h, --help` | Displays usage summary. |

**Examples:**
```bash
# Query active target
./admin/target-switch.sh --current

# Switch active target to monk8
./admin/target-switch.sh monk8

# Switch explicitly specifying user and bookmark
./admin/target-switch.sh user@lake -b feature-auth

# Interactive host selection menu
./admin/target-switch.sh
```

---

### `lib/` (Platform Library Modules)
Shared shell modules symlinked into `~/.local/lib/dev-bootstrap` and available to scripts across all repositories.

| Module | Purpose | Key Functions Provided |
| :--- | :--- | :--- |
| **`lib-common.sh`** | Universal loader | Sources all `lib-*.sh` modules in a single line: `source ~/.local/lib/dev-bootstrap/lib-common.sh`. |
| **`lib-platform.sh`** | Platform detection | `detect_os` (linux/darwin), `detect_arch` (x86_64/aarch64), `detect_arch_alias` (amd64/arm64), `detect_musl_target`, `is_interactive_shell`, `is_ssh_session`. |
| **`lib-site.sh`** | Site resolution | `resolve_site`, `resolve_or_create_site` (validates `$1` or displays sorted interactive menu). |
| **`lib-deploy.sh`** | Safe deployment | `require_root`, `install_file_safely` (`cmp -s` check, diff prompt `[y/d/n/c]`, permissions), `install_symlink`, `restorecon_if_selinux`. |
| **`lib-secret.sh`** | Secrets & Passphrases | `generate_diceware_passphrase` (~75 bits entropy), `generate_friendly_name` (petname identifiers), `proof_of_capture_ceremony`. (Self-contained for host or Cloud-Init injection). |
| **`lib-cidata.sh`** | Cloud-Init ISOs | `build_nocloud_iso` (assembles NoCloud cidata ISO images using `genisoimage`, `mkisofs`, or `xorriso`). |
| **`lib-telemetry.sh`** | Telemetry & Alerts | `provision_ping_hc` (Healthchecks.io), `provision_send_ntfy` (ntfy.sh push alerts), `provision_failure_handler` (ERR trap). |
