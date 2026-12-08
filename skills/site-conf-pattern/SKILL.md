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

---

## 4. Packaging & Building Bundle: `admin/site-profile.sh`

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

# 3. Run N: Deep merge new upstream keys without clobbering site customizations
merge_profile() {
    local site="$1"
    local tpl="$TEMPLATE_DIR/$PROFILE_CONF"
    local site_conf="$SITE_CONF_DIR/$site/$PROFILE_CONF"

    python3 - "$tpl" "$site_conf" <<'PYEOF'
import sys, tomllib
from pathlib import Path

template_path, site_path = Path(sys.argv[1]), Path(sys.argv[2])
with open(template_path, "rb") as f:
    template = tomllib.load(f)
with open(site_path, "rb") as f:
    site = tomllib.load(f)

added = []
def merge(t, s, p=""):
    for k, v in t.items():
        if k not in s:
            s[k] = v
            added.append(f"{p}{k}")
        elif isinstance(v, dict) and isinstance(s[k], dict):
            merge(v, s[k], f"{p}{k}.")

merge(template, site)
if added:
    print(f"[+] Merged {len(added)} new upstream keys into {site_path}.")
else:
    print(f"[i] {site_path} is already up to date with conf/ templates.")
PYEOF
}

site="$(resolve_site "${1:-}")"
if [[ -d "$SITE_CONF_DIR/$site" && -f "$SITE_CONF_DIR/$site/$PROFILE_CONF" ]]; then
    merge_profile "$site"
else
    create_profile "$site"
fi
```
