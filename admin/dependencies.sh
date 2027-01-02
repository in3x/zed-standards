#!/usr/bin/env bash
# ==============================================================================
# Workstation & Platform Dependency Checker & Installer
# Audits and manages developer workstation dependencies (WSL / Linux):
# - Core system binaries (git, jj, python3, ssh, xorriso)
# - Workstation Python libraries (tomlkit for round-trip TOML merging)
# - Developer linting/formatting tools (ruff)
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Ensure user-local bin directory is in PATH for tool discovery
USER_BIN="${HOME}/.local/bin"
if [[ -d "$USER_BIN" ]]; then
    export PATH="$USER_BIN:$PATH"
fi

PY_USER_SITE="$(python3 -m site --user-site 2>/dev/null || echo "${HOME}/.local/lib/python3/site-packages")"

show_help() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Audits and manages workstation dependencies for development and administration.

Options:
  -c, --check           [Default] Audit dependencies and report versions without making changes.
                        Exits 0 if all satisfied, 1 if any missing.
  -i, --install         Automatically install or update user-mode dependencies (pipx, jj, tomlkit, ruff).
  -u, --update          Alias for --install (ensures latest versions of user-mode packages).
  -q, --quiet           Quiet mode: only output errors or missing requirements.
  -h, --help            Show this help message.

Examples:
  $(basename "$0")              # Audit dependencies
  $(basename "$0") --install    # Install/update missing user-space tools
  $(basename "$0") -q           # Fast pre-flight check in automation/scripts
EOF
}

MODE="check"
QUIET=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        -h|--help)
            show_help
            exit 0
            ;;
        -c|--check)
            MODE="check"
            shift
            ;;
        -i|--install|-u|--update)
            MODE="install"
            shift
            ;;
        -q|--quiet)
            QUIET=true
            shift
            ;;
        *)
            echo "[-] Error: Unknown argument '$1'" >&2
            show_help
            exit 1
            ;;
    esac
done

# Track missing items
MISSING_SYSTEM=()
MISSING_USER=()
ALL_SATISFIED=true

log_info() {
    if [[ "$QUIET" == false ]]; then
        printf "%s\n" "$*"
    fi
}

log_item() {
    local category="$1"
    local name="$2"
    local status="$3"
    local detail="$4"
    if [[ "$QUIET" == false ]]; then
        printf "  %-8s %-16s %-8s %s\n" "[$category]" "$name" "$status" "$detail"
    fi
}

log_info "===================================================================="
log_info " Workstation & Platform Dependency Audit ($MODE mode)"
log_info "===================================================================="

# ------------------------------------------------------------------------------
# 1. System Binaries
# ------------------------------------------------------------------------------

# python3
if command -v python3 >/dev/null 2>&1; then
    py_ver=$(python3 --version 2>&1 | awk '{print $2}')
    log_item "System" "python3" "OK" "v$py_ver"
else
    log_item "System" "python3" "MISSING" "Python 3.10+ required"
    MISSING_SYSTEM+=("python3")
    ALL_SATISFIED=false
fi

# git
if command -v git >/dev/null 2>&1; then
    git_ver=$(git --version | awk '{print $3}')
    log_item "System" "git" "OK" "v$git_ver"
else
    log_item "System" "git" "MISSING" "git required for VCS"
    MISSING_SYSTEM+=("git")
    ALL_SATISFIED=false
fi

# ssh
if command -v ssh >/dev/null 2>&1; then
    ssh_ver=$(ssh -V 2>&1 | awk '{print $1}')
    log_item "System" "ssh" "OK" "$ssh_ver"
else
    log_item "System" "ssh" "MISSING" "openssh-client required"
    MISSING_SYSTEM+=("openssh-client")
    ALL_SATISFIED=false
fi

# xorriso / genisoimage (for NoCloud cidata.iso)
if command -v xorriso >/dev/null 2>&1; then
    xor_ver=$(xorriso -version 2>&1 | awk '/xorriso/ {print $2; exit}')
    log_item "System" "xorriso" "OK" "v$xor_ver"
elif command -v genisoimage >/dev/null 2>&1; then
    log_item "System" "genisoimage" "OK" "(fallback for xorriso)"
else
    log_item "System" "xorriso" "MISSING" "xorriso required for cidata.iso building"
    MISSING_SYSTEM+=("xorriso")
    ALL_SATISFIED=false
fi

# pipx (Python application isolation tool)
if command -v pipx >/dev/null 2>&1; then
    pipx_ver=$(pipx --version | awk '{print $2}')
    log_item "Tool" "pipx" "OK" "v$pipx_ver"
elif command -v pipx ensurepath >/dev/null 2>&1; then
    pipx_ver=$(pipx --version 2>/dev/null | awk '{print $2}' || echo "installed")
    log_item "Tool" "pipx" "OK" "v$pipx_ver"
else
    log_item "Tool" "pipx" "MISSING" "Recommended for isolated Python app installation"
    MISSING_USER+=("pipx")
    ALL_SATISFIED=false
fi

# ------------------------------------------------------------------------------
# 2. User Development Tools (~/.local/bin)
# ------------------------------------------------------------------------------

# Jujutsu (jj)
if command -v jj >/dev/null 2>&1; then
    jj_ver=$(jj --version | awk '{print $2}')
    log_item "Tool" "jj (Jujutsu)" "OK" "v$jj_ver"
else
    log_item "Tool" "jj (Jujutsu)" "MISSING" "VCS required per bag-of-parts standards"
    MISSING_USER+=("jj")
    ALL_SATISFIED=false
fi

# Ruff linter/formatter
RUFF_BIN="${USER_BIN}/ruff"
if [[ -x "$RUFF_BIN" ]]; then
    ruff_ver=$("$RUFF_BIN" --version | awk '{print $2}')
    log_item "Tool" "ruff" "OK" "v$ruff_ver"
elif command -v ruff >/dev/null 2>&1; then
    ruff_ver=$(ruff --version | awk '{print $2}')
    log_item "Tool" "ruff" "OK" "v$ruff_ver (system)"
else
    log_item "Tool" "ruff" "MISSING" "Linter/formatter required"
    MISSING_USER+=("ruff")
    ALL_SATISFIED=false
fi

# ------------------------------------------------------------------------------
# 3. Workstation Python Libraries
# ------------------------------------------------------------------------------

# tomlkit (round-trip comment-preserving TOML merging)
if python3 -c "import tomlkit" >/dev/null 2>&1; then
    tk_ver=$(python3 -c "import tomlkit; print(tomlkit.__version__)")
    log_item "Python" "tomlkit" "OK" "v$tk_ver"
else
    log_item "Python" "tomlkit" "MISSING" "Required for comment-preserving profile merges"
    MISSING_USER+=("tomlkit")
    ALL_SATISFIED=false
fi

log_info "--------------------------------------------------------------------"

# ------------------------------------------------------------------------------
# 4. Remediation / Installation Mode
# ------------------------------------------------------------------------------
if [[ "$ALL_SATISFIED" == true && "$MODE" == "check" ]]; then
    log_info "[✓] All workstation dependencies are satisfied."
    exit 0
fi

if [[ "$MODE" == "install" ]]; then
    # Install or update user-mode components
    log_info "[+] Installing / updating user-mode components..."
    mkdir -p "$USER_BIN" "$PY_USER_SITE"

    # Install system dependencies (xorriso, etc.)
    if [[ " ${MISSING_SYSTEM[*]} " =~ " xorriso " ]] || [[ "$MODE" == "install" ]]; then
        if ! command -v xorriso >/dev/null 2>&1; then
            log_info "[+] Installing xorriso via apt (required for cidata.iso building)..."
            if command -v apt >/dev/null 2>&1; then
                sudo apt update >/dev/null 2>&1 || echo "[!] Warning: 'sudo apt update' failed; package lists may be stale." >&2
                if sudo apt install -y xorriso >/dev/null 2>&1; then
                    log_info "[+] xorriso successfully installed via apt."
                else
                    echo "[!] Failed to install xorriso via apt. Try: sudo apt install xorriso" >&2
                fi
            else
                log_info "[!] apt not available. Cannot install xorriso via package manager."
            fi
        else
            log_info "[=] xorriso already installed."
        fi
    fi

    # Install pipx (system package for isolated Python app installation)
    if [[ " ${MISSING_USER[*]} " =~ " pipx " ]] || [[ "$MODE" == "install" ]]; then
        if ! command -v pipx >/dev/null 2>&1; then
            log_info "[+] Installing pipx via apt (recommended for isolated Python app installation)..."
            if command -v apt >/dev/null 2>&1; then
                sudo apt update >/dev/null 2>&1 || echo "[!] Warning: 'sudo apt update' failed; package lists may be stale." >&2
                if sudo apt install -y pipx >/dev/null 2>&1; then
                    pipx ensurepath >/dev/null 2>&1 || true
                    log_info "[+] pipx successfully installed via apt."
                else
                    echo "[!] Failed to install pipx via apt. Try: sudo apt install pipx" >&2
                fi
            else
                log_info "[!] apt not available. Cannot install pipx via package manager."
            fi
        else
            log_info "[=] pipx already installed, ensuring PATH is set..."
            pipx ensurepath >/dev/null 2>&1 || true
        fi
    fi

    # Install jj via jj-install.py if available
    if [[ " ${MISSING_USER[*]} " =~ " jj " ]] || [[ "$MODE" == "install" ]]; then
        if [[ -x "$SCRIPT_DIR/jj-install.py" ]]; then
            log_info "[+] Running jj-install.py --user..."
            "$SCRIPT_DIR/jj-install.py" --user || true
        fi
    fi

    # Install tomlkit via isolated temporary bootstrap venv
    if [[ " ${MISSING_USER[*]} " =~ " tomlkit " ]] || [[ "$MODE" == "install" ]]; then
        log_info "[+] Installing tomlkit into $PY_USER_SITE..."
        TMP_VENV="$(mktemp -d "${TMPDIR:-/tmp}/vmp-pip-bootstrap.XXXXXX")"
        chmod 700 "$TMP_VENV"
        if python3 -m venv "$TMP_VENV" 2>/dev/null && [[ -x "$TMP_VENV/bin/pip" ]]; then
            if "$TMP_VENV/bin/pip" install --upgrade --target "$PY_USER_SITE" tomlkit >/dev/null 2>&1; then
                log_info "[+] tomlkit successfully installed to user site-packages."
            else
                echo "[!] Failed to install tomlkit via pip bootstrap venv." >&2
            fi
        else
            log_info "[!] Notice: python3-venv pip unavailable. Try: pipx install tomlkit or sudo apt install python3-tomlkit"
        fi
        rm -rf "$TMP_VENV"
    fi

    # Install ruff into ~/.local/bin if missing
    if [[ " ${MISSING_USER[*]} " =~ " ruff " ]]; then
        log_info "[+] Installing ruff into $USER_BIN..."
        TMP_VENV="$(mktemp -d "${TMPDIR:-/tmp}/vmp-pip-bootstrap.XXXXXX")"
        chmod 700 "$TMP_VENV"
        if python3 -m venv "$TMP_VENV" 2>/dev/null && [[ -x "$TMP_VENV/bin/pip" ]]; then
            if "$TMP_VENV/bin/pip" install --upgrade ruff >/dev/null 2>&1 && [[ -f "$TMP_VENV/bin/ruff" ]]; then
                cp "$TMP_VENV/bin/ruff" "$USER_BIN/ruff"
                chmod +x "$USER_BIN/ruff"
                log_info "[+] ruff successfully installed to $USER_BIN/ruff."
            else
                echo "[!] Failed to install ruff via pip bootstrap venv." >&2
            fi
        fi
        rm -rf "$TMP_VENV"
    fi

    # Re-run check after install
    exec "$0" --check
fi

# If in check mode and items are missing:
if [[ ${#MISSING_SYSTEM[@]} -gt 0 ]]; then
    echo "" >&2
    echo "[-] Missing system packages required for this environment:" >&2
    echo "    sudo apt update && sudo apt install -y ${MISSING_SYSTEM[*]}" >&2
fi

if [[ ${#MISSING_USER[@]} -gt 0 ]]; then
    echo "" >&2
    echo "[-] Missing user-mode tools. Run to install/update automatically:" >&2
    echo "    $0 --install" >&2
fi

exit 1
