"""Path resolution, repository root discovery, and site name validation."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path


def find_repo_root(start: Path | None = None) -> Path:
    """Walk up from start (default: cwd) to find the project root.

    The project root is the first directory containing .git, .jj, or conf/.
    """
    from .security import UserError

    current = (start or Path.cwd()).resolve()
    for parent in [current, *current.parents]:
        if (parent / ".git").exists() or (parent / ".jj").exists():
            return parent
        if (parent / "conf").is_dir():
            return parent
    raise UserError(
        f"Could not find repository root from {current}. "
        "Expected .git, .jj, or conf/ in a parent directory."
    )


def discover_project_name(repo_root: Path) -> str:
    """Infer project name from the repository root directory name."""
    return repo_root.name


def get_xdg_config_home() -> Path:
    """Return $XDG_CONFIG_HOME if set and non-empty, otherwise ~/.config."""
    raw = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return Path.home() / ".config"


def resolve_xdg_root(project: str) -> Path:
    """Return $XDG_CONFIG_HOME/<project>/ (defaults to ~/.config/<project>/)."""
    return get_xdg_config_home() / project


def resolve_profile_root(repo_root: Path, project: str) -> Path:
    """Primary profile root: ~/.config/<project>/site-conf/"""
    return resolve_xdg_root(project) / "site-conf"


def resolve_secrets_root(project: str) -> Path:
    """Primary secrets root: ~/.config/<project>/secrets/"""
    return resolve_xdg_root(project) / "secrets"


def resolve_legacy_profile_root(repo_root: Path) -> Path:
    """Legacy fallback: <repo_root>/site-conf/"""
    return repo_root / "site-conf"


def validate_site_name(site: str) -> str:
    from .security import UserError

    if not site or not re.match(r"^[a-zA-Z0-9_-]+$", site):
        raise UserError(
            f"Invalid site ID {site!r}; use only ASCII letters, digits, '_' or '-'."
        )
    return site


def available_sites(profile_root: Path, legacy_root: Path) -> list[str]:
    sites: dict[str, None] = {}
    for root in (profile_root, legacy_root):
        if not root.is_dir():
            continue
        for candidate in root.iterdir():
            if candidate.is_dir() and not candidate.is_symlink():
                sites.setdefault(candidate.name, None)
    return sorted(sites)


def find_profile(site: str, profile_root: Path, legacy_root: Path) -> Path | None:
    from .security import UserError

    for root in (profile_root, legacy_root):
        candidate = root / site
        if candidate.is_symlink():
            raise UserError(f"Refusing to follow symlinked profile: {candidate}")
        if candidate.is_dir():
            return candidate
    return None


def resolve_site(
    cli_site: str | None, profile_root: Path, legacy_root: Path, allow_create: bool
) -> str:
    from .security import UserError

    if cli_site:
        return validate_site_name(cli_site)

    sites = available_sites(profile_root, legacy_root)
    if not sys.stdin.isatty():
        raise UserError("A site argument is required in a non-interactive environment.")

    if not sites:
        if not allow_create:
            raise UserError("No site profiles found; pass an explicit site name.")
        try:
            return validate_site_name(input("New site profile name: ").strip())
        except (EOFError, KeyboardInterrupt) as error:
            raise UserError("Site selection cancelled.") from error

    print("Select a site profile:", file=sys.stderr)
    for index, site in enumerate(sites, start=1):
        print(f"  {index}) {site}", file=sys.stderr)
    create_idx = len(sites) + 1
    if allow_create:
        print(f"  {create_idx}) [Create new profile]", file=sys.stderr)

    while True:
        try:
            choice = input(
                f"Selection [1-{create_idx if allow_create else len(sites)}]: "
            ).strip()
            selected = int(choice)
            if 1 <= selected <= len(sites):
                return sites[selected - 1]
            if allow_create and selected == create_idx:
                return validate_site_name(input("New site profile name: ").strip())
        except (ValueError, EOFError, KeyboardInterrupt) as error:
            raise UserError("Invalid or cancelled site selection.") from error
        print("[-] Invalid selection; enter a listed number.", file=sys.stderr)
