"""Fail-closed schema_version startup gate for daemons and CLI entrypoints.

Replaces the old lib/sh/schema-validation.sh. Pure Python: no sed, no shell
interpolation, so config values can never corrupt parsing.

Usage from any CLI/daemon entrypoint:

    from dev_bootstrap.schema import assert_schema_current
    assert_schema_current("/etc/<app>/config.toml", required="2.0")

On a stale schema the process logs an actionable fatal error and exits 2.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from .merge import extract_schema_version
from .security import UserError

SCHEMA_RE = re.compile(
    r'^\s*schema_version\s*=\s*["\']?([0-9]+(?:\.[0-9]+)?)["\']?',
    re.MULTILINE,
)


class StaleSchemaError(UserError):
    """Raised when on-disk schema_version is older than the runtime requirement."""


def read_schema_version(config_path: Path) -> str | None:
    """Read schema_version from a TOML/INI-style config file. None if absent."""
    if not config_path.is_file():
        return None
    return extract_schema_version(config_path.read_text(encoding="utf-8"))


def _parse(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def is_current(on_disk: str | None, required: str) -> bool:
    """True when on_disk >= required (missing on-disk schema is stale)."""
    if on_disk is None:
        return False
    return _parse(on_disk) >= _parse(required)


def assert_schema_current(config_path: str | Path, required: str) -> str:
    """Fail-closed gate: return the on-disk schema version, or exit(2).

    Prints an actionable fatal error to stderr and exits 2 when the on-disk
    schema_version is missing or older than `required`.
    """
    path = Path(config_path)
    on_disk = read_schema_version(path)
    if on_disk is not None and is_current(on_disk, required):
        return on_disk
    print(
        "[!] FATAL: Stale configuration schema detected.",
        file=sys.stderr,
    )
    print(
        f"    Config file: {path}",
        file=sys.stderr,
    )
    print(
        f"    On-disk schema_version: {on_disk or '(missing)'}",
        file=sys.stderr,
    )
    print(f"    Required schema_version: {required}", file=sys.stderr)
    print(
        "    Run 'deploy --migrate' to upgrade configuration before starting services.",
        file=sys.stderr,
    )
    raise SystemExit(2)


def preflight_audit(config_path: str | Path, required: str) -> int:
    """Installer-side pre-flight schema audit.

    Returns 0 when the on-disk schema is current or absent; prints the
    unmistakable stale-schema warning and returns 1 when stale.
    """
    path = Path(config_path)
    on_disk = read_schema_version(path)
    if on_disk is None or is_current(on_disk, required):
        return 0
    print(
        f"[!] ATTENTION: Stale configuration schema detected on disk "
        f"(schema {on_disk} < required {required}).",
        file=sys.stderr,
    )
    print(
        f"    Config file: {path}",
        file=sys.stderr,
    )
    print(
        "    Run 'deploy --migrate' to upgrade configuration before starting services.",
        file=sys.stderr,
    )
    return 1
