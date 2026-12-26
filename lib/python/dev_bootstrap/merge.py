"""Comment-preserving INI/TOML merge engine and profile initialization."""

from __future__ import annotations

import os
from pathlib import Path

from .paths import resolve_xdg_root
from .security import (
    UserError,
    atomic_write,
    backup_file,
    ensure_dir,
    mode_of,
    secure_write,
)


def is_secret_template(path: Path, project: str) -> bool:
    return path.name in {
        "secrets.toml",
        "secrets.toml.example",
        f"{project}-secrets.toml",
    }


def discover_template(repo_root: Path, project: str) -> Path:
    """Auto-discover one canonical, non-secret template in conf/."""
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
    from .migration import is_sensitive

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
