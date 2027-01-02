#!/usr/bin/env python3
"""Universal Site Profile Manager with auto-discovery and XDG support.

Auto-discovers repository root, project name, and templates from the current
working directory. Manages external site profiles and secrets under
~/.config/<project>/ using only the Python standard library (3.11+).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tomllib
from pathlib import Path

# Ensure parent directory is in sys.path when executed directly via symlink
_PACKAGE_DIR = Path(__file__).resolve().parent.parent
if str(_PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_DIR))

__version__ = "1.4"

# Re-export modules and primitives for backwards compatibility
from dev_bootstrap import archive, merge, migration, paths, security
from dev_bootstrap.archive import backup_sites, restore_sites, validate_archive_members
from dev_bootstrap.merge import (
    block_keys,
    discover_template,
    ensure_secret_file,
    initialize_profile,
    insertion_index,
    is_secret_template,
    key_of,
    merge_skeletal_profile,
    merge_text,
    profile_templates,
    reject_repo_local_credentials,
    secret_template_path,
    section_of,
    split_blocks,
    update_profile,
)
from dev_bootstrap.migration import (
    SENSITIVE_MARKERS,
    assignment_value,
    extract_assignments,
    find_assignment,
    insert_assignment,
    is_placeholder,
    is_sensitive,
    migrate_secrets,
    remove_migrated_lines,
    toml_string,
    upsert_assignments,
)
from dev_bootstrap.paths import (
    available_sites,
    discover_project_name,
    find_profile,
    find_repo_root,
    get_xdg_config_home,
    resolve_legacy_profile_root,
    resolve_profile_root,
    resolve_secrets_root,
    resolve_site,
    resolve_xdg_root,
    validate_site_name,
)
from dev_bootstrap.security import (
    UserError,
    atomic_write,
    backup_file,
    enforce_permissions,
    ensure_dir,
    mode_of,
    secure_write,
)

__all__ = [
    "SENSITIVE_MARKERS",
    "UserError",
    "__version__",
    "archive",
    "assignment_value",
    "atomic_write",
    "available_sites",
    "backup_file",
    "backup_sites",
    "block_keys",
    "build_parser",
    "discover_project_name",
    "discover_template",
    "edit_config",
    "edit_secrets",
    "enforce_permissions",
    "ensure_dir",
    "ensure_secret_file",
    "extract_assignments",
    "find_assignment",
    "find_profile",
    "find_repo_root",
    "get_xdg_config_home",
    "initialize_profile",
    "insert_assignment",
    "insertion_index",
    "is_placeholder",
    "is_secret_template",
    "is_sensitive",
    "key_of",
    "list_sites",
    "main",
    "merge",
    "merge_skeletal_profile",
    "merge_text",
    "migrate_secrets",
    "migration",
    "mode_of",
    "parse_toml",
    "paths",
    "profile_templates",
    "reject_repo_local_credentials",
    "remove_migrated_lines",
    "resolve_legacy_profile_root",
    "resolve_profile_root",
    "resolve_secrets_root",
    "resolve_site",
    "resolve_xdg_root",
    "restore_sites",
    "secret_template_path",
    "section_of",
    "secure_write",
    "security",
    "selected_action_site",
    "show_paths",
    "split_blocks",
    "toml_string",
    "update_profile",
    "upsert_assignments",
    "validate_archive_members",
    "validate_profile",
    "validate_site_name",
]


def parse_toml(path: Path) -> None:
    try:
        tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeError) as error:
        raise UserError(f"Invalid TOML in {path}: {error}") from error


def edit_config(
    site: str,
    profile_root: Path,
    legacy_root: Path,
    repo_root: Path,
    project: str,
    secrets_root: Path,
    template_override: Path | None = None,
    secret_file: Path | None = None,
) -> None:
    profile = find_profile(site, profile_root, legacy_root)
    if profile is None:
        initialize_profile(
            site,
            repo_root,
            project,
            profile_root,
            secrets_root,
            template_override,
            secret_file,
        )
        profile = profile_root / site

    if template_override:
        target = profile / template_override.name
    else:
        template = discover_template(repo_root, project)
        target = profile / template.name
        if not target.exists():
            candidates = sorted(
                p
                for p in profile.iterdir()
                if p.is_file()
                and not p.is_symlink()
                and p.name not in {"secrets.toml", "api-token"}
            )
            if candidates:
                target = candidates[0]

    if not target.exists():
        template = template_override or discover_template(repo_root, project)
        secure_write(target, template.read_bytes(), 0o644)
        print(f"[+] Initialized {target} from {template.name}")

    editor = os.environ.get("EDITOR") or "nano"
    print(f"[*] Editing site configuration: {target}")
    try:
        subprocess.run([editor, str(target)], check=True)
    finally:
        if target.is_symlink():
            raise UserError(
                f"Editor replaced the configuration with a symlink: {target}"
            )
        if target.parent.is_symlink():
            raise UserError(f"Editor replaced the profile directory: {target.parent}")
        os.chmod(target.parent, 0o755)
        if target.exists():
            os.chmod(target, 0o644)
    if not target.is_file():
        raise UserError(f"Editor did not leave a regular configuration file: {target}")
    print(f"[+] Configuration saved: {target} (0644).")


def edit_secrets(
    site: str,
    secrets_root: Path,
    repo_root: Path,
    project: str,
    secret_file: Path | None = None,
) -> None:
    path = ensure_secret_file(site, secrets_root, repo_root, project, secret_file)
    editor = os.environ.get("EDITOR") or "nano"
    print(f"[*] Editing external secrets: {path}")
    try:
        subprocess.run([editor, str(path)], check=True)
    finally:
        if path.is_symlink():
            raise UserError(f"Editor replaced the secret with a symlink: {path}")
        if path.parent.is_symlink():
            raise UserError(f"Editor replaced the secrets directory: {path.parent}")
        os.chmod(path.parent, 0o700)
        if path.exists():
            os.chmod(path, 0o600)
    if not path.is_file():
        raise UserError(f"Editor did not leave a regular secrets file: {path}")
    print(f"[+] Secrets saved and secured: {path} (0600).")


def validate_profile(
    site: str,
    profile_root: Path,
    legacy_root: Path,
    secrets_root: Path,
    project: str,
    secret_file: Path | None = None,
) -> int:
    profile = find_profile(site, profile_root, legacy_root)
    if profile is None:
        print(f"[-] Site profile {site!r} not found.", file=sys.stderr)
        return 1

    errors: list[str] = []
    xdg_root = resolve_xdg_root(project)

    for path in [profile, *sorted(profile.rglob("*"))]:
        if path.is_symlink():
            errors.append(f"Symlink is forbidden: {path}")
            continue
        if path.is_file():
            if (
                path.suffix.lower() in {".conf", ".toml"}
                and path.name != "secrets.toml"
            ):
                try:
                    parse_toml(path)
                except UserError as error:
                    errors.append(str(error))
            if ".bak" in path.name and mode_of(path) != 0o600:
                errors.append(
                    f"Backup must be 0600: {path} (found {mode_of(path):04o})"
                )

    secret_path = secret_file or secrets_root / f"{site}.toml"
    legacy_secret = profile / "secrets.toml"
    legacy_token = profile / "api-token"
    legacy_profiles = {profile, legacy_root / site}
    for legacy_profile in legacy_profiles:
        for name in ("secrets.toml", "api-token"):
            credential = legacy_profile / name
            if credential.exists() or credential.is_symlink():
                errors.append(
                    f"Legacy repo-local credential requires migration: {credential}"
                )

    selected = next(
        (p for p in (secret_path, legacy_secret, legacy_token) if p.is_file()), None
    )
    if selected is None:
        errors.append(f"No secrets file found for {site!r}.")
    else:
        if selected.is_symlink():
            errors.append(f"Symlinked secret is forbidden: {selected}")
        else:
            if mode_of(selected) != 0o600:
                errors.append(
                    f"Secret must be 0600: {selected} (found {mode_of(selected):04o})"
                )
            if mode_of(selected.parent) != 0o700:
                errors.append(
                    f"Secret directory must be 0700: {selected.parent} "
                    f"(found {mode_of(selected.parent):04o})"
                )
            if selected.parent == secrets_root and mode_of(xdg_root) != 0o700:
                errors.append(
                    f"XDG project directory must be 0700: {xdg_root} "
                    f"(found {mode_of(xdg_root):04o})"
                )
            if selected.suffix.lower() == ".toml":
                try:
                    parse_toml(selected)
                except UserError as error:
                    errors.append(str(error))

    if errors:
        for error in errors:
            print(f"[-] {error}", file=sys.stderr)
        return 1
    print(f"[+] Profile and external secrets validated for {site!r}: {profile}")
    return 0


def show_paths(
    site: str,
    repo_root: Path,
    project: str,
    profile_root: Path,
    legacy_root: Path,
    secrets_root: Path,
    secret_file: Path | None = None,
) -> None:
    profile = find_profile(site, profile_root, legacy_root)
    secret = secret_file or secrets_root / f"{site}.toml"
    print("=" * 60)
    print(f" Site Profile Locations: {site}")
    print("=" * 60)
    print(f"  Config Base      : {get_xdg_config_home()}")
    print(f"  Repository Root  : {repo_root}")
    print(f"  Project Name     : {project}")
    print(f"  Profile Root     : {profile_root}")
    if profile:
        print(f"  Active Profile   : {profile} [exists]")
    else:
        print(f"  Active Profile   : {profile_root / site} [not created yet]")
    print(f"  Secrets Root     : {secrets_root}")
    if secret.exists():
        print(f"  Active Secret    : {secret} [exists]")
    else:
        print(f"  Active Secret    : {secret} [not created yet]")
    print("=" * 60)


def list_sites(profile_root: Path, legacy_root: Path) -> None:
    sites = available_sites(profile_root, legacy_root)
    if not sites:
        print("[i] No site profiles found.")
        return
    print("Configured Site Profiles:")
    for site in sites:
        profile = find_profile(site, profile_root, legacy_root)
        source = (
            "XDG" if profile and profile.parent == profile_root else "Legacy in-repo"
        )
        print(f"  - {site} ({source})")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="site-profile",
        description="Manage site profiles under ~/.config/<project>/ with auto-discovery and a legacy repo-local fallback.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "site", nargs="?", help="Site ID for initialization or Run N merge"
    )
    parser.add_argument(
        "-t",
        "--template",
        type=Path,
        help="Explicit template path (overrides auto-discovery)",
    )
    parser.add_argument(
        "--site-conf-dir",
        "--site-conf",
        dest="site_conf_dir",
        type=Path,
        help="Explicit profile root containing <site>/ directories",
    )
    parser.add_argument(
        "--secrets-file",
        type=Path,
        help="Explicit external secrets file path",
    )
    parser.add_argument(
        "-M",
        "--merge",
        metavar="FILE",
        type=Path,
        help="Merge a skeletal configuration or secrets file onto the template",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Explicit destination file for merge output (use '-' for stdout)",
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "-e",
        "--edit",
        nargs="?",
        const="",
        metavar="SITE",
        help="Edit site configuration in $EDITOR",
    )
    actions.add_argument(
        "-s",
        "--secrets",
        "--secret",
        nargs="?",
        const="",
        metavar="SITE",
        help="Edit external secrets in $EDITOR (or target secrets when combined with --merge)",
    )
    actions.add_argument(
        "-v",
        "--validate",
        nargs="?",
        const="",
        metavar="SITE",
        help="Validate profile syntax and permissions",
    )
    actions.add_argument(
        "-m",
        "--migrate",
        nargs="?",
        const="",
        metavar="SITE",
        help="Migrate legacy in-repo secrets to XDG",
    )
    actions.add_argument(
        "-b",
        "--backup",
        nargs="?",
        const="",
        metavar="OUT_DIR",
        help="Back up XDG profiles and secrets to a 0600 tar.gz",
    )
    actions.add_argument(
        "-r",
        "--restore",
        metavar="FILE",
        type=Path,
        help="Restore a backup tar.gz archive",
    )
    actions.add_argument(
        "-p",
        "--path",
        nargs="?",
        const="",
        metavar="SITE",
        help="Print active filesystem paths",
    )
    actions.add_argument(
        "-l",
        "--list",
        action="store_true",
        help="List existing site profiles",
    )
    return parser


def selected_action_site(
    args: argparse.Namespace, action_value: str | None
) -> str | None:
    if action_value and args.site and action_value != args.site:
        raise UserError("Conflicting positional and action-specific site arguments.")
    return action_value or args.site


def main() -> int:
    try:
        # Support "site-profile merge <file> [site]" subcommand alias
        if len(sys.argv) > 1 and sys.argv[1] == "merge":
            sys.argv[1] = "--merge"

        args = build_parser().parse_args()
        repo_root = find_repo_root()
        project = discover_project_name(repo_root)
        profile_root = resolve_profile_root(repo_root, project)
        legacy_root = resolve_legacy_profile_root(repo_root)
        secrets_root = resolve_secrets_root(project)
        secret_file: Path | None = None

        if args.site_conf_dir:
            profile_root = Path(os.path.abspath(args.site_conf_dir.expanduser()))
        if args.secrets_file:
            secret_file = Path(os.path.abspath(args.secrets_file.expanduser()))
            secrets_root = secret_file.parent

        if args.list:
            list_sites(profile_root, legacy_root)
            return 0

        if args.restore is not None:
            restore_sites(args.restore, project, profile_root, secrets_root)
            return 0

        if args.backup is not None:
            backup_sites(args.backup or None, project, profile_root, secrets_root)
            return 0

        if args.merge is not None:
            if (
                args.edit is not None
                or args.validate is not None
                or args.migrate is not None
                or args.backup is not None
                or args.restore is not None
                or args.path is not None
                or args.list
            ):
                raise UserError(
                    "--merge cannot be combined with actions other than --secret/--secrets."
                )

            is_secret = args.secrets is not None
            action_site = args.secrets if (is_secret and args.secrets) else None
            site = selected_action_site(args, action_site)

            merge_skeletal_profile(
                args.merge,
                site,
                repo_root,
                project,
                profile_root,
                legacy_root,
                secrets_root,
                args.template,
                args.output,
                secret_file,
                is_secret=is_secret,
            )
            return 0

        for action in ("edit", "secrets", "validate", "migrate", "path"):
            action_value = getattr(args, action)
            if action_value is None:
                continue
            site = resolve_site(
                selected_action_site(args, action_value),
                profile_root,
                legacy_root,
                False,
            )
            if action == "edit":
                edit_config(
                    site,
                    profile_root,
                    legacy_root,
                    repo_root,
                    project,
                    secrets_root,
                    args.template,
                    secret_file,
                )
                return 0
            if action == "secrets":
                edit_secrets(site, secrets_root, repo_root, project, secret_file)
                return 0
            if action == "validate":
                return validate_profile(
                    site,
                    profile_root,
                    legacy_root,
                    secrets_root,
                    project,
                    secret_file,
                )
            if action == "migrate":
                return migrate_secrets(
                    site,
                    profile_root,
                    legacy_root,
                    secrets_root,
                    repo_root,
                    project,
                    secret_file,
                )
            if action == "path":
                show_paths(
                    site,
                    repo_root,
                    project,
                    profile_root,
                    legacy_root,
                    secrets_root,
                    secret_file,
                )
                return 0

        site = resolve_site(args.site, profile_root, legacy_root, True)
        profile = find_profile(site, profile_root, legacy_root)
        if profile is None:
            initialize_profile(
                site,
                repo_root,
                project,
                profile_root,
                secrets_root,
                args.template,
                secret_file,
            )
        else:
            update_profile(profile, repo_root, project, args.template)
            print(f"[+] Run N merge complete for {site!r}: {profile}")
        return 0
    except UserError as error:
        print(f"[-] Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
