#!/usr/bin/env bash
# ==============================================================================
# lib-secret.sh — Shell wrapper around canonical Python dev_bootstrap.secret
# Sourced by bash scripts (via lib-common.sh) for Diceware credentials & ceremonies
# ==============================================================================

# Generates a cryptographically strong Diceware passphrase (~75+ bits entropy).
# Formatted as: word-word-word-word-XXX-XXXX
# Exit status of the underlying generator propagates; empty output is an error.
generate_diceware_passphrase() {
    local words_count="${1:-4}"
    local digits_count="${2:-7}"
    local wordlist="${3:-}"
    local out="" rc=0

    if command -v diceware &>/dev/null; then
        local -a args=("diceware" "diceware" "-w" "${words_count}" "-d" "${digits_count}")
        if [[ -n "$wordlist" && -f "$wordlist" ]]; then
            args+=("--wordlist" "$wordlist")
        fi
        out="$("${args[@]}")" || rc=$?
    elif command -v python3 &>/dev/null; then
        local -a py_args=("-m" "dev_bootstrap.secret" "diceware" "-w" "${words_count}" "-d" "${digits_count}")
        if [[ -n "$wordlist" && -f "$wordlist" ]]; then
            py_args+=("--wordlist" "$wordlist")
        fi
        out="$(python3 "${py_args[@]}")" || rc=$?
    else
        # Minimal emergency fallback if python3 is unavailable.
        # Fail loudly on short/empty output instead of returning success.
        out="$(LC_ALL=C tr -dc 'A-Za-z0-9_-' </dev/urandom 2>/dev/null | head -c 32 || true)"
        if [[ ${#out} -ne 32 ]]; then
            echo "[-] Error: /dev/urandom fallback produced ${#out} chars (expected 32)." >&2
            return 1
        fi
        printf '%s\n' "$out"
        return 0
    fi

    if [[ $rc -ne 0 ]]; then
        echo "[-] Error: passphrase generator failed (exit $rc)." >&2
        return "$rc"
    fi
    if [[ -z "$out" ]]; then
        echo "[-] Error: passphrase generator returned empty output." >&2
        return 1
    fi
    printf '%s\n' "$out"
    return 0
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
# The secret is NEVER passed as a CLI argument (it would leak via `ps` and
# shell history); it is handed to the ceremony through the environment only.
proof_of_capture_ceremony() {
    local secret="$1"
    local label="${2:-Credential}"

    if command -v diceware &>/dev/null; then
        DICEWARE_SECRET="$secret" diceware ceremony "$label"
    elif command -v python3 &>/dev/null; then
        DICEWARE_SECRET="$secret" python3 -m dev_bootstrap.secret ceremony "$label"
    else
        echo "[-] Error: diceware / python3 not found for proof-of-capture ceremony." >&2
        return 1
    fi
}
