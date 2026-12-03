#!/usr/bin/env bash
# ==============================================================================
# Target Host Switcher & Repository Synchronizer
# Manages the floating 'target' remote for Jujutsu (jj) across test environments
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

show_help() {
    cat <<EOF
Usage: $(basename "$0") [OPTIONS] [TARGET_HOST]

Switches the active test target host, configures the 'target' remote in Jujutsu,
synchronizes the workspace, and cryptographically verifies the remote commit tree.

Arguments:
  TARGET_HOST           SSH hostname or alias (e.g., lake, monk8, pond).
                        If omitted, presents an interactive menu from ~/.ssh/config.

Options:
  -c, --current, --show Display the currently active target host and exit.
  -p, --project <PATH>  Path to the local project repository (default: current directory).
  -b, --bookmark <NAME> Tracking bookmark to push/sync (default: main).
  -r, --remote-dir <DIR> Custom remote base directory (default: ~/Projects/<pkg>).
  --no-nag              Skip checking for Jujutsu updates on WSL.
  -h, --help            Show this help message.

Examples:
  $(basename "$0") --current               # Show currently active target host
  $(basename "$0") monk8                   # Switch active target to monk8
  $(basename "$0") lake -b feature-auth   # Switch to lake and sync feature-auth bookmark
  $(basename "$0")                        # Interactive host menu
EOF
}

TARGET_HOST=""
PROJECT_PATH="."
BOOKMARK="main"
CUSTOM_REMOTE_DIR=""
CHECK_WSL_JJ=true
SHOW_CURRENT=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        -h|--help)
            show_help
            exit 0
            ;;
        -c|--current|--show)
            SHOW_CURRENT=true
            shift
            ;;
        -p|--project)
            PROJECT_PATH="$2"
            shift 2
            ;;
        -b|--bookmark)
            BOOKMARK="$2"
            shift 2
            ;;
        -r|--remote-dir)
            CUSTOM_REMOTE_DIR="$2"
            shift 2
            ;;
        --no-nag)
            CHECK_WSL_JJ=false
            shift
            ;;
        -*)
            echo "[-] Error: Unknown option: $1" >&2
            show_help
            exit 1
            ;;
        *)
            if [[ -z "$TARGET_HOST" ]]; then
                TARGET_HOST="$1"
            else
                echo "[-] Error: Unexpected argument: $1" >&2
                exit 1
            fi
            shift
            ;;
    esac
done

# ------------------------------------------------------------------------------
# 1. Resolve Local Project Root
# ------------------------------------------------------------------------------
if [[ ! -d "$PROJECT_PATH" ]]; then
    echo "[-] Error: Project path '$PROJECT_PATH' does not exist." >&2
    exit 1
fi

PROJECT_ROOT="$(cd "$PROJECT_PATH" && pwd)"
cd "$PROJECT_ROOT"

if ! command -v jj >/dev/null 2>&1; then
    echo "[-] Error: Jujutsu (jj) is not installed on this system." >&2
    exit 1
fi

if ! jj root >/dev/null 2>&1; then
    echo "[-] Error: '$PROJECT_ROOT' is not a Jujutsu repository." >&2
    exit 1
fi

PROJECT_NAME="$(basename "$PROJECT_ROOT")"

# ------------------------------------------------------------------------------
# 2. Early Exit: Query Active Target Host (--current / --show)
# ------------------------------------------------------------------------------
if [[ "$SHOW_CURRENT" == true ]]; then
    target_line=$(jj git remote list 2>/dev/null | grep "^target " || true)
    if [[ -z "$target_line" ]]; then
        echo "[-] Error: No 'target' remote configured in '$PROJECT_NAME'." >&2
        echo "    Run: $(basename "$0") <host> to configure an active target." >&2
        exit 1
    fi
    raw_url=$(echo "$target_line" | awk '{print $2}')
    current_host=$(echo "$raw_url" | sed -E 's|^ssh://([^/@]+@)?([^/:]+).*|\2|; s|^([^/@]+@)?([^/:]+):.*|\2|')
    echo "$current_host"
    exit 0
fi

# ------------------------------------------------------------------------------
# 3. Gentle, Non-Blocking WSL JJ Version Check
# ------------------------------------------------------------------------------
check_wsl_jj_version() {
    local cache_file="/tmp/jj-latest-tag.cache"
    local latest_tag=""
    local current_ver=""

    current_ver=$(jj --version 2>/dev/null | awk '{print $2}' | cut -d'-' -f1 || true)
    [[ -z "$current_ver" ]] && return 0

    # Read from cache if under 24 hours old
    if [[ -f "$cache_file" ]] && [[ $(find "$cache_file" -mtime -1 2>/dev/null) ]]; then
        latest_tag=$(cat "$cache_file" 2>/dev/null || true)
    else
        latest_tag=$(curl -sS --max-time 1 "https://api.github.com/repos/jj-vcs/jj/releases/latest" 2>/dev/null \
            | sed -nE 's/.*"tag_name": *"([^"]+)".*/\1/p' | head -n1 || true)
        if [[ -n "$latest_tag" ]]; then
            echo "$latest_tag" > "$cache_file" 2>/dev/null || true
        fi
    fi

    if [[ -n "$latest_tag" ]]; then
        local latest_clean="${latest_tag#v}"
        if [[ "$current_ver" != "$latest_clean" ]]; then
            echo "[i] Note: Jujutsu update available on WSL (installed: v$current_ver, latest: $latest_tag)."
            echo "    To upgrade: bash $REPO_ROOT/admin/jj-install.sh"
            echo ""
        fi
    fi
}

if [[ "$CHECK_WSL_JJ" == true ]]; then
    check_wsl_jj_version
fi

# ------------------------------------------------------------------------------
# 3. Interactive Target Host Selection (Fallback)
# ------------------------------------------------------------------------------
if [[ -z "$TARGET_HOST" ]]; then
    available_hosts=()
    if [[ -f "${HOME}/.ssh/config" ]]; then
        while read -r line; do
            if [[ "$line" =~ ^[[:space:]]*Host[[:space:]]+([^#*?]+)$ ]]; then
                for h in ${BASH_REMATCH[1]}; do
                    if [[ "$h" != "*" && "$h" != "*.*" ]]; then
                        available_hosts+=("$h")
                    fi
                done
            fi
        done < "${HOME}/.ssh/config"
    fi

    if (( ${#available_hosts[@]} == 0 )); then
        read -r -p "Enter target hostname or SSH alias: " TARGET_HOST
        if [[ -z "$TARGET_HOST" ]]; then
            echo "[-] Error: No target host specified." >&2
            exit 1
        fi
    else
        echo "Select test target host:"
        for i in "${!available_hosts[@]}"; do
            echo "  $(( i + 1 ))) ${available_hosts[i]}"
        done
        echo ""
        while true; do
            read -r -p "Enter selection [1-${#available_hosts[@]}]: " selection
            if [[ "$selection" =~ ^[0-9]+$ ]] && (( selection >= 1 && selection <= ${#available_hosts[@]} )); then
                TARGET_HOST="${available_hosts[$(( selection - 1 ))]}"
                break
            else
                echo "Invalid selection. Please enter a number between 1 and ${#available_hosts[@]}."
            fi
        done
    fi
fi

echo "===================================================================="
echo " Target Host Switcher"
echo "===================================================================="
echo " Project:     $PROJECT_NAME ($PROJECT_ROOT)"
echo " Target Host: $TARGET_HOST"
echo " Bookmark:    $BOOKMARK"
echo "===================================================================="

# ------------------------------------------------------------------------------
# 4. Resolve Remote User, Directory, & Verify SSH
# ------------------------------------------------------------------------------
echo "[*] Checking SSH connectivity to $TARGET_HOST..."
if ! ssh -o BatchMode=yes -o ConnectTimeout=5 "$TARGET_HOST" "true" 2>/dev/null; then
    echo "[-] Error: Cannot connect to $TARGET_HOST via SSH." >&2
    echo "    Verify host is reachable and your SSH key is authorized." >&2
    exit 1
fi

REMOTE_USER=$(ssh -G "$TARGET_HOST" 2>/dev/null | awk '/^user / {print $2}' || true)
REMOTE_USER="${REMOTE_USER:-$USER}"

if [[ -n "$CUSTOM_REMOTE_DIR" ]]; then
    REMOTE_PATH="$CUSTOM_REMOTE_DIR"
else
    REMOTE_PATH="/home/${REMOTE_USER}/Projects/${PROJECT_NAME}"
fi

# ------------------------------------------------------------------------------
# 5. Verify & Bootstrap Jujutsu on Remote Target
# ------------------------------------------------------------------------------
echo "[*] Verifying Jujutsu (jj) installation on $TARGET_HOST..."
if ! ssh "$TARGET_HOST" "command -v jj >/dev/null 2>&1"; then
    echo "[!] Jujutsu is missing on $TARGET_HOST."
    echo "    Streaming $REPO_ROOT/admin/jj-install.sh to $TARGET_HOST..."
    cat "$REPO_ROOT/admin/jj-install.sh" | ssh "$TARGET_HOST" "bash -s -- --user"
else
    REMOTE_JJ_VER=$(ssh "$TARGET_HOST" "jj --version 2>/dev/null" || true)
    echo "    [+] Detected on target: $REMOTE_JJ_VER"
fi

# ------------------------------------------------------------------------------
# 6. Branch: Cold Path (First Time) vs. Warm Path (Normal Switch)
# ------------------------------------------------------------------------------
REMOTE_EXISTS=$(ssh "$TARGET_HOST" "[ -d '$REMOTE_PATH' ] && echo 'yes' || echo 'no'")

if [[ "$REMOTE_EXISTS" == "no" ]]; then
    echo "--------------------------------------------------------------------"
    echo "[*] Cold Setup: Initializing project on $TARGET_HOST..."
    echo "    Target directory: $REMOTE_PATH"
    ssh "$TARGET_HOST" "mkdir -p '$REMOTE_PATH'"

    echo "    Seeding workspace files via rsync..."
    rsync -avz --exclude='.git' --exclude='.jj' "$PROJECT_ROOT/" "${TARGET_HOST}:${REMOTE_PATH}/"

    echo "    Initializing Jujutsu repository on target..."
    ssh "$TARGET_HOST" "cd '$REMOTE_PATH' && jj git init"

    # Determine remote git store
    REMOTE_GIT_PATH="${REMOTE_PATH}/.jj/repo/store/git"
    if ssh "$TARGET_HOST" "[ -d '${REMOTE_PATH}/.git' ]"; then
        REMOTE_GIT_PATH="${REMOTE_PATH}/.git"
    fi
    REMOTE_GIT_URL="ssh://${TARGET_HOST}${REMOTE_GIT_PATH}"

    echo "[*] Registering 'target' remote in WSL..."
    if jj git remote list 2>/dev/null | grep -q "^target "; then
        jj git remote remove target >/dev/null 2>&1 || true
    fi
    jj git remote add target "$REMOTE_GIT_URL"

else
    echo "--------------------------------------------------------------------"
    echo "[*] Warm Switch: Updating 'target' remote pointer in WSL..."
    REMOTE_GIT_PATH="${REMOTE_PATH}/.jj/repo/store/git"
    if ssh "$TARGET_HOST" "[ -d '${REMOTE_PATH}/.git' ]"; then
        REMOTE_GIT_PATH="${REMOTE_PATH}/.git"
    fi
    REMOTE_GIT_URL="ssh://${TARGET_HOST}${REMOTE_GIT_PATH}"

    if jj git remote list 2>/dev/null | grep -q "^target "; then
        jj git remote remove target >/dev/null 2>&1 || true
    fi
    jj git remote add target "$REMOTE_GIT_URL"

    echo "[*] Pushing bookmark '$BOOKMARK' to $TARGET_HOST..."
    jj git push --remote target --bookmark "$BOOKMARK"

    echo "[*] Advancing remote working copy revision on target..."
    ssh "$TARGET_HOST" "cd '$REMOTE_PATH' && jj --no-pager new '$BOOKMARK' >/dev/null 2>&1"
fi

# ------------------------------------------------------------------------------
# 7. Post-Push Sanity & Cryptographic Drift Verification
# ------------------------------------------------------------------------------
echo "--------------------------------------------------------------------"
echo "[*] Verifying repository sanity and tree alignment..."

LOCAL_COMMIT=$(jj --no-pager log -r "$BOOKMARK" -T commit_id 2>/dev/null || true)
REMOTE_COMMIT=$(ssh "$TARGET_HOST" "cd '$REMOTE_PATH' && jj --no-pager log -r '$BOOKMARK' -T commit_id 2>/dev/null" || true)

if [[ -n "$LOCAL_COMMIT" && -n "$REMOTE_COMMIT" && "$LOCAL_COMMIT" == "$REMOTE_COMMIT" ]]; then
    echo "[✓] Sanity check PASSED."
    echo "    Commit ID:     ${LOCAL_COMMIT:0:12}"
    echo "    Bookmark:      $BOOKMARK"
    echo "    Target State:  Synchronized bit-for-bit with WSL"
else
    echo "[!] WARNING: Commit mismatch detected between WSL and $TARGET_HOST!"
    echo "    WSL Commit:    ${LOCAL_COMMIT:0:12:-none}"
    echo "    Target Commit: ${REMOTE_COMMIT:0:12:-none}"
    echo "    Check remote status: ssh $TARGET_HOST \"cd '$REMOTE_PATH' && jj status\""
    exit 1
fi

echo "===================================================================="
echo "[+] Active target switched to: $TARGET_HOST"
echo "    Push updates anytime via:  jj git push --remote target --bookmark $BOOKMARK"
echo "    Advance remote copy via:   ssh $TARGET_HOST \"cd '$REMOTE_PATH' && jj new $BOOKMARK\""
echo "===================================================================="
