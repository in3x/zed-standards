#!/usr/bin/env bash
# ==============================================================================
# Safe Deployment & File Installation Library
# ==============================================================================

# Ensures the calling script has root/sudo privileges when required
require_root() {
    if [[ $EUID -ne 0 ]]; then
        echo "[-] Error: This deployment script must be run as root (or via sudo)." >&2
        return 1
    fi
}

# Safely installs a file with change detection, interactive diffing, and permissions.
# Usage: install_file_safely <src> <dest> [mode] [owner] [group] [--yes]
#   --yes (6th arg) skips the interactive prompt and overwrites on diff;
#   without it, a non-TTY stdin is an error (automation must be explicit).
install_file_safely() {
    local src="$1"
    local dest="$2"
    local mode="${3:-0644}"
    local owner="${4:-root}"
    local group="${5:-root}"
    local assume_yes="${6:-}"

    if [[ ! -f "$src" ]]; then
        echo "[-] Error: Source file not found: $src" >&2
        return 1
    fi

    mkdir -p "$(dirname "$dest")"

    # Stages src into a temp file in the destination directory, then atomically
    # renames it over dest (same filesystem => atomic). On overwrite, a
    # timestamped backup of the original is created first.
    _stage_and_install() {
        local tmp="$dest.tmp.$$"
        if ! cp "$src" "$tmp" || ! chmod "$mode" "$tmp"; then
            rm -f "$tmp"
            echo "[-] Error: failed to stage $dest; original left untouched." >&2
            return 1
        fi
        chown "$owner:$group" "$tmp" 2>/dev/null || true
        mv -f "$tmp" "$dest"
    }

    if [[ -f "$dest" ]]; then
        if cmp -s "$src" "$dest"; then
            echo "   [UNCHANGED] $dest"
            # Never force mode/owner on an unchanged file: verify and warn only,
            # so an intentionally stricter mode (e.g. 0600 on a secret) survives.
            local current_mode
            current_mode="$(stat -c '%a' "$dest" 2>/dev/null || echo '?')"
            if [[ "$current_mode" != "$mode" ]]; then
                echo "   [!] Warning: $dest has mode $current_mode (expected $mode); left unchanged." >&2
            fi
            return 0
        fi

        echo "   [DIFF DETECTED] $dest exists and differs from source."

        if [[ "$assume_yes" != "--yes" && "$assume_yes" != "-y" ]] && ! [[ -t 0 ]]; then
            echo "[-] Error: stdin is not a TTY; pass --yes to overwrite $dest non-interactively." >&2
            return 1
        fi

        while true; do
            local choice=""
            if [[ "$assume_yes" == "--yes" || "$assume_yes" == "-y" ]]; then
                choice="y"
            else
                read -r -p "   Action for $dest [y=Overwrite / d=Show diff / n=Skip / c=Cancel]: " choice || {
                    echo "[-] Error: EOF on stdin; aborting without changes." >&2
                    return 1
                }
            fi
            case "$choice" in
                [Dd]*)
                    echo "   --- Diff ($dest -> $src) ---"
                    diff -u "$dest" "$src" || true
                    echo "   ----------------------------"
                    ;;
                [Yy]*)
                    local backup
                    backup="$dest.bak.$(date -u +%Y%m%dT%H%M%SZ)"
                    cp -p "$dest" "$backup"
                    _stage_and_install || return 1
                    echo "   [UPDATED] $dest (backup: $backup)"
                    return 0
                    ;;
                [Nn]*)
                    echo "   [SKIPPED] Left $dest unchanged."
                    return 0
                    ;;
                [Cc]*)
                    echo "[-] Deployment canceled by user." >&2
                    return 1
                    ;;
                *)
                    echo "   Please enter 'y', 'd', 'n', or 'c'."
                    ;;
            esac
        done
    else
        _stage_and_install || return 1
        echo "   [CREATED] $dest"
        return 0
    fi
}

# Safely creates or updates a symlink to an executable in /usr/local/bin or ~/.local/bin
install_symlink() {
    local target="$1"
    local link_name="$2"

    mkdir -p "$(dirname "$link_name")"
    if [[ -d "$link_name" && ! -L "$link_name" ]]; then
        echo "[-] Error: $link_name is a real directory; refusing to nest a symlink inside it." >&2
        return 1
    fi
    ln -sf "$target" "$link_name"
    echo "   [SYMLINK] $link_name -> $target"
}

# Restores SELinux security context on target paths if SELinux is active (RHEL/CentOS)
restorecon_if_selinux() {
    local target_path="$1"
    if command -v selinuxenabled >/dev/null 2>&1 && selinuxenabled; then
        if command -v restorecon >/dev/null 2>&1; then
            restorecon -Rv "$target_path" >/dev/null 2>&1 || true
            echo "   [SELINUX] Restored security contexts on $target_path"
        fi
    fi
}
