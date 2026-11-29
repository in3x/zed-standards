---
name: package-scaffolding
description: Instructions for scaffolding, structuring, and deploying packages, daemons, and projects according to standard conventions.
---

# Package Scaffolding Standards

When setting up or standardizing a repository, apply the following structure:

```text
project-root/
├── README.md
├── runners/ (or scripts/) # Host OS execution runners (low-level OS/distro packaging, flock, shutdown)
├── src/<package_name>/    # Control plane package (Python 3.9+ pure stdlib state, crypto, network)
├── admin/                 # Management scripts (site-profile.sh, deploy.sh, upgrade.sh)
├── conf/                  # Canonical upstream configuration templates and defaults
├── site-conf/             # Concrete site profiles (containing real configs for each environment)
│   ├── <site-a>/
│   └── <site-b>/
├── units/                 # Systemd service and timer units (if applicable)
└── docs/                  # Architecture notes and operational guides
```

## Scaffolding & Installation Rules:

1. **Target Hierarchy & The `/opt` + `/usr/local/bin` Symlink Pattern**:
   Explicitly display the detected target paths before performing changes:

   | Role | Root / System Mode | User Mode |
   | :--- | :--- | :--- |
   | **Package Home** | `/opt/<project>/` | `~/.local/lib/<project>/` |
   | **Executables & Runners** | `/opt/<project>/bin/` | `~/.local/bin/` |
   | **Internal Libs / Zipapps**| `/opt/<project>/libexec/` | `~/.local/libexec/<project>/` |
   | **Global Symlinks** | `/usr/local/bin/<cmd>` $\rightarrow$ `/opt/<project>/bin/<cmd>` | None (uses `~/.local/bin` in `$PATH`) |
   | **Configuration** | `/etc/<project>/` | `~/.config/<project>/` |
   | **Data / Storage** | `/var/lib/<project>/` | `~/.local/share/<project>/` |

   - **Self-Contained `/opt/<project>/`**: In system mode, all binaries, internal libraries, and zipapps reside self-contained under `/opt/<project>/`. Never deploy a raw `scripts/` directory to `/opt/<project>/`; all production executables live in `bin/` or `libexec/`.
   - **Symlink Primary Entrypoints into `/usr/local/bin/`**:
     - Create atomic symlinks from `/opt/<project>/bin/<cmd>` into `/usr/local/bin/<cmd>` (and zipapps to `/usr/local/bin/<app>`).
     - **Why this is required**: Eliminates `$PATH` pollution (zero new `$PATH` entries needed since `/usr/local/bin` is in standard `$PATH`), works reliably across interactive shells, non-interactive scripts (`#!/bin/bash`), `sudo`, cron jobs, and systemd service units (`ExecStart=/usr/local/bin/...`).
   - **SELinux & Permissions Guard**:
     - On RHEL/CentOS systems where SELinux is active, execute `restorecon -Rv /opt/<project>` during installation so binaries receive valid `bin_t` contexts, preventing systemd execution blocks.
     - Enforce `0755 root:root` for directories and executables.
   - **Clean Lifecycle**: Uninstallation requires only removing the symlinks in `/usr/local/bin` and removing `/opt/<project>`.

2. **Respectful `~/.bashrc.d` Provisioning (User Mode Fallback)**:
   If running in User Mode or the installed `bin` directory is not in `$PATH`:
   - Bootstrap `~/.bashrc.d/` if missing.
   - **Never modify `~/.bashrc` silently.** If `~/.bashrc` lacks the `~/.bashrc.d/` loader:
     - Show the exact snippet to be added.
     - Explain why (modular drop-ins) and how it benefits them (keeps `~/.bashrc` clean forever).
     - Require explicit user confirmation `[y/N]`.
     - If declined, print the manual PATH command and leave `~/.bashrc` completely untouched.
   - Drop a clean `~/.bashrc.d/<project>.bash` snippet into `~/.bashrc.d/`.

3. **Deterministic Site Selection**:
   - Every management tool that takes a site takes `$1` as the site name.
   - If `$1` is missing, prompt the user with a numbered list of available sites in `site-conf/`.

4. **Two-Stage Lifecycle**:
   - Stage 1 (`site-profile.sh`): Upstream `conf/` $\rightarrow$ `site-conf/<site>/`.
   - Stage 2 (`deploy.sh`): `site-conf/<site>/` $\rightarrow$ Target location (`/etc/<project>/` or `~/.config/<project>/`).
   - In both stages: Run 1 initializes new files; Run N performs a merge/update.

5. **Command Linking & CLI Reference Section**:
   - In READMEs, format all script references as inline clickable anchor links (e.g. [`admin/deploy.sh`](#admindeploysh)).
   - Always include a dedicated Command / CLI Reference section detailing options, side effects, required privileges, and examples.
