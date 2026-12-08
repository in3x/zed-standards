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

6. **Workstation Dependency Auditing & The Runtime vs Tooling Boundary**:
   - **Target Runtime Artifacts** (e.g. zipapps) strictly enforce zero third-party pip dependencies and standard library purity.
   - **Operator Workstations (WSL)** maintain first-class development and admin dependencies via [`admin/dependencies.sh`](#admindependenciessh) to avoid reinventing existing wheels (e.g. `tomlkit` for comment-preserving TOML merging, `ruff` for linting, `xorriso` for ISO generation).
   - `admin/dependencies.sh --check` audits the workstation without side effects; `admin/dependencies.sh --install` manages user-space tools cleanly without root.

---

## 3. Packaging, Building & Validation Bundle

Every standalone Python utility should include these canonical build and lifecycle runners in `scripts/`:

### A. Standalone Zipapp Builder (`scripts/build-zipapp.sh`)
Packages `src/<package>/` into `dist/<project>.pyz` using pure Python 3.9+ standard library, with an automated guard that fails the build if third-party pip dependencies are detected:

```bash
#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

PROJECT="$(basename "$REPO_ROOT")"
SRC_DIR="$REPO_ROOT/src"
DIST_DIR="$REPO_ROOT/dist"
OUT="$DIST_DIR/${PROJECT}.pyz"

# Enforce Python stdlib-only imports (fail if site-packages imported)
forbidden=$(grep -rEho '^\s*(import|from)\s+[a-zA-Z_][a-zA-Z_0-9.]*' "$SRC_DIR" --include='*.py' \
    | sed -E 's/^\s*(import|from)\s+//' | cut -d. -f1 | sort -u \
    | while read -r mod; do
        python3 - "$mod" <<'PYEOF' || echo "$mod"
import importlib.util, sys, sysconfig
stdlib = sysconfig.get_path("stdlib")
spec = importlib.util.find_spec(sys.argv[1])
if spec is None or spec.origin is None:
    sys.exit(1)
origin = spec.origin
if origin in ("frozen", "builtin", "built-in"):
    sys.exit(0)
if "site-packages" in origin or "dist-packages" in origin or not origin.startswith(stdlib):
    sys.exit(1)
sys.exit(0)
PYEOF
    done)

if [[ -n "$forbidden" ]]; then
    echo "[-] Error: non-stdlib imports detected: $forbidden" >&2
    exit 1
fi

mkdir -p "$DIST_DIR"
rm -f "$OUT"
python3 -m zipapp "$SRC_DIR" \
    --output "$OUT" \
    --python "/usr/bin/env python3" \
    --main "${PROJECT//-/_}.__main__:main"
chmod +x "$OUT"

echo "[+] Built $OUT ($(stat -c%s "$OUT") bytes)"
"$OUT" --version
```

### B. User-Mode Installer (`scripts/install.sh`)
Installs the executable zipapp into `~/.local/bin/`, libraries to `~/.local/lib/`, links configuration, and offers the `~/.bashrc.d` drop-in:

```bash
#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

PROJECT="$(basename "$REPO_ROOT")"
BIN_DIR="${HOME}/.local/bin"
LIB_DIR="${HOME}/.local/lib/${PROJECT}"
CONFIG_DIR="${HOME}/.config/${PROJECT}"
TARGET="${BIN_DIR}/${PROJECT}"

# 1. Build zipapp if missing
[[ -f "$REPO_ROOT/dist/${PROJECT}.pyz" ]] || "$SCRIPT_DIR/build-zipapp.sh"

# 2. Install executable and library copy
mkdir -p "$BIN_DIR" "$LIB_DIR"
cp -r "$REPO_ROOT/src" "$LIB_DIR/"
cp "$REPO_ROOT/dist/${PROJECT}.pyz" "$TARGET"
chmod +x "$TARGET"

# 3. Link configuration templates and site profiles
mkdir -p "$CONFIG_DIR"
rm -rf "$CONFIG_DIR/conf"
ln -s "$REPO_ROOT/conf" "$CONFIG_DIR/conf"
if [[ ! -e "$CONFIG_DIR/site-conf" && -d "$REPO_ROOT/site-conf" ]]; then
    ln -s "$REPO_ROOT/site-conf" "$CONFIG_DIR/site-conf"
fi

echo "[+] Installed $TARGET"
"$TARGET" --version
```

### C. Testing Verification Runner
Always run unit tests and formatting before building zipapps:
```bash
/home/eric/.local/bin/ruff check src tests
/home/eric/.local/bin/ruff format --check src tests
python3 -m unittest discover -s tests -v
```
