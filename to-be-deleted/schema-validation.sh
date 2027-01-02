#!/usr/bin/env bash

# Schema validation helper functions

# Validate schema version
validate_schema_version() {
    local required_schema_version="$1"
    local config_path="$2"

    # Read current schema version from config
    local current_schema_version
    if [[ -f "$config_path" ]]; then
        current_schema_version=$(grep "^SCHEMA_VERSION=" "$config_path" | cut -d'=' -f2)
    else
        current_schema_version="0.0"
    fi

    # Compare versions
    if [[ "$current_schema_version" < "$required_schema_version" ]]; then
        echo "[!] FATAL: Schema version mismatch" >&2
        echo "    Current schema version: $current_schema_version" >&2
        echo "    Required schema version: $required_schema_version" >&2
        echo "    Run 'deploy.sh --migrate' to upgrade configuration before starting services." >&2
        exit 2
    fi
}
