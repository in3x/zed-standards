# Problems for Future Me

This file tracks deferred technical debt, transition migrations, and future cleanups for `bag-of-parts` / `bag-of-skills`.

---

### [2026-12-08] Remove Legacy Migration Checks for `.agents/skills` Symlink

- **Issue**: the legacy `install.sh` contained detection and migration logic for upgrading `.agents/skills` from a real directory of individual symlinks to a single directory symlink (`.agents/skills -> bag-of-skills/skills`).
- **Why Deferred**: Repositories are echoed across multiple workstations and test hosts that haven't all executed the new `install.sh` yet.
- **Action for Future Me**: Once all active repositories and mirrored machines have been migrated to the single directory symlink model, simplify `install.py` by removing the legacy directory inspection loop.

---

### [2026-12-25] Split zed-standards into Policy/Skills Spec vs. Runtime Platform Tooling — [RESOLVED 2027-01-02]

- **Resolution**: Successfully split into `bag-of-skills` (spec/markdown skills layer) and `bag-of-parts` (runtime tooling/libraries).

- **Issue**: the old `zed-standards` repo acted both as an architectural specification/skills repo and as a hard runtime dependency containing executable Python/Bash tooling (`site-profile`, `target-switch`, `diceware`, `fleet-audit`, `lib/sh`).
- **Context & Vision**: Split into two distinct domains, now implemented:
  1. `bag-of-skills` (Specification Layer): Pure documentation, markdown agent skills, and `AGENTS.md` guidelines, with its own `install.py` for linking.
  2. `bag-of-parts` (Runtime Engine): The shared Python and Bash tooling installed globally into `~/.local/bin` and `~/.local/lib`.
- **Why Deferred**: Core tools are currently stable and working via symlinks in `~/.local/bin`.
- **Trigger for Future Me**: When additional shared daemons or libraries are added, or when packaging `zed-platform` as a formal pipx / zipapp package.

---

### [2026-12-30] Administrative Lifecycle Standards: Install vs Deploy vs Migrate & Fail-Closed Startup Gate

- **Context & Problem**: Administrative and deployment scripts (`install.py`, `deploy.sh`) frequently conflate stateless binary installation with stateful operational deployment and data/schema migrations. When an upgrade involves data or configuration schema changes, performing migrations blindly inside an installer causes split-brain crashes or clobbers live credentials. Conversely, omitting migrations causes runtime failures if operators forget to run migration steps.
- **The Standard for Future Me**:
  1. **Lifecycle Role Boundaries**:
     - **`install` (Stateless Artifact Payload)**: Builds/copies binaries (`/opt/<app>/` or `~/.local/`), symlinks entrypoints to `/usr/local/bin/`, installs OS dependencies. Never mutates live operational data or converts configuration formats on disk.
     - **Pre-flight Schema Audit**: `install` inspects active disk state (e.g. `/etc/<app>/`); if on-disk `SCHEMA_VERSION` is older than required by the newly installed binary, it emits an unmistakable warning:
       `[!] ATTENTION: Stale configuration schema detected on disk (schema X.Y < required Z.W).`
       `    Run 'deploy.sh --migrate' to upgrade configuration before starting services.`
     - **`deploy --migrate` (Explicit Migration & Activation)**: Dedicated migration flag/subcommand. Creates timestamped 0600 backups, runs schema transformations, advances on-disk `SCHEMA_VERSION`, and restarts services.
  2. **Universal Merge Engine (`dev_bootstrap.merge`)**:
     - Template under `conf/` provides the AST/skeleton (section order, comments, docstrings, and line 1 `SCHEMA_VERSION`).
     - Config on disk provides authoritative data (live credentials, topics, tokens).
     - New keys inserted with defaults/empty quotes (`""`); removed keys marked `### removed [schema X]`.
  3. **Fail-Closed Runtime Startup Gate**:
     - Daemons and CLI entrypoints must validate `SCHEMA_VERSION` on startup.
     - If on-disk schema version < runtime required schema version, the process refuses to start, logs an actionable fatal error, and exits immediately (`sys.exit(2)`).
     - This gate foolproofs the pipeline: distracted operators or automated tools cannot accidentally run against stale/unmigrated data or skip migration steps.
- **Why Deferred**: Immediate surgical patches are in place for `updates-notify`; formalizing this lifecycle is part of the planned platform tooling refactor in `bag-of-parts`.
- **Trigger for Future Me**: When implementing the universal merge framework in `dev_bootstrap` and refactoring `deploy.py` across fleet repositories.

---

### [2027-01-02] Open architecture decision: distributing code to isolated client machines

- **Context**: Future work likely involves client-specific machines plus the local dev host, each running its own agent with its own API key (billing isolation). The two domains may have no direct network connection; GitHub has been the bridge, with Wormhole as the only credential-safe alternative. Candidate transports: direct SSH peer remote (if a path opens), `jj git bundle` artifacts over a Syncthing-synced drop folder (bundles + reports only — never live-synced working copies, see `docs/anti-patterns.md` #8), or GitHub as durable public archive.
- **Why Deferred**: No audience/client commitments yet; solving this now is premature. The immediate need is just to get work done and tested across machines without shipping to GitHub (`"test it"` / `"retrieve from test"` already cover this via the `target` remote).
- **Open questions for Future Me**: (1) Should client-specific code ever touch public `main@origin`, or should client shipping use a separate remote/bookmark so "shipped" ≠ "public"? (2) Is the anti-patterns doc duplicated in both `bag-of-parts` and `bag-of-skills` intentionally, or should one become canonical with the other linking to it?
- **Trigger**: First actual client engagement, or any need to move code between machines without a network path.

---

### [2027-01-02] Synchronize the updates-notify deploy/merge with the bag-of-parts lifecycle standard

- **Issue**: `updates-notify` has a partial in-repo update of its `deploy.sh` / config merge (`src/updates_notify/deploy_config.py`, `tests/test_reboot_config.py`) that predates the split. It has not been synced down to the `admin-lifecycle` standard yet.
- **Action for Future Me**: Rework `updates-notify`'s `deploy.sh` so that `install` only places artifacts, `deploy --migrate` performs the timestamped-0600-backup + `dev_bootstrap.merge` + `schema_version` advancement + service restart, and its CLIs/daemon gate on `dev_bootstrap.schema.assert_schema_current` (exit 2 on stale schema). Then drop the in-repo partial implementation.
