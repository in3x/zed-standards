#!/usr/bin/env bash
# ==============================================================================
# Healthchecks & NTFY Telemetry Notification Library
# ==============================================================================

# Pings a Healthchecks.io (or compatible) monitoring URL.
# Best-effort: never fails the calling script, but reports failures on stderr.
provision_ping_hc() {
    local hc_url="${1:-${HC_PING_URL:-}}"
    local status="${2:-}"

    if [[ -z "$hc_url" ]]; then
        return 0
    fi

    local target_url="$hc_url"
    [[ -n "$status" ]] && target_url="${target_url}/${status}"
    local err_file
    err_file="$(mktemp)"
    local rc=0
    curl -fsS -m 10 "$target_url" >/dev/null 2>"$err_file" || rc=$?
    if [[ $rc -ne 0 ]]; then
        echo "[!] Warning: Healthchecks ping failed (rc=$rc) for ${target_url}" >&2
        sed 's/^/    curl: /' "$err_file" >&2 2>/dev/null || true
    fi
    rm -f "$err_file"
    return 0
}

# Sends push notifications via ntfy.sh (or self-hosted ntfy instance).
# Best-effort: never fails the calling script, but reports failures on stderr.
provision_send_ntfy() {
    local topic="${1:-${NTFY_TOPIC:-}}"
    local title="${2:-System Alert}"
    local message="${3:-No message body provided.}"
    local priority="${4:-default}"
    local token="${5:-${NTFY_AUTH_TOKEN:-${NTFY_TOKEN:-}}}"
    local server="${6:-${NTFY_URL:-https://ntfy.sh}}"

    if [[ -z "$topic" ]]; then
        return 0
    fi

    local err_file
    err_file="$(mktemp)"
    local rc=0
    if [[ -n "$token" ]]; then
        curl -fsS -m 10 \
             -K - \
             -H "Title: ${title}" \
             -H "Priority: ${priority}" \
             -d "${message}" \
             "${server%/}/${topic}" >/dev/null 2>"$err_file" \
             <<< "header = \"Authorization: Bearer ${token}\"" || rc=$?
    else
        curl -fsS -m 10 \
             -H "Title: ${title}" \
             -H "Priority: ${priority}" \
             -d "${message}" \
             "${server%/}/${topic}" >/dev/null 2>"$err_file" || rc=$?
    fi
    if [[ $rc -ne 0 ]]; then
        echo "[!] Warning: ntfy push to '${server%/}/${topic}' failed (rc=$rc)" >&2
        sed 's/^/    curl: /' "$err_file" >&2 2>/dev/null || true
    fi
    rm -f "$err_file"
    return 0
}

# Standard error trap handler for unattended scripts
provision_failure_handler() {
    local line_no="${1:-unknown}"
    local script_name="${2:-$(basename "$0")}"
    local host_name
    host_name="$(hostname 2>/dev/null || echo "host")"

    logger -t "${script_name}" "Script error occurred on line ${line_no}." 2>/dev/null || true
    provision_send_ntfy "${NTFY_TOPIC:-}" "🚨 Pipeline Failure: ${script_name}" "${script_name} crashed on ${host_name} at line ${line_no}." "urgent"
    provision_ping_hc "${HC_PING_URL:-}" "fail"
    exit 1
}
