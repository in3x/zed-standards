# Design Document: Remote Architecture & Standards Distribution

## 1. Problem Statement & Architecture Context

When using Zed in a client-remote architecture—where the **Zed GUI client runs on Windows** and development takes place on **remote Linux VMs** (via SSH, WSL, or virtual machines)—global configuration cannot follow traditional single-machine patterns.

### The Client / Remote Divide

Zed discovers instructions and agent skills through two distinct tiers:

```
[ Windows Host (Zed Client GUI) ]
  ├── %APPDATA%\Zed\AGENTS.md              <-- Global personal instructions
  └── %USERPROFILE%\.agents\skills\        <-- Global agent skills catalog
             │
             │ Remote Connection (SSH / WSL)
             ▼
[ Remote Linux VM (Development Target) ]
  ├── ~/.config/zed/AGENTS.md              <-- IGNORED by Windows Zed client
  ├── ~/.agents/skills/                    <-- IGNORED by Windows Zed client
  └── /path/to/project/ (Workspace Root)
      ├── AGENTS.md                        <-- RECOGNIZED (Project-scoped rules)
      └── .agents/skills/                  <-- RECOGNIZED (Project-scoped skills)
```

1. **Global Configuration Lives on the Client**:
   The Zed client GUI resolves global configuration (`AGENTS.md` and global skills) **locally on Windows**. It never queries `~/.config/zed` or `~/.agents/skills` on the remote Linux host.
2. **Remote Filesystem Isolation**:
   Running a naive install script on a remote Linux VM that links to `~/.config/zed` and `~/.agents/skills` results in an invisible installation: the Windows Zed client remains unaware of these standards.
3. **Cross-Boundary Symlink Infeasibility**:
   - Creating Linux symlinks on NTFS/DrvFS (e.g., `/mnt/c`) produces WSL-specific reparse points that standard Windows Win32 processes cannot resolve (*"The file cannot be accessed by the system"*).
   - Remote Linux VMs connected over network SSH have no access to the Windows host filesystem at all.

---

## 2. Core Decisions & Technical Strategy

### Decision: Project-Local Linking with Local Version-Control Exclusion

Instead of attempting to sync files back to the Windows host or requiring manual file management on Windows, standards and skills are linked directly into each project workspace on the remote Linux VM.

```
~/Projects/
├── bag-of-skills/                 # Canonical upstream skills/spec repository
│   ├── AGENTS.md
│   └── skills/
│       ├── package-scaffolding/
│       ├── script-conventions/
│       └── ...
├── bag-of-parts/                  # Canonical upstream runtime tooling repository
│   └── lib/                       # Shared platform libraries
└── target-project/                # Any active development repository
    ├── AGENTS.md                  -> symlink to ~/Projects/bag-of-skills/AGENTS.md
    ├── .agents/skills            -> symlink to ~/Projects/bag-of-skills/skills
    └── ...
    └── .git/info/exclude          # Excludes AGENTS.md and .agents/ from version control
```

### Advantages

1. **Native Client Discovery**:
   Because Zed scans `<workspace-root>/AGENTS.md` and `<workspace-root>/.agents/skills/` on the remote workspace, the Windows client automatically discovers all skills and instructions when opening the project.
2. **Zero Windows Host Overhead**:
   Developers do not need to install PowerShell scripts, configure Windows paths, or maintain duplicate copies of markdown files on the Windows filesystem.
3. **Instant Upstream Propagation**:
   When `bag-of-skills` is updated (`jj git fetch` or `git pull`) on the remote VM, all linked projects immediately inherit updated skills and instructions without reinstallation.
4. **Clean Working Copy (No Team Pollution)**:
   Personal standards symlinks must never be pushed to shared upstream repositories. By automatically appending `.agents/` and `AGENTS.md` to `.git/info/exclude`, the files remain untracked and invisible to `jj status` and `git status` without altering shared `.gitignore` files.

---

## 3. Instruction Lifecycle & Collision Handling

When applying `bag-of-skills` / `bag-of-parts` to a target repository:

1. **Skills (`.agents/skills/`)**:
   - Every skill is directory-isolated (`.agents/skills/<skill-name>/`).
   - The bag-of-skills installer creates `.agents/skills` as a single directory symlink to `bag-of-skills/skills`.
   - Existing project-specific skills are preserved without collision.
2. **Instructions (`AGENTS.md`)**:
   - **Scenario A (No existing `AGENTS.md`)**: Symlink `AGENTS.md -> ~/Projects/bag-of-skills/AGENTS.md`.
   - **Scenario B (Existing `AGENTS.md`)**: The installer respects existing repository instructions and leaves the file untouched.
3. **Version Control Safety**:
   - Target `.git/info/exclude` is automatically updated with `.agents/` and `AGENTS.md`.
   - Jujutsu (`jj`) respects `.git/info/exclude` when backed by a Git repository, ensuring working copies remain clean.

---

## 4. Target Host Provisioning (Local Execution)

To minimize startup friction on a newly cloned target Linux machine (whether it is a dev VM, SSH server, cloud instance, or physical server), a two-phase bootstrap pattern is executed **locally on that host**:

1. **Phase 1: Host Provisioning (`admin/host-bootstrap.sh`)**:
   - Run from the cloned `bag-of-parts` repository (`~/Projects/bag-of-parts`).
   - Installs or upgrades Jujutsu (`jj`) to the latest release via `admin/jj-install.py`.
   - Provisions modular `~/.bashrc.d/` directory and prompts before wiring the loader into `~/.bashrc`.
   - Drops `~/.bashrc.d/local-bin.bash` (PATH for `~/.local/bin`).
   - Symlinks `~/.local/lib/dev-bootstrap` to `bag-of-parts/lib/sh` for shared operational helpers.
2. **Phase 2: Project Onboarding (each repo's own installer)**:
   - Run once per cloned or initialized repository (no cross-repo linking):
     ```bash
     cd ~/Projects/<app>
     ~/Projects/bag-of-skills/install.py --project .
     ~/Projects/bag-of-parts/install.py --project .
     ```
   - bag-of-skills links `.agents/skills` and `AGENTS.md`; bag-of-parts links `admin/dependencies.sh`; both update `.git/info/exclude`.

---

## 5. Shared Developer Platform Library (`~/.local/lib/dev-bootstrap`)

To eliminate boilerplate duplication across administrative and operational scripts in multiple repositories, `bag-of-parts` provides a centralized procedural library:

```text
~/.local/lib/dev-bootstrap/ -> ~/Projects/bag-of-parts/lib/sh/
├── lib-common.sh              # Single-line include loader for all modules
├── lib-platform.sh            # OS (linux/darwin) and CPU architecture (amd64, arm64, musl) detection
├── lib-site.sh                # Deterministic site selection (CLI $1 with interactive menu fallback)
├── lib-deploy.sh              # Safe file placement with change detection, diff prompts, and permissions
├── lib-secret.sh              # Shell wrapper around diceware CLI & proof-of-capture ceremony
├── lib-cidata.sh              # NoCloud Cloud-Init ISO generation helper
└── lib-telemetry.sh           # Healthchecks.io & NTFY push notification alerting helpers

~/.local/lib/python3.x/site-packages/dev_bootstrap.pth -> ~/Projects/bag-of-parts/lib/python/
└── dev_bootstrap/             # PEP 621 Python package (importable everywhere)
    ├── secret.py              # Diceware passphrase generator & proof-of-capture ceremony
    ├── site_profile.py        # Universal Stage 1 site profile manager & INI merge engine
    └── wordlists/             # Canonical EFF large wordlist
```

### Usage in Other Repositories
Any management or operational script in any repository on the host can source shared primitives:
```bash
source "${HOME}/.local/lib/dev-bootstrap/lib-common.sh"

ARCH="$(detect_arch_alias)"       # "amd64" or "arm64"
SITE="$(resolve_site "${1:-}")"   # CLI arg or numbered menu
```

---

## 6. The Instruction Hierarchy: Lean Invariants vs. On-Demand Skill Bundles

A key architectural evolution in the split is the decoupling of **Universal Invariants** (`bag-of-skills`) from **Executable Execution Bundles** (`bag-of-parts`):

```text
┌────────────────────────────────────────────────────────────────────────┐
│                   Tier 1: Global Invariants (AGENTS.md)                │
│                                                                        │
│  - Evaluated on EVERY interaction across ALL projects.                 │
│  - Kept strictly lean (under ~100 lines) to conserve context tokens.   │
│  - Enforces: Naming rules, VCS (jj), WSL topology, linter paths.      │
│  - Holds zero packaging boilerplate; points to specialized skills.     │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    │ On-Demand Lookup via skill tool
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│              Tier 2: Specialized Skill Bundles (skills/*/SKILL.md)     │
│                                                                        │
│  - Evaluated ONLY when matching tasks are actively performed.          │
│  - Full self-contained runbooks with executable recipes:               │
│      • package-scaffolding : build-zipapp.sh, install.py templates    │
│      • site-conf-pattern   : admin/site-profile.sh deep merge bundle   │
│      • vm-provisioner-pattern : 2/3-layer model, clean-slate workflow  │
│      • script-conventions  : ~/.bashrc.d and safety preambles          │
└────────────────────────────────────────────────────────────────────────┘
```

### Architectural Principles:
1. **Context Window Hygiene & Token Economics:**
   Loading monolithic runbooks on every interaction burns tokens and pollutes the model's working memory with irrelevant rules. Tier 1 (`AGENTS.md`) provides the architectural index, while Tier 2 (`skills/`) provides deep domain knowledge on demand.
2. **Bundling Build & Packaging with the Pattern:**
   A skill must not be merely a conceptual description; it should bundle the exact build scripts, test runners, and installer recipes required to deliver that pattern.
3. **Automated Distribution:**
   `bag-of-skills/install.py` ensures that when a new capability or updated build recipe is introduced to `bag-of-skills/skills/`, every active repository immediately inherits it without manual synchronization.
Because `~/.local/lib/dev-bootstrap` is a symlink to `bag-of-parts/lib/sh`, improvements made to platform primitives are instantly available across all repositories on that host without running secondary deployment commands.

---

## 6. Two Audiences: Dual-Purpose Repository Architecture

This body of work serves two distinct audiences with different requirements:

```
Audience A: Developer Workstations & Interactive AI Sessions
┌──────────────────────────────────────────────────────────────────┐
│ • Needs: AGENTS.md + .agents/skills/ + dev-bootstrap library     │
│ • Installed via: ./install.py --project <path>  OR  --all        │
│ • Tooling: explicit ./install.py --project CLI workflow          │
└──────────────────────────────────────────────────────────────────┘

Audience B: Headless Servers, Automation, CI/CD, & Production Nodes
┌──────────────────────────────────────────────────────────────────┐
│ • Needs: dev-bootstrap library ONLY (~/.local/lib/dev-bootstrap) │
│ • Installed via: ./install.py --lib-only                         │
│ • Tooling: jj-install.py, lib-deploy, lib-site, lib-telemetry   │
│ • Zero AI overhead: does not install editor agent skills/prompts │
└──────────────────────────────────────────────────────────────────┘
```

### Decoupling Strategy & Structural Boundaries
To ensure that splitting these two concerns into separate repositories in the future is a zero-friction operation:
1. **The Declarative "Brain"** (`AGENTS.md`, `skills/`): Contains all LLM agent instructions, architectural axioms, and skill catalogs.
2. **The Procedural "Muscle"** (`lib/`, `admin/`): Contains standalone POSIX/Bash shell scripts that execute deployments, binary installations, and hardware/OS detection.
3. **The Installer Entry Points**:
   - `install.py --lib-only` provisions solely the procedural platform library.
   - `admin/host-bootstrap.sh --lib-only` sets up headless production servers without editor artifacts.

---

## 7. The Three Operational Topologies & Hybrid Debugging Architecture

The ecosystem accommodates three operational models:

### Topology 1: Pure Local Workstation
Single machine running both the Zed GUI and local development (Linux / macOS).
- **Execution**: Run `./install.py --all` to link global configuration (`~/.config/zed/AGENTS.md`), global skills (`~/.agents/skills/`), and the shared library (`~/.local/lib/dev-bootstrap`).
- **Discovery**: Zed natively inspects its local configuration directory.

### Topology 2: Two-Tier Client-Remote
Zed GUI runs on a local desktop (e.g. Windows); code authoring, terminals, and VCS run inside a remote Linux VM or WSL.
- **Client Discovery Limitation**: The Windows Zed client cannot read global paths on the remote Linux VM (`~/.config/zed`).
- **Solution**: Run `admin/host-bootstrap.sh` on the Dev Host to install `jj` and `dev-bootstrap`, then link standards directly into each workspace root via `install.py --project <path>`. Zed scans `<workspace-root>/.agents/skills` and `<workspace-root>/AGENTS.md` over SSH/WSL.

### Topology 3: Three-Tier Hybrid Target Echo (Cross-Distribution Development & Debugging)
Code is authored on a general-purpose Dev Host (Tier 2, e.g. Ubuntu / WSL), but deployed, executed, and debugged on a specialized Target Node (Tier 3, e.g. Red Hat Enterprise Linux / Rocky / CentOS with SELinux enforcement).

```text
[ Tier 1: Windows Client (Desktop GUI) ]
       │
       ├── Window 1 (SSH / WSL to Dev Host: Ubuntu)  -> Code authoring & jj VCS
       │
       └── Window 2 (SSH to Target Node: Red Hat)     -> Native SELinux & daemon debugging
                    │
   Direct Peer Sync (sub-second over LAN/SSH, ZERO GitHub round-tripping)
                    ▼
[ Tier 3: Target Execution Node (Red Hat / Appliance) ]
   • Receives direct sync into its local working copy
   • Window 2's Zed Agent runs NATIVELY on Red Hat:
     - Direct access to SELinux: `ausearch -m avc -ts recent`, `audit2allow`
     - Direct access to systemd: `journalctl -u my-daemon -f`
     - Direct access to RHEL configuration: `/etc/sysconfig/`
```

#### The Direct Peer Sync Advantage
Developing on Ubuntu and testing on Red Hat often involves fast-paced, experimental trial-and-error (e.g. adjusting SELinux policy rules or license server ports). Round-tripping every small change through GitHub (`git push` -> GitHub -> `git pull` on Red Hat) creates severe workflow friction and pollutes shared git history.

Instead, code is synchronized directly from Tier 2 to Tier 3 in milliseconds:
- **Via Peer Jujutsu / Git Remote**:
  Add the Red Hat machine as an SSH remote on the Dev Host:
  ```bash
  jj git remote add rhel-target ssh://rhel-target/home/user/Projects/my-app
  jj git push --remote rhel-target
  ```
- **Via Direct rsync**:
  ```bash
  rsync -avz --exclude='.git' --exclude='.jj' ~/Projects/my-app/ rhel-target:~/Projects/my-app/
  ```

#### The Dual-Window Benefit
- **Window 1 (Ubuntu Dev Host)**: Agent focuses on feature logic, code structure, and clean version control.
- **Window 2 (Red Hat Target Node)**: Agent operates directly within the RHEL environment, diagnosing daemon crashes, reading audit logs, compiling SELinux `.te` policies with `checkmodule`, and testing systemd services without requiring SSH wrapper commands.
