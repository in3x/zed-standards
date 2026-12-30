# Personal Engineering & Architecture Standards

## Model Execution Split (Token & Workflow Hygiene)
- **Design thread (operator-selected)**: Use for architecture, non-trivial Python/Bash logic, and tricky debugging. Do not run `jj` or routine `ruff` passes.
- **Plumbing thread (operator-selected, fresh thread)**: Run `/home/eric/.local/bin/ruff`, execute `ssh "$TARGET_HOST"` test loops, drain `STANDARDS-QUEUE.md`, and run `"mark it"` / `"ship it"` `jj` shorthands.

## General Principles
- Fix problems at the root cause; avoid surface-level patches.
- Keep changes minimal, surgical, and idiomatic to the project.
- Do not commit changes or modify remote state unless explicitly instructed.
- Prefer low-friction, deterministic solutions over clever magic.

## File & Directory Naming Conventions
- **Always use hyphens (`-`) for file and directory names**: e.g., `ssh-config.example`, `apply-all-updates.sh`, `conditional-reboot.service`.
- **Never use underscores (`_`)** unless strictly mandated by language specification or runtime import requirements:
  - Python packages, module files, and test files (`__init__.py`, `test_security.py`) where Python's `import` statement or `unittest` module loader requires valid Python identifier syntax.
  - All other assets, configuration templates, shell scripts, and documentation MUST strictly use hyphens.

## Script & Tooling Architecture
- **Language Choice Rule**: Python is the standard when there is a security, readability, or speed advantage. Bash is the standard when the interface to system functionality is simpler in Bash. A mix of Python and Bash is fine when it makes sense structurally (e.g. Python control plane + thin Bash OS runners).
- **Single-Purpose Scripts**: Keep one script to one function (or very closely related functions).
- **Separation of Concerns**:
  1. **Application / Runtime Scripts**: Executables that perform the operational work of the package (`scripts/`).
  2. **Management / Admin Scripts**: Tools for deployment, host bootstrap, and multi-environment orchestration (`admin/`, e.g., `deploy.sh`, `host-bootstrap.sh`, `target-switch.sh`).
- **Script Naming**: Strictly `<app>-<function>.sh` or `<app>-<function>.py`.
- **Dynamic Repository Root**:
  - Bash:
    ```bash
    REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    ```
  - Python:
    ```python
    from pathlib import Path
    REPO_ROOT = Path(__file__).resolve().parent.parent
    ```
- **Interpreter & Safety Standards**:
  - Bash: Always start with `set -euo pipefail`.
  - Python: Use `#!/usr/bin/env python3`. For scripts with third-party dependencies, declare inline metadata via PEP 723 (`# /// script`). Prefer standard library when feasible.
- **Never mutate config/secret files with `sed` interpolation of raw user input**: a value containing `|`, `&`, `\`, or re.sub escapes (`\1`, `\g<...>`) corrupts the file or injects replacement text. Use a literal-writing helper instead (e.g. Python `set_config_variable` with a lambda replacement, or the `updates-notify set` CLI).

## Development Topology & Remote Host Execution
- **Architecture Tiers**:
  - **Client**: Windows workstation running the Zed editor interface.
  - **Development Host (Canonical)**: WSL environment where the repository resides, the agent runs, files are edited, and version control (`jj`) is executed.
  - **Remote Test Environments**: Remote machines used for deployment validation and test execution.
- **Remote Testing via SSH**:
  - Discover the active target host via the floating `target` remote in Jujutsu:
    ```bash
    TARGET_HOST=$(target-switch --current 2>/dev/null || ~/Projects/zed-standards/admin/target-switch.sh --current)
    ```
    *(or parse `jj git remote list | awk '/^target / {print $2}'`)*
  - If no `target` remote is configured, ask the operator which test host to use or run `target-switch <host>`.
  - Run tests, deployments, and verification checks on the resolved target host from WSL via SSH:
    ```bash
    ssh "$TARGET_HOST" "<command>"
    # Examples:
    ssh "$TARGET_HOST" "systemctl status <service>"
    ssh "$TARGET_HOST" "sudo /opt/<project>/bin/<cmd> --test"
    ```
- **Changes Done in WSL**:
  - Any code, script, or configuration changes resulting from testing on a remote test environment must be made within WSL. Never edit files, patch code, or maintain working copies directly on remote test hosts.
- **Local Version Control**:
  - Always run Jujutsu (`jj`) locally within WSL on the canonical repository. Never execute `jj` operations across SSH on remote test environments.

## Command & Documentation Reference Linking
- **Inline, Non-Intrusive Command Links**: Whenever referencing an operational, administrative, or deployment script in READMEs, guides, or workflow instructions, format the script name as a clickable anchor link (e.g. [`admin/gitea-deploy.sh`](#admingitea-deploysh)).
- **Dedicated CLI Reference Section**: Always provide a matching Command/CLI Reference section in the documentation detailing:
  1. Exact command syntax and options/flags.
  2. Purpose, behavioral side effects, and required privileges (root vs. user).
  3. Concrete invocation examples.
- **Zero Hardcoded Infrastructure Numbers & Symbolic Reference Pattern**:
  - Never put hardcoded real IP addresses, private subnets, or personal server hostnames in documentation unless explicitly instructed.
  - Always use descriptive symbolic reference names enclosed in angle brackets **`<...>`** (e.g. `<working-vm-host>`, `<truenas-host-ip>`, `<nfs-storage-host>`, `<gateway-ip>`, `<assigned-ip>`).
  - Angle brackets immediately signal to an operator that a value must be substituted with their local environment's configuration and prevent accidental leakage of private infrastructure topologies.
- **Principle**: Keep high-level workflows and topology narratives uncluttered while giving operators instant, click-through access to full command mechanics.

## Skills Discovery Architecture
- **Shared Platform Skills**: Accessible via the project's `.agents/skills` symlink (centralized in `zed-standards/skills`).
- **Project-Specific Committed Skills**: If a repository defines domain skills committed to version control, they reside in `skills/<skill-name>/SKILL.md`. Always check both `.agents/skills/` and local `skills/` when seeking domain instructions.

## Trigger & Invariant Stubs
- **Jujutsu (`jj`)**: Use `jj` rather than `git`, always pass `--no-pager`, and never run `jj` over SSH. On `"mark it"`, `"record it"`, `"ship it"`, `"land it"`, `"bookmark and push"`, `"sync it"`, or `"pull it"`, load [`jj-workflow`](.agents/skills/jj-workflow/SKILL.md).

- **Python Linting**: Run `/home/eric/.local/bin/ruff` (never bare `ruff`); load [`ruff-linting`](.agents/skills/ruff-linting/SKILL.md) for check/format runs.
- **Tracking Logs**: On `"queue standard: <details>"`, `"sync queue: <details>"`, `"drain the queue"`, `"sync standards"`, `"problem for future me: <details>"`, `"defer to future me: <details>"`, `"Anti-pattern: <description>"`, or `"That is an anti-pattern"`, load [`repo-logs`](.agents/skills/repo-logs/SKILL.md). Do not silently log ambiguous deferrals.

- **Defensive & Hardening Testing**: When writing, refactoring, or auditing tests under `tests/security/` (HMAC integrity checks, token expiration, parser literal sanitization, or concurrency stability tests), load [`defensive-testing`](.agents/skills/defensive-testing/SKILL.md). Verify `RUN_SECURITY_TESTS=1` (or `RUN_ADVERSARIAL_TESTS=1`) gating, named target VM resolution (`target-switch` / `jj` `target` remote) with live SSH reachability check, ephemeral keys, non-destructive canaries, and zero hardcoded infrastructure before running `"ship it"`.

## Domain Standards & Specialized Skill Index
Detailed execution runbooks, build scripts, packaging templates, and merge algorithms are encapsulated within specialized Agent Skills. When executing tasks in these domains, consult the matching skill:

- **Site Configuration & Multi-Environment Profiles:**
  Adhere to the [`site-conf-pattern`](.agents/skills/site-conf-pattern/SKILL.md) skill. Enforces zero-secret repositories, global `site-profile` CLI usage, external XDG configurations (`~/.config/<project>/`), and zero-magic deterministic site selection (CLI argument `$1` first, interactive menu fallback; no environment variables or hostname guessing).
- **Package Scaffolding, Packaging & Installation:**
  Adhere to the [`package-scaffolding`](.agents/skills/package-scaffolding/SKILL.md) skill. Enforces the self-contained `/opt/<project>/` root hierarchy with `/usr/local/bin` symlinks for system mode, `~/.local/` for user mode, and bundles the standalone `build-zipapp.sh` script (with Python standard library import guard) and install/uninstall runners.
- **Operational Scripting & PATH Wire-Up:**
  Adhere to the [`script-conventions`](.agents/skills/script-conventions/SKILL.md) skill for Bash and [`python-script-conventions`](.agents/skills/python-script-conventions/SKILL.md) for Python. Enforces strict safety preambles (`set -euo pipefail`), dynamic repository roots, and the low-friction `~/.bashrc.d` drop-in rule (never touch `~/.bashrc` without explicit user confirmation).
- **Virtual Machine Provisioning & Cloud-Init:**
  Adhere to the [`vm-provisioner-pattern`](.agents/skills/vm-provisioner-pattern/SKILL.md) skill. Enforces the 2/3-layer deployment model (host provisioning -> application setup -> optional fleet maintenance), Netplan v2 MAC address matching, thin-provisioned sparse zvols, and the single-command provisioning pipeline.
- **Jujutsu VCS Shorthands:**
  Adhere to the [`jj-workflow`](.agents/skills/jj-workflow/SKILL.md) skill for inspection, imperative descriptions, bookmark updates, and `"mark it"` / `"ship it"` sequences.
- **Python Linting & Formatting:**
  Adhere to the [`ruff-linting`](.agents/skills/ruff-linting/SKILL.md) skill for `/home/eric/.local/bin/ruff` check and format passes.
- **Short-Horizon Queue, Deferred Debt & Anti-Patterns:**
  Adhere to the [`repo-logs`](.agents/skills/repo-logs/SKILL.md) skill for `STANDARDS-QUEUE.md`, `PROBLEMS-FOR-FUTURE-ME.md`, and `docs/anti-patterns.md`.
- **Defensive Security & Regression Testing:**
  Adhere to the [`defensive-testing`](.agents/skills/defensive-testing/SKILL.md) skill. Enforces explicit `RUN_SECURITY_TESTS=1` (or `RUN_ADVERSARIAL_TESTS=1`) opt-in gating, named target VM resolution with live SSH reachability verification, ephemeral/dummy HMAC secrets, non-destructive validation canaries, bounded concurrency limits, and `<sacrificial-vm-host>` documentation hygiene for public repositories.
