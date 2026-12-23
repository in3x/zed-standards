---
name: site-conf-pattern
description: Rules and architecture for managing site-specific configuration profiles, CLI/menu resolution, two-stage merge lifecycle, and site-profile scripts.
---

# Site-Conf Pattern Standard

The `site-conf/` pattern decouples generic application code from site-specific infrastructure settings (domains, hostnames, cert paths, ports) without relying on fragile guessing or shared-disk state.

## Directory Layout
```text
project-root/
├── conf/
│   └── <app>.conf           # Canonical upstream template/defaults
└── site-conf/
    ├── <site-a>/            # Concrete production config files for site A
    │   └── <app>.conf       # Tailored config ready for target location
    └── <site-b>/            # Concrete production config files for site B
        └── <app>.conf
```

## Core Principles:

### 1. Concrete Configs over Abstract Envs
- Place actual production configuration files (e.g., `app.ini`, `daemon.conf`) inside `site-conf/<site>/`.
- Avoid intermediate `.env` files unless the application itself is a pure shell script that sources them directly.

### 2. Strictly Deterministic Resolution: CLI Argument or Menu
No hostname guessing, environment variable fallbacks, or hidden state files.

1. **CLI Argument Provided (`$1`):** Validate that `site-conf/$1` exists and use it immediately (supports headless automation).
2. **CLI Argument Omitted:** Present an interactive numbered menu listing all directories in `site-conf/`.

```bash
resolve_site() {
    local target_site="${1:-}"
    if [[ -n "$target_site" ]]; then
        if [[ ! -d "$REPO_ROOT/site-conf/$target_site" ]]; then
            echo "[-] Error: Site profile 'site-conf/$target_site' does not exist." >&2
            exit 1
        fi
        echo "$target_site"
        return
    fi

    local sites=($(find "$REPO_ROOT/site-conf" -mindepth 1 -maxdepth 1 -type d -exec basename {} \; | sort))
    if [[ ${#sites[@]} -eq 0 ]]; then
        echo "[-] Error: No site profiles found in site-conf/." >&2
        exit 1
    fi

    echo "Select a site profile:" >&2
    for i in "${!sites[@]}"; do
        echo "  $((i+1))) ${sites[$i]}" >&2
    done
    read -rp "Selection [1-${#sites[@]}]: " choice
    if [[ ! "$choice" =~ ^[0-9]+$ ]] || (( choice < 1 || choice > ${#sites[@]} )); then
        echo "[-] Invalid selection." >&2
        exit 1
    fi
    echo "${sites[$((choice-1))]}"
}
```

### 3. Dedicated `site-profile.sh` Management Tool
A dedicated script (`admin/site-profile.sh`) manages the profile lifecycle:
- Accepts `<site-name>` as `$1` or falls back to the interactive menu.
- **Run 1 (New Profile):** Copies templates from `conf/` into `site-conf/<site>/`.
- **Run N (Existing Profile):** Performs a structured diff/merge between new upstream keys in `conf/` and the customized `site-conf/<site>/`.

### 4. Local Overrides via `99-*.conf` Drop-Ins
- Node-local exceptions live in drop-in files named `99-*.conf` alongside the main `<app>.conf` (e.g. `99-local.conf`, matching the `conf/99-local.conf.example` convention).
- Precedence is lexical: `<app>.conf` loads first, then every `99-*.conf` in sorted order — later drop-ins override earlier keys.
- Never fork the canonical `site-conf/<site>/` profile for a one-off node tweak; add a `99-*.conf` drop-in instead so Run-N merges stay non-destructive.

---

## 5. Packaging & Building Bundle: `admin/site-profile.sh`

Every repository employing `site-conf/` should include `admin/site-profile.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

TEMPLATE_DIR="$REPO_ROOT/conf"
SITE_CONF_DIR="$REPO_ROOT/site-conf"
PROJECT="$(basename "$REPO_ROOT")"
PROFILE_CONF="${PROJECT}.conf"

# 1. Deterministic site resolution (CLI argument $1 or interactive menu)
resolve_site() {
    local target_site="${1:-}"
    if [[ -n "$target_site" ]]; then
        if [[ ! "$target_site" =~ ^[a-zA-Z0-9_-]+$ ]]; then
            echo "[-] Error: Invalid site ID '$target_site'." >&2
            exit 1
        fi
        echo "$target_site"
        return
    fi

    local -a sites=()
    mapfile -t sites < <(find "$SITE_CONF_DIR" -mindepth 1 -maxdepth 1 -type d -exec basename {} \; 2>/dev/null | sort)
    if [[ ${#sites[@]} -eq 0 ]]; then
        read -rp "New site profile name: " choice
        echo "$choice"
        return
    fi

    echo "Select a site profile:" >&2
    for i in "${!sites[@]}"; do
        echo "  $((i+1))) ${sites[$i]}" >&2
    done
    read -rp "Selection [1-${#sites[@]}]: " choice
    echo "${sites[$((choice-1))]}"
}

# 2. Run 1: Initialize new profile from upstream templates
create_profile() {
    local site="$1"
    local dest="$SITE_CONF_DIR/$site"
    mkdir -p "$dest"
    for tpl in "$TEMPLATE_DIR"/*; do
        [[ -f "$tpl" ]] || continue
        cp "$tpl" "$dest/"
        echo "[+] Initialized: $dest/$(basename "$tpl")"
    done
}

# 3. Run N: Deep merge new upstream keys without clobbering site customizations.
#    Mirrors lib/python/dev_bootstrap/site_profile.py: comment/whitespace-preserving
#    line merge (site values always win), timestamped backup, atomic temp+rename.
merge_profile() {
    local site="$1"
    local tpl="$TEMPLATE_DIR/$PROFILE_CONF"
    local site_conf="$SITE_CONF_DIR/$site/$PROFILE_CONF"

    python3 - "$tpl" "$site_conf" <<'PYEOF'
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

tpl_path, site_path = Path(sys.argv[1]), Path(sys.argv[2])
tpl_lines = tpl_path.read_text(encoding="utf-8").splitlines()
site_text = site_path.read_text(encoding="utf-8")
site_lines = site_text.splitlines()


def sec_of(line):
    s = line.strip()
    return s[1:-1].strip() if s.startswith("[") and s.endswith("]") else None


def key_of(line):
    s = line.strip()
    if not s or s.startswith(("#", ";")) or sec_of(line) is not None or "=" not in s:
        return None
    return s.split("=", 1)[0].strip()


def index(lines):
    """Return (keys, blocks): keys maps section-or-None to its key set,
    blocks maps section-or-None to the raw template lines for it."""
    keys, blocks, cur = {}, {}, None
    for line in lines:
        sec = sec_of(line)
        if sec is not None:
            cur = sec
            keys.setdefault(cur, set())
            blocks.setdefault(cur, []).append(line)
            continue
        k = key_of(line)
        keys.setdefault(cur, set())
        if k is not None:
            keys[cur].add(k)
            blocks.setdefault(cur, []).append(line)
    return keys, blocks


t_keys, t_blocks = index(tpl_lines)
s_keys, _ = index(site_lines)

result = list(site_lines)
added = []

# 1. Whole missing sections are appended verbatim from the template
for sec, block in t_blocks.items():
    if sec is None or sec in s_keys:
        continue
    if result and result[-1].strip():
        result.append("")
    result.extend(block)
    added.append(f"[{sec}] (section)")

# 2. Missing keys are inserted right after their section header (root keys go
#    before the first section). Existing site values are never overwritten.
for sec, keys in t_keys.items():
    if sec is not None and sec not in s_keys:
        continue
    for line in t_blocks.get(sec, []):
        k = key_of(line)
        if k is None or k in s_keys.get(sec, set()):
            continue
        if sec is None:
            idx = next((i for i, l in enumerate(result) if sec_of(l) is not None), len(result))
        else:
            idx = next(i for i, l in enumerate(result) if sec_of(l) == sec) + 1
        result.insert(idx, line)
        s_keys.setdefault(sec, set()).add(k)
        added.append(f"{sec or '(root)'}:{k}")

if not added:
    print(f"[i] {site_path} is already up to date with conf/ templates.")
    sys.exit(0)

merged = "\n".join(result) + "\n"

# Timestamped backup, then atomic write via temp file + os.replace (mode preserved)
ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
backup = site_path.with_name(f"{site_path.name}.bak.{ts}")
backup.write_text(site_text, encoding="utf-8")
fd, tmp = tempfile.mkstemp(dir=site_path.parent, prefix=f".{site_path.name}.", suffix=".tmp")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(merged)
    os.chmod(tmp, os.stat(site_path).st_mode & 0o777)
    os.replace(tmp, site_path)
except BaseException:
    os.unlink(tmp)
    raise
print(f"[+] Merged {len(added)} new upstream keys into {site_path} (backup: {backup.name}).")
PYEOF
}

site="$(resolve_site "${1:-}")"
if [[ -d "$SITE_CONF_DIR/$site" && -f "$SITE_CONF_DIR/$site/$PROFILE_CONF" ]]; then
    merge_profile "$site"
else
    create_profile "$site"
fi
```
