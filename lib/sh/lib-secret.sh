#!/usr/bin/env bash
# ==============================================================================
# lib-secret.sh — Shell wrapper around canonical Python dev_bootstrap.secret
# Sourced by bash scripts (via lib-common.sh) for Diceware credentials & ceremonies
# ==============================================================================

# Generates a cryptographically strong Diceware passphrase (~75+ bits entropy).
# Formatted as: word-word-word-word-XXX-XXXX
generate_diceware_passphrase() {
    local words_count="${1:-4}"
    local digits_count="${2:-7}"
    local wordlist="${3:-}"

    if command -v diceware &>/dev/null; then
        local -a args=("diceware" "diceware" "-w" "${words_count}" "-d" "${digits_count}")
        if [[ -n "$wordlist" && -f "$wordlist" ]]; then
            args+=("--wordlist" "$wordlist")
        fi
        "${args[@]}"
        return 0
    elif command -v python3 &>/dev/null; then
        local -a py_args=("-m" "dev_bootstrap.secret" "diceware" "-w" "${words_count}" "-d" "${digits_count}")
        if [[ -n "$wordlist" && -f "$wordlist" ]]; then
            py_args+=("--wordlist" "$wordlist")
        fi
        python3 "${py_args[@]}"
        return 0
    fi

    # Minimal emergency fallback if python3 is unavailable
    LC_ALL=C tr -dc 'A-Za-z0-9_-' </dev/urandom 2>/dev/null | head -c 32
}

# Generates a human-friendly <adjective>-<noun> petname identifier
generate_friendly_name() {
    if command -v diceware &>/dev/null; then
        diceware petname
    elif command -v python3 &>/dev/null; then
        python3 -m dev_bootstrap.secret petname
    else
        echo "friendly-node"
    fi
}

# Interactive Proof-of-Capture Ceremony
# Forces operator to safely store the credential and verify it by re-entering.
proof_of_capture_ceremony() {
    local secret="$1"
    local label="${2:-Credential}"

    if command -v diceware &>/dev/null; then
        diceware ceremony "${secret}" "${label}"
    elif command -v python3 &>/dev/null; then
        python3 -m dev_bootstrap.secret ceremony "${secret}" "${label}"
    else
        echo "[-] Error: diceware / python3 not found for proof-of-capture ceremony." >&2
        return 1
    fi
}
