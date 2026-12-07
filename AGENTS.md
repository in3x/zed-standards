# Personal Engineering & Architecture Standards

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

## Development Topology & Remote Host Execution
- **Architecture Tiers**:
  - **Client**: Windows workstation running the Zed editor interface.
  - **Development Host (Canonical)**: WSL environment where the repository resides, the agent runs, files are edited, and version control (`jj`) is executed.
  - **Remote Test Environments**: Remote machines (such as `lake`, `pond`, `monk8`, etc.) used for deployment validation and test execution.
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

## Linting & Formatting
- Always run Ruff using `/home/eric/.local/bin/ruff` (e.g., `/home/eric/.local/bin/ruff check --fix .` and `/home/eric/.local/bin/ruff format .`). Do not invoke bare `ruff`.

## Version Control (Jujutsu)
- Use Jujutsu (`jj`) as the default VCS tool rather than raw `git`.
- Always pass `--no-pager` (or set `PAGER=cat`) for read-only Jujutsu commands (e.g. `jj --no-pager status`, `jj --no-pager log`, `jj --no-pager diff`) so interactive pagers do not hang.
- Use `jj --no-pager status`, `jj --no-pager diff`, and `jj --no-pager log` for inspection.
- Describe working copy revisions with clear, concise messages in the imperative mood.

- **Workflow Shorthand**:

  - When instructed to **`"mark it"`** or **`"record it"`**:
    1. Inspect changes: `jj status` and `jj diff --stat`
    2. Describe the active change: `jj describe -m "<message>"`
    3. Seal the revision and open a fresh working copy: `jj new`
    4. Advance tracking bookmark to the sealed revision: `jj bookmark set <branch> -r @-` (defaulting to `main`)

  - When instructed to **`"ship it"`**, **`"land it"`**, or **`"bookmark and push"`**:
    1. Inspect changes: `jj status` and `jj diff --stat`
    2. Describe the active change: `jj describe -m "<message>"`
    3. Seal the revision and open a fresh working copy: `jj new`
    4. Advance tracking bookmark to the sealed revision: `jj bookmark set <branch> -r @-` (defaulting to `main`)
    5. Push updated bookmark & commits to remote: `jj git push --remote origin --bookmark <branch>` (defaulting to `main`)

## Script & Tooling Architecture
- **Language Choice Rule**: Python is the standard when there is a security, readability, or speed advantage. Bash is the standard when the interface to system functionality is simpler in Bash. A mix of Python and Bash is fine when it makes sense structurally (e.g. Python control plane + thin Bash OS runners).
- **Single-Purpose Scripts**: Keep one script to one function (or very closely related functions).
- **Separation of Concerns**:
  1. **Application / Runtime Scripts**: Executables that perform the operational work of the package (`scripts/`).
  2. **Management / Admin Scripts**: Tools for deployment, site profile management, and host upgrades (`admin/`, e.g., `site-profile.sh`, `site-profile.py`).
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

## Command & Documentation Reference Linking
- **Inline, Non-Intrusive Command Links**: Whenever referencing an operational, administrative, or deployment script in READMEs, guides, or workflow instructions, format the script name as a clickable anchor link (e.g. [`admin/gitea-deploy.sh`](#admingitea-deploysh)).
- **Dedicated CLI Reference Section**: Always provide a matching Command/CLI Reference section in the documentation detailing:
  1. Exact command syntax and options/flags.
  2. Purpose, behavioral side effects, and required privileges (root vs. user).
  3. Concrete invocation examples.
- **Principle**: Keep high-level workflows and topology narratives uncluttered while giving operators instant, click-through access to full command mechanics.

## Deterministic Site Selection (CLI or Menu)
- **Zero Magic**: Do not use environment variables, local state files, or hostname guessing to deduce sites.
- **Strict Rule**:
  1. If site argument is passed on CLI (`$1`), validate and use it directly.
  2. If omitted, present an interactive numbered menu listing profiles from `site-conf/`.

## Installation Targets: Root vs. User Mode & The `/opt` Symlink Standard
Always explicitly display the chosen target paths to the user before applying changes.

- **System Mode (Run as Root / Sudo)**:
  - **Self-Contained Home**: `/opt/<project>/`
  - **Executables & Runners**: `/opt/<project>/bin/`
  - **Internal Libs & Zipapps**: `/opt/<project>/libexec/`
  - **Universal Symlinks**: `/usr/local/bin/<cmd>` $\rightarrow$ `/opt/<project>/bin/<cmd>`
  - **Configuration**: `/etc/<project>/`
  - **Data / Storage**: `/var/lib/<project>/`
  - **Architecture Rationale**: All application assets reside strictly self-contained within `/opt/<project>/`. Primary command entrypoints and runners are symlinked into `/usr/local/bin/`. This eliminates `$PATH` pollution (since `/usr/local/bin` is already in global `$PATH`), works seamlessly across interactive shells, non-interactive scripts (`#!/bin/bash`), `sudo`, cron, and systemd units (`ExecStart=/usr/local/bin/...`), and ensures uninstallation is as simple as unlinking and running `rm -rf /opt/<project>`.
  - **SELinux & Permissions Guard**: On RHEL/CentOS systems where SELinux is active, installers must execute `restorecon -Rv /opt/<project>` to ensure binaries receive the `bin_t` context, avoiding systemd execution denials. Directory and executable permissions must be enforced at `0755 root:root`.
  - **Note**: Never deploy an unorganized `scripts/` directory directly to `/opt/<project>/`. Production executables must reside in `bin/` or `libexec/`.

- **User Mode (Run as Regular User)**:
  - Executables: `~/.local/bin/`.
  - Internal Libraries: `~/.local/lib/<project>/`.
  - Configuration: `~/.config/<project>/`.
  - Data: `~/.local/share/<project>/`.

## Low-Friction PATH & Environment Setup (`~/.bashrc.d`)
- **Never touch a user's `~/.bashrc` invisibly or unprompted**:
  - If `~/.bashrc` does not source `~/.bashrc.d/`, **ask for explicit confirmation [y/N] before modifying `~/.bashrc`**.
  - Clearly explain:
    1. **What** will be appended (display the exact code snippet).
    2. **Why** it is needed (enables modular drop-in scripts without editing `~/.bashrc`).
    3. **How it benefits them** (future tools/packages install their PATH and env vars cleanly into isolated `~/.bashrc.d/<app>.bash` files without touching core dotfiles).
  - If declined, respect their choice and display the manual export command.
  - Once approved, place `~/.bashrc.d/<project>.bash` into `~/.bashrc.d/`.

## Configuration & Two-Stage Merge Lifecycle
- **`conf/` owns all templates**: Stores canonical upstream configuration templates and defaults (Bash env, JSON, YAML, TOML, SOML).
- **`site-conf/` holds concrete site configs**: Under `site-conf/<site-id>/`, store actual configuration files with non-secret site values.
- **Structured Deep Merges**: Upstream changes must add new keys/defaults into site profiles without clobbering site-specific customizations.
- **Two-Stage Lifecycle**:
  - **Stage 1 (Upstream Template -> Site Profile)**: Handled by `site-profile.sh` or `site-profile.py`. Copies on first run; performs a structured deep merge on subsequent runs.
  - **Stage 2 (Site Profile -> Target Location)**: Handled by deployment scripts. Copies on first run; diffs and prompts before merging on subsequent runs.
