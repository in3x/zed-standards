#!/usr/bin/env bash
# ==============================================================================
# dev-bootstrap Common Platform Library Loader
# Sources platform detection, site resolution, and deployment primitives
# ==============================================================================

# DEV_LIB_DIR (not LIB_DIR) so sourcing this loader never clobbers a
# caller's own LIB_DIR variable.
DEV_LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

for lib_script in "$DEV_LIB_DIR"/lib-*.sh; do
    if [[ "$lib_script" != "${BASH_SOURCE[0]}" && -f "$lib_script" ]]; then
        source "$lib_script"
    fi
done
