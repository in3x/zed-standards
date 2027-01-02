"""Backup and restore operations for site profiles and secrets."""

from __future__ import annotations

import os
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .paths import resolve_xdg_root
from .security import UserError, enforce_permissions, ensure_dir, secure_write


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
            for root_name in ("site-conf", "secrets"):
                source_root = temporary / root_name
                if not source_root.exists():
                    continue
                ensure_dir(
                    xdg_root / root_name,
                    0o700 if root_name == "secrets" else 0o755,
                )
                for source in sorted(source_root.rglob("*")):
                    if source.is_dir():
                        ensure_dir(
                            xdg_root / source.relative_to(temporary),
                            0o700 if root_name == "secrets" else 0o755,
                        )
                    if source.is_file():
                        destination = xdg_root / source.relative_to(temporary)
                        ensure_dir(
                            destination.parent,
                            0o700 if root_name == "secrets" else 0o755,
                        )
                        mode = (
                            0o600
                            if root_name == "secrets" or ".bak" in source.name
                            else 0o644
                        )
                        secure_write(destination, source.read_bytes(), mode)
    enforce_permissions(project, profile_root, secrets_root)
    print(f"[+] Restored profiles and secrets to {xdg_root}; permissions enforced.")
