"""Filesystem security and defensive permission primitives for dev_bootstrap."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from .paths import get_xdg_config_home


class UserError(Exception):
    """An operational error that can be shown without a traceback."""


def mode_of(path: Path) -> int:
    """Return the octal permission bits of a path (e.g. 0o755, 0o600)."""
    return path.stat().st_mode & 0o777


def ensure_dir(path: Path, mode: int) -> None:
    """Ensure directory exists with exact permissions, refusing symlinks.

    Self-heals missing XDG base configuration directories (~/.config or
    $XDG_CONFIG_HOME) with strict 0700 permissions.
    """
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
    """Write data to path with strict O_NOFOLLOW and explicit file mode."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, mode)
    with os.fdopen(descriptor, "wb") as handle:
        os.fchmod(handle.fileno(), mode)
        handle.write(data)
    os.chmod(path, mode)


def atomic_write(path: Path, text: str, mode: int) -> None:
    """Write text via a hidden temporary file and atomic os.replace."""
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
    """Create a 0600 backup copy of path in external_dir or path.parent."""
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


def enforce_permissions(project: str, profile_root: Path, secrets_root: Path) -> None:
    """Enforce standard 0700/0600 permissions on secrets and 0755/0644 on profiles."""
    from .paths import resolve_xdg_root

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
