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
Usage: $(basename "$0") [OPTIONS] [USER@][TARGET_HOST]

Switches the active test target host, configures the 'target' remote in Jujutsu,
synchronizes the workspace, and cryptographically verifies the remote commit tree.

Arguments:
  TARGET_HOST           SSH hostname, alias, or user@host (e.g., <user>@<host>, <host>).
                        If omitted, presents an interactive menu from ~/.ssh/config.

Options:
  -u, --user <USER>     Remote SSH username (optional; defaults to SSH config or active SSH user).
  -c, --current, --show Display the currently active target and exit.
  -p, --project <PATH>  Path to the local project repository (default: current directory).
  -b, --bookmark <NAME> Tracking bookmark to push/sync (default: main).
  -r, --remote-dir <DIR> Custom remote base directory (override automatic detection).
  --no-nag              Skip checking for Jujutsu updates on WSL.
  -h, --help            Show this help message.

Examples:
  $(basename "$0") --current                          # Show currently active target
  $(basename "$0") <target-host>                      # Switch active target to <target-host>
  $(basename "$0") <user>@<target-host>               # Switch to target explicitly as user
  $(basename "$0") -u <user> <target-host> -b test    # Switch with test bookmark
  $(basename "$0")                                    # Interactive host menu
EOF
}

TARGET_HOST=""
TARGET_USER="${TARGET_USER:-}"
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
        -u|--user)
            TARGET_USER="$2"
            shift 2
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

if ! jj --no-pager root >/dev/null 2>&1; then
    echo "[-] Error: '$PROJECT_ROOT' is not a Jujutsu repository." >&2
    exit 1
fi

PROJECT_NAME="$(basename "$PROJECT_ROOT")"

# ------------------------------------------------------------------------------
# 2. Early Exit: Query Active Target Host (--current / --show)
# ------------------------------------------------------------------------------
if [[ "$SHOW_CURRENT" == true ]]; then
    target_line=$(jj --no-pager git remote list 2>/dev/null | grep "^target " || true)
    if [[ -z "$target_line" ]]; then
        echo "[-] Error: No 'target' remote configured in '$PROJECT_NAME'." >&2
        echo "    Run: $(basename "$0") <host> to configure an active target." >&2
        exit 1
    fi
    raw_url=$(echo "$target_line" | awk '{print $2}')
    current_target=$(echo "$raw_url" | sed -E 's|^ssh://([^/:]+).*|\1|')
    echo "$current_target"
    exit 0
fi

# ------------------------------------------------------------------------------
# 3. Gentle, Non-Blocking WSL JJ Version Check
# ------------------------------------------------------------------------------
check_wsl_jj_version() {
    # Cache lives in the per-user XDG cache dir (never shared /tmp), is written
    # atomically (temp file + rename) with mode 0600.
    local cache_dir="${XDG_CACHE_HOME:-$HOME/.cache}/zed-standards"
    local cache_file="$cache_dir/jj-latest-tag.cache"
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
            mkdir -p "$cache_dir"
            local tmp_cache
            tmp_cache="$(mktemp "$cache_dir/.jj-latest-tag.XXXXXX")"
            printf '%s\n' "$latest_tag" > "$tmp_cache"
            chmod 600 "$tmp_cache"
            mv -f "$tmp_cache" "$cache_file"
        fi
    fi

    if [[ -n "$latest_tag" ]]; then
        local latest_clean="${latest_tag#v}"
        if [[ "$current_ver" != "$latest_clean" ]]; then
            echo "[i] Note: Jujutsu update available on WSL (installed: v$current_ver, latest: $latest_tag)."
            echo "    To upgrade: python3 $REPO_ROOT/admin/jj-install.py"
            echo ""
        fi
    fi
}

if [[ "$CHECK_WSL_JJ" == true ]]; then
    check_wsl_jj_version
    if [[ -x "$SCRIPT_DIR/dependencies.sh" ]]; then
        "$SCRIPT_DIR/dependencies.sh" --quiet || {
            echo "[!] Notice: Workstation dependencies need attention. Run: $SCRIPT_DIR/dependencies.sh --install" >&2
        }
    fi
fi

# ------------------------------------------------------------------------------
# 3. Interactive Target Host Selection (Fallback)
# ------------------------------------------------------------------------------
if [[ -z "$TARGET_HOST" ]]; then
    if ! [[ -t 0 ]]; then
        echo "[-] Error: no target host given and stdin is not a TTY; pass the host as an argument (see --help)." >&2
        exit 1
    fi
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
        read -r -p "Enter target hostname or SSH alias: " TARGET_HOST || {
            echo "[-] Error: EOF on stdin; no target host specified." >&2
            exit 1
        }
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
            read -r -p "Enter selection [1-${#available_hosts[@]}]: " selection || {
                echo "[-] Error: EOF on stdin; no target host selected." >&2
                exit 1
            }
            if [[ "$selection" =~ ^[0-9]+$ ]] && (( selection >= 1 && selection <= ${#available_hosts[@]} )); then
                TARGET_HOST="${available_hosts[$(( selection - 1 ))]}"
                break
            else
                echo "Invalid selection. Please enter a number between 1 and ${#available_hosts[@]}."
            fi
        done
    fi
fi

# Parse user@host if provided in TARGET_HOST
if [[ "$TARGET_HOST" =~ ^([^@]+)@(.+)$ ]]; then
    TARGET_USER="${BASH_REMATCH[1]}"
    TARGET_HOST="${BASH_REMATCH[2]}"
fi

# Set SSH target destination (user@host if user provided, else host)
if [[ -n "$TARGET_USER" ]]; then
    SSH_TARGET="${TARGET_USER}@${TARGET_HOST}"
else
    SSH_TARGET="${TARGET_HOST}"
fi

# All remote invocations go through this helper: bounded connect timeout and
# batch mode (the connectivity probe below already requires non-interactive auth).
ssh_target() {
    ssh -o BatchMode=yes -o ConnectTimeout=5 "$SSH_TARGET" "$@"
}

echo "===================================================================="
echo " Target Host Switcher"
echo "===================================================================="
echo " Project:     $PROJECT_NAME ($PROJECT_ROOT)"
echo " Target Host: $TARGET_HOST"
if [[ -n "$TARGET_USER" ]]; then
    echo " Remote User: $TARGET_USER"
fi
echo " Destination: $SSH_TARGET"
echo " Bookmark:    $BOOKMARK"
echo "===================================================================="

# ------------------------------------------------------------------------------
# 4. Resolve Remote User, Directory, & Verify SSH
# ------------------------------------------------------------------------------
echo "[*] Checking SSH connectivity to $SSH_TARGET..."
if ! ssh_target "true" 2>/dev/null; then
    echo "[-] Error: SSH connection to '$SSH_TARGET' failed." >&2
    echo "    Please resolve your SSH connectivity or authentication to '$SSH_TARGET' and try again." >&2
    exit 1
fi

if [[ -n "$CUSTOM_REMOTE_DIR" ]]; then
    REMOTE_PATH="$CUSTOM_REMOTE_DIR"
elif [[ "$PROJECT_ROOT" == "$HOME/Projects"/* ]]; then
    # Traditional Projects/<project-name> structure
    REMOTE_HOME=$(ssh_target 'echo "$HOME"' 2>/dev/null || true)
    REMOTE_HOME="${REMOTE_HOME:-~}"
    REMOTE_PATH="${REMOTE_HOME}/Projects/${PROJECT_NAME}"
elif [[ "$PROJECT_ROOT" == "$HOME/Clients"/* ]]; then
    # New Clients/<client-name>/<project-name> structure
    REMOTE_HOME=$(ssh_target 'echo "$HOME"' 2>/dev/null || true)
    REMOTE_HOME="${REMOTE_HOME:-~}"
    # Extract client-name/project-name from PROJECT_ROOT
    REL_PATH="${PROJECT_ROOT#$HOME/Clients/}"
    REMOTE_PATH="${REMOTE_HOME}/Clients/${REL_PATH}"
else
    echo "[-] Error: Current directory is not in ~/Projects/ or ~/Clients/ hierarchy." >&2
    echo "    Please specify the remote target path explicitly using the -r flag:" >&2
    echo "      $(basename "$0") -r ~/path/to/remote <target-host>" >&2
    exit 1
fi

# Shell-quote remote-side values once (printf %q) so paths/bookmarks containing
# quotes or spaces cannot break out of the remote command string.
REMOTE_PATH_Q="$(printf '%q' "$REMOTE_PATH")"
BOOKMARK_Q="$(printf '%q' "$BOOKMARK")"

# ------------------------------------------------------------------------------
# 5. Verify & Bootstrap Jujutsu on Remote Target
# ------------------------------------------------------------------------------
resolve_remote_jj() {
    ssh_target '
        if [ -x ~/.local/bin/jj ]; then
            echo ~/.local/bin/jj
        elif [ -x /usr/local/bin/jj ]; then
            echo /usr/local/bin/jj
        elif [ -x /usr/bin/jj ]; then
            echo /usr/bin/jj
        elif command -v jj >/dev/null 2>&1; then
            command -v jj
        fi
    ' 2>/dev/null || true
}

echo "[*] Verifying Jujutsu (jj) installation on $SSH_TARGET..."
REMOTE_JJ="$(resolve_remote_jj)"

if [[ -z "$REMOTE_JJ" ]]; then
    echo "[!] Jujutsu is missing on $SSH_TARGET."
    echo "    Streaming $REPO_ROOT/admin/jj-install.py to $SSH_TARGET..."
    ssh_target "python3 -s -- --user" < "$REPO_ROOT/admin/jj-install.py"
    REMOTE_JJ="$(resolve_remote_jj)"
    if [[ -z "$REMOTE_JJ" ]]; then
        echo "[-] Error: Failed to locate Jujutsu binary on $SSH_TARGET after installation." >&2
        exit 1
    fi
fi

REMOTE_JJ_Q="$(printf '%q' "$REMOTE_JJ")"
REMOTE_JJ_VER=$(ssh_target "$REMOTE_JJ_Q --version 2>/dev/null" || true)
echo "    [+] Detected on target: $REMOTE_JJ_VER ($REMOTE_JJ)"

# ------------------------------------------------------------------------------
# 5b. Verify Git (git-receive-pack) on Remote Target
# ------------------------------------------------------------------------------
echo "[*] Verifying Git transport capability on $SSH_TARGET..."
if ! ssh_target "command -v git-receive-pack >/dev/null 2>&1"; then
    echo "[-] Error: 'git-receive-pack' is not installed on $SSH_TARGET." >&2
    echo "    Git is required on the target host to receive pushes over SSH." >&2
    echo "    Please install it on the target host:" >&2
    echo "      RHEL/CentOS:   sudo dnf install -y git-core" >&2
    echo "      Debian/Ubuntu: sudo apt-get install -y git" >&2
    exit 1
fi

# ------------------------------------------------------------------------------
# 6. Branch: Cold Path (First Time) vs. Warm Path (Normal Switch)
# ------------------------------------------------------------------------------
REMOTE_REPO_READY=$(ssh_target "[ -d ${REMOTE_PATH_Q}/.jj ] || [ -d ${REMOTE_PATH_Q}/.git ] && echo 'yes' || echo 'no'")

if [[ "$REMOTE_REPO_READY" == "no" ]]; then
    echo "--------------------------------------------------------------------"
    echo "[*] Cold Setup: Initializing project on $SSH_TARGET..."
    echo "    Target directory: $REMOTE_PATH"
    ssh_target "mkdir -p $REMOTE_PATH_Q"

    echo "    Seeding workspace files via rsync..."
    rsync -avz --exclude='.git' --exclude='.jj' "$PROJECT_ROOT/" "${SSH_TARGET}:${REMOTE_PATH}/"

    echo "    Initializing Jujutsu repository on target..."
    ssh_target "cd $REMOTE_PATH_Q && $REMOTE_JJ_Q --no-pager git init --colocate"

    # Determine remote git store
    REMOTE_GIT_PATH="${REMOTE_PATH}/.jj/repo/store/git"
    if ssh_target "[ -d ${REMOTE_PATH_Q}/.git ]"; then
        ssh_target "cd $REMOTE_PATH_Q && git config receive.denyCurrentBranch ignore"
        REMOTE_GIT_PATH="${REMOTE_PATH}/.git"
    fi
    REMOTE_GIT_URL="ssh://${SSH_TARGET}${REMOTE_GIT_PATH}"

    echo "[*] Registering 'target' remote in WSL ($REMOTE_GIT_URL)..."
    if jj --no-pager git remote list 2>/dev/null | grep -q "^target "; then
        jj --no-pager git remote remove target >/dev/null 2>&1 || true
    fi
    jj --no-pager git remote add target "$REMOTE_GIT_URL"

    # Sync remote tracking state and track bookmark
    jj --no-pager git fetch --remote target >/dev/null 2>&1 || true
    jj --no-pager bookmark track "${BOOKMARK}@target" 2>/dev/null || true

    echo "[*] Pushing bookmark '$BOOKMARK' to $SSH_TARGET..."
    jj --no-pager git push --remote target --bookmark "$BOOKMARK"

    echo "[*] Advancing remote working copy revision on target..."
    ssh_target "cd $REMOTE_PATH_Q && $REMOTE_JJ_Q --no-pager new $BOOKMARK_Q >/dev/null 2>&1"

else
    echo "--------------------------------------------------------------------"
    echo "[*] Warm Switch: Updating 'target' remote pointer in WSL..."
    REMOTE_GIT_PATH="${REMOTE_PATH}/.jj/repo/store/git"
    if ssh_target "[ -d ${REMOTE_PATH_Q}/.git ]"; then
        ssh_target "cd $REMOTE_PATH_Q && git config receive.denyCurrentBranch ignore"
        REMOTE_GIT_PATH="${REMOTE_PATH}/.git"
    fi
    REMOTE_GIT_URL="ssh://${SSH_TARGET}${REMOTE_GIT_PATH}"

    if jj --no-pager git remote list 2>/dev/null | grep -q "^target "; then
        jj --no-pager git remote remove target >/dev/null 2>&1 || true
    fi
    jj --no-pager git remote add target "$REMOTE_GIT_URL"

    # Sync remote tracking state and track bookmark
    echo "[*] Synchronizing remote tracking state from $SSH_TARGET..."
    jj --no-pager git fetch --remote target >/dev/null 2>&1 || true
    jj --no-pager bookmark track "${BOOKMARK}@target" 2>/dev/null || true

    echo "[*] Pushing bookmark '$BOOKMARK' to $SSH_TARGET..."
    jj --no-pager git push --remote target --bookmark "$BOOKMARK"

    echo "[*] Advancing remote working copy revision on target..."
    ssh_target "cd $REMOTE_PATH_Q && $REMOTE_JJ_Q --no-pager new $BOOKMARK_Q >/dev/null 2>&1"
fi

# ------------------------------------------------------------------------------
# 7. Post-Push Sanity & Cryptographic Drift Verification
# ------------------------------------------------------------------------------
echo "--------------------------------------------------------------------"
echo "[*] Verifying repository sanity and tree alignment..."

LOCAL_COMMIT=$(jj --no-pager log --no-graph -r "$BOOKMARK" -T commit_id 2>/dev/null || true)
REMOTE_COMMIT=$(ssh_target "cd $REMOTE_PATH_Q && $REMOTE_JJ_Q --no-pager log --no-graph -r $BOOKMARK_Q -T commit_id 2>/dev/null" || true)

LOCAL_COMMIT="$(echo "$LOCAL_COMMIT" | tr -d '[:space:]')"
REMOTE_COMMIT="$(echo "$REMOTE_COMMIT" | tr -d '[:space:]')"

if [[ -n "$LOCAL_COMMIT" && -n "$REMOTE_COMMIT" && "$LOCAL_COMMIT" == "$REMOTE_COMMIT" ]]; then
    echo "[✓] Sanity check PASSED."
    echo "    Commit ID:     ${LOCAL_COMMIT:0:12}"
    echo "    Bookmark:      $BOOKMARK"
    echo "    Target State:  Synchronized bit-for-bit with WSL"
else
    local_short="${LOCAL_COMMIT:0:12}"
    remote_short="${REMOTE_COMMIT:0:12}"
    echo "[!] WARNING: Commit mismatch detected between WSL and $SSH_TARGET!"
    echo "    WSL Commit:    ${local_short:-none}"
    echo "    Target Commit: ${remote_short:-none}"
    echo "    Check remote status: ssh $SSH_TARGET \"cd '$REMOTE_PATH' && $REMOTE_JJ --no-pager status\""
    exit 1
fi

echo "===================================================================="
echo "[+] Active target switched to: $SSH_TARGET"
echo "    Push updates anytime via:  jj git push --remote target --bookmark $BOOKMARK"
echo "    Advance remote copy via:   ssh $SSH_TARGET \"cd '$REMOTE_PATH' && $REMOTE_JJ new $BOOKMARK\""
echo "===================================================================="
