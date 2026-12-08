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

## Skills Discovery Architecture
- **Shared Platform Skills**: Accessible via the project's `.agents/skills` symlink (centralized in `zed-standards/skills`).
- **Project-Specific Committed Skills**: If a repository defines domain skills committed to version control, they reside in `skills/<skill-name>/SKILL.md`. Always check both `.agents/skills/` and local `skills/` when seeking domain instructions.

## Deferred Technical Debt & Future Tasks (`PROBLEMS-FOR-FUTURE-ME.md`)
- Maintain a top-level file named `PROBLEMS-FOR-FUTURE-ME.md` in repository roots to log non-immediate issues, deferred technical debt, transition cleanups, and architectural items that need attention in the future.
- **Entry Format & Rules**:
  1. **Dated Entries**: Every logged issue must be clearly marked with its creation date (`YYYY-MM-DD`).
  2. **Context & Triggers**: Describe the problem, why it is deferred (e.g. backward-compatibility transition window), and the trigger or criteria for resolving or deleting it.
- **Triggers & Intent Handling**:
  - **Explicit Command**: When instructed with **`"problem for future me: <details>"`** or **`"defer to future me: <details>"`**, immediately append the dated entry to `PROBLEMS-FOR-FUTURE-ME.md`.
  - **Thinking Out Loud / Ambiguous Intent**: If the operator is thinking out loud, pondering deferral, or weighing alternatives without a direct command, **do not log it silently**. Ask: *"Would you like me to log that in `PROBLEMS-FOR-FUTURE-ME.md`?"*

## Anti-Pattern Documentation (`docs/anti-patterns.md`)
- Maintain a dedicated document named `docs/anti-patterns.md` alongside design and architecture specs to record rejected patterns, architectural traps, and false assumptions.
- **Format**: Each anti-pattern must document: **The Anti-Pattern**, **Why It Fails / Root Cause**, and **The Approved Pattern / Alternative**.
- **Triggers & Confirmation Workflow**:
  - **Explicit Declaration**: When instructed with **`"Anti-pattern: <description>"`**, synthesize and record the entry directly.
  - **Conversational Declaration ("That is an anti-pattern")**: If the operator declares *"That is an anti-pattern"* or *"This is an anti-pattern"* without providing full details:
    1. Infer the anti-pattern, its failure mode, and the approved alternative from the preceding conversation.
    2. **Present the draft entry to the operator and ask for confirmation before saving it to `docs/anti-patterns.md`**.

## Domain Standards & Specialized Skill Index
Detailed execution runbooks, build scripts, packaging templates, and merge algorithms are encapsulated within specialized Agent Skills. When executing tasks in these domains, consult the matching skill:

- **Site Configuration & Multi-Environment Profiles:**
  Adhere to the [`site-conf-pattern`](.agents/skills/site-conf-pattern/SKILL.md) skill. Enforces zero-magic deterministic site selection (CLI argument `$1` first, interactive menu fallback; no environment variables or hostname guessing) and the two-stage lifecycle (`conf/` upstream templates $\rightarrow$ `site-conf/<site>/` concrete profiles $\rightarrow$ target deployment).
- **Package Scaffolding, Packaging & Installation:**
  Adhere to the [`package-scaffolding`](.agents/skills/package-scaffolding/SKILL.md) skill. Enforces the self-contained `/opt/<project>/` root hierarchy with `/usr/local/bin` symlinks for system mode, `~/.local/` for user mode, and bundles the standalone `build-zipapp.sh` script (with Python standard library import guard) and install/uninstall runners.
- **Operational Scripting & PATH Wire-Up:**
  Adhere to the [`script-conventions`](.agents/skills/script-conventions/SKILL.md) skill for Bash and [`python-script-conventions`](.agents/skills/python-script-conventions/SKILL.md) for Python. Enforces strict safety preambles (`set -euo pipefail`), dynamic repository roots, and the low-friction `~/.bashrc.d` drop-in rule (never touch `~/.bashrc` without explicit user confirmation).
- **Virtual Machine Provisioning & Cloud-Init:**
  Adhere to the [`vm-provisioner-pattern`](.agents/skills/vm-provisioner-pattern/SKILL.md) skill. Enforces the 2/3-layer deployment model (host provisioning $\rightarrow$ application setup $\rightarrow$ optional fleet maintenance), Netplan v2 MAC address matching, thin-provisioned sparse zvols, and the single-command provisioning pipeline.
