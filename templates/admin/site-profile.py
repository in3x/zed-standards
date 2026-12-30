#!/usr/bin/env python3
"""Universal Site Profile Manager with auto-discovery and XDG support.

Auto-discovers repository root, project name, and templates from the current
working directory. Manages external site profiles and secrets under
~/.config/<project>/ using only the Python standard library (3.11+).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path

# ==============================================================================
# Auto-Discovery: Repository Root & Project Name
# ==============================================================================


def find_repo_root(start: Path | None = None) -> Path:
    """Walk up from start (default: cwd) to find the project root.

    The project root is the first directory containing .git, .jj, or conf/.
    """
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


def discover_template(repo_root: Path, project: str) -> Path:
    """Auto-discover one canonical, non-secret template in conf/.

    Priority:
    1. <project>.conf
    2. <project>.ini
    3. app.ini / app.conf
    4. First non-secrets file in conf/
    """
    conf_dir = repo_root / "conf"
    if not conf_dir.is_dir():
        raise UserError(f"Template directory not found: {conf_dir}")

    candidates = [
        conf_dir / f"{project}.conf",
        conf_dir / f"{project}.ini",
        conf_dir / "app.ini",
        conf_dir / "app.conf",
    ]
    for candidate in candidates:
        if (
            candidate.is_file()
            and not candidate.is_symlink()
            and not is_secret_template(candidate, project)
        ):
            return candidate

    for path in sorted(conf_dir.iterdir()):
        if (
            path.is_file()
            and not path.is_symlink()
            and not is_secret_template(path, project)
        ):
            return path

    raise UserError(f"No suitable template found in {conf_dir}")


# ==============================================================================
# XDG Path Resolution
# ==============================================================================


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


# ==============================================================================
# Security Helpers
# ==============================================================================


class UserError(Exception):
    """An operational error that can be shown without a traceback."""


def mode_of(path: Path) -> int:
    return path.stat().st_mode & 0o777


def ensure_dir(path: Path, mode: int) -> None:
    if path.is_symlink():
        raise UserError(f"Refusing to follow symlinked directory: {path}")
    base_config = get_xdg_config_home()
    if not base_config.exists() and (
        base_config == path or base_config in path.parents
    ):
        base_config.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(base_config, 0o700)
    if base_config in path.parents:
        try:
            rel = path.relative_to(base_config)
            if rel.parts:
                project_dir = base_config / rel.parts[0]
                if not project_dir.exists():
                    project_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
                    os.chmod(project_dir, 0o700)
        except ValueError:
            pass
    path.mkdir(parents=True, exist_ok=True, mode=mode)
    if not path.is_dir():
        raise UserError(f"Not a directory: {path}")
    os.chmod(path, mode)


def secure_write(path: Path, data: bytes, mode: int) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, mode)
    with os.fdopen(descriptor, "wb") as handle:
        os.fchmod(handle.fileno(), mode)
        handle.write(data)
    os.chmod(path, mode)


def atomic_write(path: Path, text: str, mode: int) -> None:
    if path.is_symlink():
        raise UserError(f"Refusing to replace symlinked file: {path}")
    descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            os.fchmod(handle.fileno(), mode)
            handle.write(text)
        os.replace(temporary, path)
        os.chmod(path, mode)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def backup_file(path: Path, external_dir: Path | None = None) -> Path:
    directory = external_dir or path.parent
    descriptor, backup_name = tempfile.mkstemp(
        dir=directory, prefix=f"{path.name}.bak-", suffix=""
    )
    backup = Path(backup_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(path.read_bytes())
        os.chmod(backup, 0o600)
    except BaseException:
        backup.unlink(missing_ok=True)
        raise
    return backup


def validate_site_name(site: str) -> str:
    if not site or not re.match(r"^[a-zA-Z0-9_-]+$", site):
        raise UserError(
            f"Invalid site ID {site!r}; use only ASCII letters, digits, '_' or '-'."
        )
    return site


# ==============================================================================
# Site Resolution
# ==============================================================================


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


# ==============================================================================
# Template Discovery & Profile Initialization
# ==============================================================================


def is_secret_template(path: Path, project: str) -> bool:
    return path.name in {
        "secrets.toml",
        "secrets.toml.example",
        f"{project}-secrets.toml",
    }


def profile_templates(
    repo_root: Path, project: str, template_override: Path | None = None
) -> list[Path]:
    """Return the explicit template or the single auto-discovered template."""
    if template_override is not None:
        template = Path(os.path.abspath(template_override.expanduser()))
        if template.is_symlink() or not template.is_file():
            raise UserError(f"Template is not a regular file: {template}")
        if is_secret_template(template, project):
            raise UserError(
                f"Refusing to use a secrets file as a profile template: {template}"
            )
        return [template]
    return [discover_template(repo_root, project)]


def secret_template_path(repo_root: Path, project: str) -> Path | None:
    conf_dir = repo_root / "conf"
    for name in ("secrets.toml", f"{project}-secrets.toml"):
        candidate = conf_dir / name
        if candidate.is_file() and not candidate.is_symlink():
            return candidate
    return None


def ensure_secret_file(
    site: str,
    secrets_root: Path,
    repo_root: Path,
    project: str,
    secret_file: Path | None = None,
) -> Path:
    xdg_root = resolve_xdg_root(project)
    ensure_dir(xdg_root, 0o700)
    path = secret_file or secrets_root / f"{site}.toml"
    if path.is_symlink():
        raise UserError(f"Refusing to follow symlinked secret file: {path}")
    if path.resolve().is_relative_to(repo_root.resolve()):
        raise UserError(f"Secrets must be stored outside the repository: {path}")
    ensure_dir(path.parent, 0o700)
    if not path.exists():
        template = secret_template_path(repo_root, project)
        data = (
            template.read_bytes()
            if template
            else b"# Add site credentials as TOML key/value pairs.\n"
        )
        secure_write(path, data, 0o600)
        print(f"[+] Initialized external secrets: {path} (0600)")
    elif not path.is_file():
        raise UserError(f"Secret path is not a regular file: {path}")
    os.chmod(path, 0o600)
    return path


def initialize_profile(
    site: str,
    repo_root: Path,
    project: str,
    profile_root: Path,
    secrets_root: Path,
    template_override: Path | None = None,
    secret_file: Path | None = None,
) -> None:
    xdg_root = resolve_xdg_root(project)
    ensure_dir(xdg_root, 0o700)
    ensure_dir(profile_root, 0o755)
    destination = profile_root / site
    ensure_dir(destination, 0o755)
    for template in profile_templates(repo_root, project, template_override):
        target = destination / template.name
        secure_write(target, template.read_bytes(), 0o644)
        print(f"[+] Initialized: {target}")
    ensure_secret_file(site, secrets_root, repo_root, project, secret_file)
    print(f"[+] New site profile {site!r} created outside the repository.")


# ==============================================================================
# Comment-Preserving Merge Engine
# ==============================================================================


def section_of(line: str) -> str | None:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        return stripped
    return None


def key_of(line: str) -> str | None:
    stripped = line.strip()
    if (
        not stripped
        or stripped.startswith(("#", ";"))
        or section_of(line) is not None
        or "=" not in stripped
    ):
        return None
    key = stripped.split("=", 1)[0].strip()
    return key or None


def split_blocks(lines: list[str]) -> list[tuple[str | None, list[str]]]:
    blocks: list[tuple[str | None, list[str]]] = []
    section: str | None = None
    current: list[str] = []
    for line in lines:
        header = section_of(line)
        if header is not None:
            blocks.append((section, current))
            section = header
            current = [line]
        else:
            current.append(line)
    blocks.append((section, current))
    return blocks


def block_keys(
    blocks: list[tuple[str | None, list[str]]],
) -> dict[str | None, set[str]]:
    keys: dict[str | None, set[str]] = {}
    for section, block in blocks:
        keys.setdefault(section, set())
        for line in block:
            key = key_of(line)
            if key is not None:
                keys[section].add(key)
    return keys


def insertion_index(lines: list[str], section: str | None) -> int:
    if section is None:
        return next(
            (index for index, line in enumerate(lines) if section_of(line) is not None),
            len(lines),
        )
    try:
        index = (
            next(
                index for index, line in enumerate(lines) if section_of(line) == section
            )
            + 1
        )
    except StopIteration as error:
        raise UserError(f"Section {section} disappeared during merge.") from error
    while index < len(lines) and section_of(lines[index]) is None:
        index += 1
    return index


def merge_text(template_text: str, site_text: str) -> tuple[str, list[str]]:
    """Add missing TOML/INI keys/sections while preserving all existing site lines."""
    template_blocks = split_blocks(template_text.splitlines())
    site_blocks = split_blocks(site_text.splitlines())
    site_keys = block_keys(site_blocks)
    result = list(site_text.splitlines())
    added: list[str] = []

    for section, block in template_blocks:
        if section not in site_keys:
            continue
        existing_keys = site_keys[section]
        missing: list[tuple[str, str]] = []
        for line in block:
            key = key_of(line)
            if key is not None and key not in existing_keys:
                missing.append((key, line))
                existing_keys.add(key)
        if missing:
            index = insertion_index(result, section)
            for offset, (key, line) in enumerate(missing):
                result.insert(index + offset, line)
                added.append(f"{section or '(root)'}:{key}")

    for section, block in template_blocks:
        if section is None or section in site_keys:
            continue
        if result and result[-1].strip():
            result.append("")
        result.extend(block)
        site_keys[section] = block_keys([(section, block)])[section]
        added.append(f"{section} (section)")

    if not added:
        return site_text, []
    return "\n".join(result) + "\n", added


def reject_repo_local_credentials(profile: Path, repo_root: Path) -> None:
    """Prevent Run N from backing up credentials in a legacy worktree."""
    if not profile.resolve().is_relative_to(repo_root.resolve()):
        return
    for path in profile.rglob("*"):
        if path.is_symlink():
            raise UserError(f"Refusing to follow symlinked profile content: {path}")
        if path.name in {"api-token", "secrets.toml"}:
            raise UserError(
                "Refusing to merge or back up repo-local credentials; run "
                f"site-profile --migrate {profile.name} first."
            )
        if not path.is_file() or path.suffix.lower() not in {
            ".conf",
            ".cfg",
            ".ini",
            ".toml",
        }:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            key = key_of(line)
            if key is not None and is_sensitive(key):
                raise UserError(
                    "Refusing to merge or back up repo-local credentials; run "
                    f"site-profile --migrate {profile.name} first."
                )


def update_profile(
    profile: Path,
    repo_root: Path,
    project: str,
    template_override: Path | None = None,
) -> None:
    reject_repo_local_credentials(profile, repo_root)
    for template in profile_templates(repo_root, project, template_override):
        target = profile / template.name
        if not target.exists():
            secure_write(target, template.read_bytes(), 0o644)
            print(f"[+] Added new upstream file: {target}")
            continue
        if target.is_symlink() or not target.is_file():
            raise UserError(f"Profile target is not a regular file: {target}")
        if template.suffix.lower() not in {".conf", ".cfg", ".ini", ".toml"}:
            continue
        template_text = template.read_text(encoding="utf-8")
        site_text = target.read_text(encoding="utf-8")
        merged, added = merge_text(template_text, site_text)
        if not added:
            print(f"[i] {target} is already up to date.")
            continue
        backup = backup_file(target)
        atomic_write(target, merged, mode_of(target))
        print(
            f"[+] Merged {len(added)} upstream additions into {target} "
            f"(backup: {backup}, 0600)."
        )


# ==============================================================================
# Lifecycle Operations
# ==============================================================================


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


def parse_toml(path: Path) -> None:
    try:
        tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeError) as error:
        raise UserError(f"Invalid TOML in {path}: {error}") from error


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


def toml_string(value: str) -> str:
    escapes = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}
    encoded: list[str] = []
    for character in value:
        if character in escapes:
            encoded.append(escapes[character])
        elif ord(character) < 0x20 or ord(character) == 0x7F:
            encoded.append(f"\\u{ord(character):04X}")
        else:
            encoded.append(character)
    return f'"{"".join(encoded)}"'


SENSITIVE_MARKERS = (
    "password",
    "passwd",
    "token",
    "secret",
    "api_key",
    "apikey",
    "private_key",
)


def is_sensitive(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(marker in normalized for marker in SENSITIVE_MARKERS)


def is_placeholder(line: str) -> bool:
    try:
        values = tomllib.loads(line)
    except tomllib.TOMLDecodeError:
        return False

    def contains_placeholder(value: object) -> bool:
        if isinstance(value, dict):
            return any(contains_placeholder(item) for item in value.values())
        if isinstance(value, list):
            return any(contains_placeholder(item) for item in value)
        if isinstance(value, str):
            upper = value.upper()
            return not value or any(
                marker in upper
                for marker in ("REPLACE_", "CHANGE_ME", "CHANGEME", "TODO")
            )
        return False

    return contains_placeholder(values)


def extract_assignments(
    path: Path, text: str, sensitive_only: bool
) -> list[dict[str, object]]:
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise UserError(f"Cannot migrate invalid TOML from {path}: {error}") from error
    assignments: list[dict[str, object]] = []
    section: str | None = None
    for index, line in enumerate(text.splitlines()):
        header = section_of(line)
        if header is not None:
            section = header
            continue
        key = key_of(line)
        if key is None or (sensitive_only and not is_sensitive(key)):
            continue
        assignments.append(
            {
                "source": path,
                "index": index,
                "section": section,
                "key": key,
                "line": line,
            }
        )
    return assignments


def find_assignment(
    lines: list[str], section: str | None, key: str
) -> tuple[int, str] | None:
    current_section: str | None = None
    for index, line in enumerate(lines):
        header = section_of(line)
        if header is not None:
            current_section = header
            continue
        if current_section == section and key_of(line) == key:
            return index, line
    return None


def assignment_value(line: str) -> object:
    return tomllib.loads(line)


def insert_assignment(lines: list[str], section: str | None, assignment: str) -> None:
    if section is not None and not any(section_of(line) == section for line in lines):
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(section)
    index = insertion_index(lines, section)
    lines.insert(index, assignment)


def upsert_assignments(
    secret_text: str, assignments: list[dict[str, object]]
) -> tuple[str, list[dict[str, object]], list[str]]:
    result = list(secret_text.splitlines())
    migrated: list[dict[str, object]] = []
    conflicts: list[str] = []
    for item in assignments:
        section = item["section"]
        key = item["key"]
        line = str(item["line"])
        assert isinstance(section, (str, type(None)))
        assert isinstance(key, str)
        existing = find_assignment(result, section, key)
        if existing is None:
            insert_assignment(result, section, line)
            migrated.append(item)
            continue
        index, existing_line = existing
        try:
            equivalent = assignment_value(existing_line) == assignment_value(line)
        except tomllib.TOMLDecodeError:
            equivalent = existing_line.strip() == line.strip()
        if equivalent:
            migrated.append(item)
        elif is_placeholder(existing_line):
            result[index] = line
            migrated.append(item)
        else:
            conflicts.append(
                f"{item['source']}: {section or '(root)'}:{key} conflicts with external secrets"
            )
    merged = "\n".join(result) + "\n" if result else secret_text
    return merged, migrated, conflicts


def remove_migrated_lines(
    source: Path,
    items: list[dict[str, object]],
    all_assignments: list[dict[str, object]],
    secrets_root: Path,
) -> None:
    migrated_indexes = {int(str(item["index"])) for item in items}
    source_items = [item for item in all_assignments if item["source"] == source]
    if source.name in {"api-token", "secrets.toml"} and len(items) == len(source_items):
        backup_file(source, secrets_root)
        source.unlink()
        print(f"[+] Removed migrated legacy secret file: {source}")
        return

    backup_file(source, secrets_root)
    lines = source.read_text(encoding="utf-8").splitlines()
    remaining = [
        line for index, line in enumerate(lines) if index not in migrated_indexes
    ]
    atomic_write(source, "\n".join(remaining) + "\n", mode_of(source))
    if len(items) != len(source_items):
        os.chmod(source, 0o600)
    print(f"[+] Removed {len(items)} migrated secret assignments from {source}")


def migrate_secrets(
    site: str,
    profile_root: Path,
    legacy_root: Path,
    secrets_root: Path,
    repo_root: Path,
    project: str,
    secret_file: Path | None = None,
) -> int:
    profile = find_profile(site, profile_root, legacy_root)
    if profile is None:
        print(f"[-] Site profile {site!r} not found.", file=sys.stderr)
        return 1

    external = ensure_secret_file(site, secrets_root, repo_root, project, secret_file)
    original = external.read_text(encoding="utf-8")
    assignments: list[dict[str, object]] = []

    legacy_secret = profile / "secrets.toml"
    if legacy_secret.is_symlink():
        raise UserError(f"Refusing to follow symlinked legacy secrets: {legacy_secret}")
    sources = [legacy_secret] if legacy_secret.is_file() else []
    sources.extend(
        path
        for path in sorted(profile.iterdir())
        if path.is_file()
        and not path.is_symlink()
        and path.suffix.lower() in {".conf", ".toml"}
        and path.name != "secrets.toml"
    )
    for source in sources:
        try:
            extracted = extract_assignments(
                source,
                source.read_text(encoding="utf-8"),
                sensitive_only=source.name != "secrets.toml",
            )
        except UserError as error:
            print(f"[!] {error}; leaving {source} unchanged.", file=sys.stderr)
            continue
        assignments.extend(extracted)

    token_file = profile / "api-token"
    if token_file.is_symlink():
        raise UserError(f"Refusing to follow symlinked legacy token: {token_file}")
    if token_file.is_file():
        token = token_file.read_text(encoding="utf-8").strip()
        if token:
            assignments.append(
                {
                    "source": token_file,
                    "index": 0,
                    "section": None,
                    "key": "api_token",
                    "line": f"api_token = {toml_string(token)}",
                }
            )

    if not assignments:
        print(f"[i] No legacy credentials found for {site!r}; {external} is ready.")
        return 0

    merged, migrated, conflicts = upsert_assignments(original, assignments)
    if merged != original:
        backup_file(external, external.parent)
        atomic_write(external, merged, 0o600)
    os.chmod(external, 0o600)

    for source in dict.fromkeys(item["source"] for item in migrated):
        assert isinstance(source, Path)
        source_items = [item for item in migrated if item["source"] == source]
        remove_migrated_lines(source, source_items, assignments, external.parent)

    for conflict in conflicts:
        print(f"[-] {conflict}", file=sys.stderr)
    if conflicts:
        print("[!] Conflicting source values were left in place and secured as 0600.")
        for item in assignments:
            source = item["source"]
            if isinstance(source, Path) and source.exists():
                os.chmod(source, 0o600)
        return 1
    print(f"[+] Migration complete for {site!r}: {external} (0600)")
    return 0


def enforce_permissions(project: str, profile_root: Path, secrets_root: Path) -> None:
    xdg_root = resolve_xdg_root(project)
    if xdg_root.exists():
        ensure_dir(xdg_root, 0o700)
    for root, directory_mode, file_mode in (
        (secrets_root, 0o700, 0o600),
        (profile_root, 0o755, 0o644),
    ):
        if not root.exists():
            continue
        for path in [root, *sorted(root.rglob("*"))]:
            if path.is_symlink():
                raise UserError(
                    f"Refusing to follow symlink during permission enforcement: {path}"
                )
            if path.is_dir():
                os.chmod(path, directory_mode)
            elif path.is_file():
                mode = (
                    0o600 if root == secrets_root or ".bak" in path.name else file_mode
                )
                os.chmod(path, mode)


def backup_sites(
    output: str | None, project: str, profile_root: Path, secrets_root: Path
) -> None:
    enforce_permissions(project, profile_root, secrets_root)
    if not profile_root.exists() and not secrets_root.exists():
        raise UserError("There are no XDG site profiles or secrets to back up.")
    xdg_root = resolve_xdg_root(project)
    out_dir = Path(output).expanduser() if output else xdg_root / "backups"
    ensure_dir(out_dir, 0o700)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # noqa: UP017
    descriptor, archive_name = tempfile.mkstemp(
        dir=out_dir, prefix=f"{project}-sites-{timestamp}-", suffix=".tar.gz"
    )
    archive_path = Path(archive_name)
    try:
        with os.fdopen(descriptor, "wb") as raw:
            os.fchmod(raw.fileno(), 0o600)
            with tarfile.open(fileobj=raw, mode="w:gz") as archive:
                for root in (profile_root, secrets_root):
                    if root.exists():
                        archive.add(root, arcname=root.name, recursive=True)
        os.chmod(archive_path, 0o600)
    except BaseException:
        archive_path.unlink(missing_ok=True)
        raise
    print(f"[+] Backup created: {archive_path} (0600)")


def validate_archive_members(members: list[tarfile.TarInfo]) -> None:
    seen: set[str] = set()
    for member in members:
        path = Path(member.name)
        if (
            not path.parts
            or path.is_absolute()
            or ".." in path.parts
            or path.parts[0] not in {"site-conf", "secrets"}
        ):
            raise UserError(f"Unsafe or unexpected archive path: {member.name}")
        if member.issym() or member.islnk() or not (member.isdir() or member.isreg()):
            raise UserError(
                f"Archive links and special files are forbidden: {member.name}"
            )
        normalized = str(path)
        if normalized in seen:
            raise UserError(f"Duplicate archive path: {member.name}")
        seen.add(normalized)


def restore_sites(
    archive_path: Path, project: str, profile_root: Path, secrets_root: Path
) -> None:
    archive_path = archive_path.expanduser()
    if archive_path.is_symlink() or not archive_path.is_file():
        raise UserError(f"Backup archive is not a regular file: {archive_path}")
    os.chmod(archive_path, 0o600)
    xdg_root = resolve_xdg_root(project)
    xdg_root.parent.mkdir(parents=True, exist_ok=True)

    with tarfile.open(archive_path, mode="r:*") as archive:
        members = archive.getmembers()
        validate_archive_members(members)
        with tempfile.TemporaryDirectory(
            prefix=".site-profile-restore-", dir=xdg_root.parent
        ) as temporary_name:
            temporary = Path(temporary_name)
            for member in members:
                target = temporary / member.name
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                extracted = archive.extractfile(member)
                if extracted is None:
                    raise UserError(f"Could not read archive member: {member.name}")
                with extracted:
                    secure_write(target, extracted.read(), 0o600)

            ensure_dir(xdg_root, 0o700)
            for root_name, directory_mode in (("site-conf", 0o755), ("secrets", 0o700)):
                source_root = temporary / root_name
                if not source_root.exists():
                    continue
                directories = [source_root, *sorted(source_root.rglob("*"))]
                for source in directories:
                    if source.is_dir():
                        destination = xdg_root / source.relative_to(temporary)
                        ensure_dir(destination, directory_mode)
                for source in directories:
                    if source.is_file():
                        destination = xdg_root / source.relative_to(temporary)
                        mode = (
                            0o600
                            if root_name == "secrets" or ".bak" in source.name
                            else 0o644
                        )
                        secure_write(destination, source.read_bytes(), mode)
    enforce_permissions(project, profile_root, secrets_root)
    print(f"[+] Restored profiles and secrets to {xdg_root}; permissions enforced.")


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
        print(f"  Active Profile   : {profile_root / site} [not created]")
    print(f"  Secrets File     : {secret}")
    if secret.is_file():
        print(
            f"                     [exists, {secret.stat().st_size} bytes, chmod {mode_of(secret):04o}]"
        )
    else:
        print("                     [not created yet]")
    print(f"  Legacy Fallback  : {legacy_root / site}")
    print("=" * 60)


def list_sites(profile_root: Path, legacy_root: Path) -> None:
    sites = available_sites(profile_root, legacy_root)
    if not sites:
        print("[i] No site profiles found.")
        return
    print("Site profiles:")
    for site in sites:
        locations = []
        if (profile_root / site).is_dir():
            locations.append("XDG")
        if (legacy_root / site).is_dir():
            locations.append("legacy")
        print(f"  - {site} ({', '.join(locations)})")


# ==============================================================================
# CLI Entry Point
# ==============================================================================


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Manage site profiles under ~/.config/<project>/ with auto-discovery "
            "and a legacy repo-local fallback."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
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
        nargs="?",
        const="",
        metavar="SITE",
        help="Edit external secrets in $EDITOR",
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
        type=Path,
        metavar="FILE",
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
        args = build_parser().parse_args()
        repo_root = find_repo_root()
        project = discover_project_name(repo_root)
        profile_root = resolve_profile_root(repo_root, project)
        legacy_root = resolve_legacy_profile_root(repo_root)
        secrets_root = resolve_secrets_root(project)
        secret_file: Path | None = None

        # Allow explicit overrides without resolving away a final symlink.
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

        # Default: Run 1 (init) or Run N (merge)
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

    except (
        UserError,
        OSError,
        UnicodeError,
        subprocess.CalledProcessError,
        tarfile.TarError,
        tomllib.TOMLDecodeError,
    ) as error:
        print(f"[-] Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
