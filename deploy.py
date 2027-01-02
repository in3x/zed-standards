#!/usr/bin/env python3
"""Bag of Parts deployer — stateful config migration and activation.

Complements install.py per the `admin-lifecycle` standard:
  - install  = stateless artifact placement (install.py)
  - deploy   = stateful activation on hosts with live on-disk config

`deploy --migrate <app>`:
  1. creates a timestamped 0600 backup of the live config,
  2. merges the conf/ template skeleton with the authoritative on-disk data
     via dev_bootstrap.merge (new keys get defaults, removed keys are marked
     `### removed [schema X]`),
  3. advances the on-disk schema_version,
  4. restarts services (override with --no-restart).

Never mutates live credentials: the merge engine treats on-disk values as
authoritative and never rewrites them from the template.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_DIR / "lib" / "python"))

from dev_bootstrap.merge import (
    check_schema_compatibility,
    extract_schema_version,
    merge_text,
)
from dev_bootstrap.schema import preflight_audit, read_schema_version
from dev_bootstrap.security import UserError, atomic_write, backup_file, mode_of

DEFAULT_CONFIG_DIR = Path("/etc/bag-of-parts")
DEFAULT_TEMPLATE_DIR = REPO_DIR / "conf"


def _fail(message: str) -> int:
    print(f"[-] Error: {message}", file=sys.stderr)
    return 1


def migrate(
    app: str,
    config_path: Path,
    template_path: Path,
    restart: bool,
    service_name: str | None,
) -> int:
    if not config_path.is_file():
        return _fail(
            f"Live config not found: {config_path}. "
            "Nothing to migrate (run install first)."
        )
    if not template_path.is_file():
        return _fail(
            f"Template not found: {template_path}. "
            f"Add a conf/ template for '{app}' in bag-of-parts before migrating."
        )

    site_text = config_path.read_text(encoding="utf-8")
    template_text = template_path.read_text(encoding="utf-8")

    site_schema = extract_schema_version(site_text)
    tpl_schema = extract_schema_version(template_text)
    if tpl_schema is None:
        return _fail(
            f"Template {template_path} has no schema_version; refusing to migrate."
        )
    check_schema_compatibility(site_schema, tpl_schema, str(config_path))

    merged, actions = merge_text(template_text, site_text)

    backup = backup_file(config_path)
    os.chmod(backup, 0o600)
    print(f"[+] Backup created: {backup} (0600)")

    atomic_write(config_path, merged, mode_of(config_path))
    print(
        f"[+] Migrated {config_path}: schema_version {site_schema or '(none)'} -> {tpl_schema}"
    )
    for action in actions:
        print(f"    - {action}")

    if restart:
        unit = service_name or f"{app}.service"
        print(f"[*] Restarting {unit} ...")
        result = subprocess.run(["systemctl", "restart", unit], check=False)
        if result.returncode != 0:
            return _fail(
                f"Failed to restart {unit} (systemctl exit {result.returncode})."
            )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Bag of Parts deployer — stateful config migration (deploy --migrate).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --migrate updates-notify
  %(prog)s --migrate updates-notify --config /etc/updates-notify/config.toml \\
      --template conf/updates-notify.toml
  %(prog)s --migrate updates-notify --no-restart
        """,
    )
    parser.add_argument(
        "app", help="Application name (used for default paths and service unit)."
    )
    parser.add_argument(
        "--migrate",
        dest="migrate",
        action="store_true",
        help="Run explicit migration & activation (the only stateful operation).",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help=f"Live config path (default: {DEFAULT_CONFIG_DIR}/<app>/config.toml).",
    )
    parser.add_argument(
        "--template",
        type=Path,
        default=None,
        help=f"Template path (default: {DEFAULT_TEMPLATE_DIR}/<app>.toml).",
    )
    parser.add_argument(
        "--service",
        default=None,
        help="systemd unit to restart (default: <app>.service).",
    )
    parser.add_argument(
        "--no-restart",
        dest="restart",
        action="store_false",
        help="Do not restart the service after migrating.",
    )
    parser.add_argument(
        "--audit-only",
        action="store_true",
        help="Pre-flight schema audit only: warn if on-disk schema is stale, change nothing.",
    )
    args = parser.parse_args()

    config_path = args.config or DEFAULT_CONFIG_DIR / args.app / "config.toml"
    template_path = args.template or DEFAULT_TEMPLATE_DIR / f"{args.app}.toml"
    required = read_schema_version(template_path) or "1.0"

    if args.audit_only:
        return preflight_audit(config_path, required)

    if not args.migrate:
        return _fail(
            "deploy performs no implicit actions. "
            "Run 'deploy.py --migrate <app>' for explicit migration, "
            "or '--audit-only' for a pre-flight schema audit."
        )

    try:
        return migrate(args.app, config_path, template_path, args.restart, args.service)
    except UserError as error:
        return _fail(str(error))


if __name__ == "__main__":
    sys.exit(main())
