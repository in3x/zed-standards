#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BIN_DIR="${HOME}/.local/bin"

show_help() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS] [JJ_OPTIONS]

Bootstraps a Linux host locally with development tools and libraries.

Bootstrap Modes:
      --all             [Audience A] Full interactive setup: installs jj, ~/.bashrc.d,
                        and the shared platform library (default).
  -l, --lib-only, --headless
                        [Audience B] Headless / Production mode: installs jj and the
                        shared platform library (~/.local/lib/dev-bootstrap).

Options forwarded to jj-install.py:
  -v, --version <TAG>   Install a specific Jujutsu version (e.g., v0.47.1).
  -f, --force           Force reinstall even if current version is up to date.
      --user            Install to ~/.local/bin (default).
      --system          Install to /usr/local/bin.
  -d, --dir <PATH>      Target directory for the jj executable.
  -h, --help            Show this help message.
EOF
}

LIB_ONLY=false
FORWARDED_ARGS=()

for arg in "$@"; do
    case "$arg" in
        -h|--help)
            show_help
            exit 0
            ;;
        -l|--lib-only|--headless)
            LIB_ONLY=true
            ;;
        --all)
            LIB_ONLY=false
            ;;
        *)
            FORWARDED_ARGS+=("$arg")
            ;;
    esac
done

echo "===================================================================="
if [[ "$LIB_ONLY" == true ]]; then
    echo " Bootstrapping Local Host for Headless Platform Library (Audience B)"
else
    echo " Bootstrapping Local Host for Development (Audience A)"
fi
echo "===================================================================="

mkdir -p "$BIN_DIR"

# 1. Install or upgrade Jujutsu (jj) to the latest release
echo "[+] Ensuring Jujutsu (jj) is installed and up to date..."
if [[ ! -x "$SCRIPT_DIR/jj-install.py" ]]; then
    echo "[-] Error: $SCRIPT_DIR/jj-install.py not found or not executable." >&2
    exit 1
fi

# Forward arguments to jj-install.py, defaulting to --user if no target mode is specified
JJ_ARGS=()
has_target=false
for arg in "${FORWARDED_ARGS[@]}"; do
    if [[ "$arg" == "--user" || "$arg" == "--system" || "$arg" == "-d" || "$arg" == "--dir" ]]; then
        has_target=true
        break
    fi
done

if [[ "$has_target" == false ]]; then
    JJ_ARGS+=("--user")
fi
JJ_ARGS+=("${FORWARDED_ARGS[@]}")

"$SCRIPT_DIR/jj-install.py" "${JJ_ARGS[@]}"

# 2. Transparent ~/.bashrc.d Setup
ensure_bashrc_d_loader() {
    local bashrc_d="${HOME}/.bashrc.d"
    mkdir -p "$bashrc_d"

    # Headless / lib-only mode: never prompt interactively.
    if [[ "${LIB_ONLY:-false}" == true ]]; then
        return 0
    fi

    # Non-interactive stdin (CI, cron, piped input): do not block or abort
    # under `set -e`; leave ~/.bashrc untouched and say so.
    if [[ ! -t 0 ]]; then
        echo "[!] Non-interactive shell detected; skipping ~/.bashrc prompt."
        echo "    To enable ~/.bashrc.d drop-ins later, add the loader block to ~/.bashrc manually."
        return 0
    fi

    if [[ -f "${HOME}/.bashrc" ]] && ! grep -q '\.bashrc\.d' "${HOME}/.bashrc"; then
        echo ""
        echo "===================================================================="
        echo " [NOTICE] Enable modular ~/.bashrc.d configuration directory?"
        echo "===================================================================="
        echo " Why:     Enables modular PATH and tool configurations without"
        echo "          polluting or manually editing your ~/.bashrc."
        echo " Benefit: ~/.bashrc.d allows tools to add PATH & environment settings"
        echo "          in separate, clean drop-in files without ever modifying"
        echo "          your main ~/.bashrc again."
        echo " Proposed addition to ~/.bashrc:"
        echo ""
        echo "   # Source ~/.bashrc.d drop-ins"
        echo "   if [ -d ~/.bashrc.d ]; then"
        echo "       for rc in ~/.bashrc.d/*; do"
        echo "           [ -f \"\$rc\" ] && . \"\$rc\""
        echo "       done"
        echo "       unset rc"
        echo "   fi"
        echo "===================================================================="
        read -rp "Append this loader block to ~/.bashrc now? [y/N]: " confirm_bashrc || confirm_bashrc=""
        if [[ "$confirm_bashrc" =~ ^[Yy]$ ]]; then
            local ts bak
            ts="$(date -u +%Y%m%dT%H%M%SZ)"
            bak="${HOME}/.bashrc.bak.${ts}"
            cp -p "${HOME}/.bashrc" "$bak"
            echo "[+] Backed up ~/.bashrc to $bak"
            cat <<'EOF' >> "${HOME}/.bashrc"

# Source ~/.bashrc.d drop-ins
if [ -d ~/.bashrc.d ]; then
    for rc in ~/.bashrc.d/*; do
        [ -f "$rc" ] && . "$rc"
    done
    unset rc
fi
EOF
            echo "[+] Updated ~/.bashrc successfully."
        else
            echo "[-] Skipped updating ~/.bashrc. Left dotfiles unchanged."
            echo "    To manually enable drop-ins, add ~/.bashrc.d loader to ~/.bashrc."
        fi
    fi
}

ensure_bashrc_d_dropins() {
    local bashrc_d="${HOME}/.bashrc.d"
    mkdir -p "$bashrc_d"

    # local-bin.bash: clean PATH addition for ~/.local/bin
    local bin_dropin="${bashrc_d}/local-bin.bash"
    cat <<'EOF' > "$bin_dropin"
# Add ~/.local/bin to PATH for user-installed binaries
if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    export PATH="$HOME/.local/bin:$PATH"
fi
EOF
    echo "[+] Created PATH drop-in: $bin_dropin"

    # Clean up any legacy zed-standards.bash / bag-of-parts.bash drop-ins
    rm -f "${bashrc_d}/zed-standards.bash" "${bashrc_d}/bag-of-parts.bash"
}

ensure_bashrc_d_loader
ensure_bashrc_d_dropins

# Ensure standard XDG configuration base directory exists
ensure_xdg_config_base() {
    local config_base="${XDG_CONFIG_HOME:-${HOME}/.config}"
    if [[ ! -d "$config_base" ]]; then
        mkdir -p "$config_base"
        chmod 700 "$config_base"
        echo "[+] Provisioned XDG configuration base: $config_base (0700)"
    fi
}

ensure_xdg_config_base

# 3. Link dev-bootstrap shared library into ~/.local/lib/dev-bootstrap
link_dev_bootstrap_lib() {
    local lib_dir="${HOME}/.local/lib"
    local target_symlink="${lib_dir}/dev-bootstrap"

    mkdir -p "$lib_dir"
    if [[ -d "$target_symlink" && ! -L "$target_symlink" ]]; then
        echo "[-] Error: $target_symlink is a real directory; refusing to nest a symlink inside it." >&2
        return 1
    fi
    ln -sfn "$REPO_ROOT/lib/sh" "$target_symlink"
    echo "[+] Linked shared Bash library: $target_symlink -> $REPO_ROOT/lib/sh"

    # Register Python package path (.pth)
    if command -v python3 &>/dev/null; then
        local user_site
        user_site="$(python3 -m site --user-site 2>/dev/null || true)"
        if [[ -n "$user_site" ]]; then
            mkdir -p "$user_site"
            local pth_tmp="${user_site}/.dev_bootstrap.pth.$$"
            echo "$REPO_ROOT/lib/python" > "$pth_tmp"
            mv -f "$pth_tmp" "${user_site}/dev_bootstrap.pth"
            echo "[+] Registered Python package path (.pth): ${user_site}/dev_bootstrap.pth"
        fi
    fi
}

link_dev_bootstrap_lib

# 4. Link target-switch CLI utility into ~/.local/bin
link_target_switch_cli() {
    local target_switch_src="$SCRIPT_DIR/target-switch.sh"
    if [[ -f "$target_switch_src" ]]; then
        mkdir -p "$BIN_DIR"
        ln -sfn "$target_switch_src" "$BIN_DIR/target-switch"
        echo "[+] Linked CLI utility: $BIN_DIR/target-switch -> $target_switch_src"
    fi
}

link_target_switch_cli

# 5. Link diceware CLI utility into ~/.local/bin
link_diceware_cli() {
    local diceware_src="$REPO_ROOT/lib/python/dev_bootstrap/secret.py"
    if [[ -f "$diceware_src" ]]; then
        mkdir -p "$BIN_DIR"
        ln -sfn "$diceware_src" "$BIN_DIR/diceware"
        echo "[+] Linked CLI utility: $BIN_DIR/diceware -> $diceware_src"
    fi
}

link_diceware_cli

# 6. Link site-profile CLI utility into ~/.local/bin
link_site_profile_cli() {
    local site_profile_src="$REPO_ROOT/lib/python/dev_bootstrap/site_profile.py"
    if [[ -f "$site_profile_src" ]]; then
        mkdir -p "$BIN_DIR"
        ln -sfn "$site_profile_src" "$BIN_DIR/site-profile"
        echo "[+] Linked CLI utility: $BIN_DIR/site-profile -> $site_profile_src"
    fi
}

link_site_profile_cli

echo ""
echo "===================================================================="
if [[ "$LIB_ONLY" == true ]]; then
    echo "[+] Headless platform library host bootstrap complete!"
    echo "    Shared library available at: ~/.local/lib/dev-bootstrap/"
    echo "    Reload shell with: source ~/.bashrc"
else
    echo "[+] Development host bootstrap complete!"
    echo "    Next steps:"
    echo "    1. Run: source ~/.bashrc (or reopen terminal)"
    echo "    2. Clone your development repositories into ~/Projects/<app>"
    echo "    3. Link skills and parts into any workspace (each installs its own files):"
    echo "       cd ~/Projects/<app>"
    echo "       ~/Projects/bag-of-skills/install.py --project ."
    echo "       ~/Projects/bag-of-parts/install.py --project ."
fi
echo "===================================================================="
