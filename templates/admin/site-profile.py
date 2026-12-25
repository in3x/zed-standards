#!/usr/bin/env python3
"""Manage external XDG site profiles and secrets using only the stdlib."""

import argparse
import os
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if REPO_ROOT.name == "templates":
    # Also allow this reference template to run directly from templates/admin/.
    REPO_ROOT = REPO_ROOT.parent
PROJECT = REPO_ROOT.name
TEMPLATE_ROOT = REPO_ROOT / "conf"
LOCAL_PROFILE_ROOT = REPO_ROOT / "site-conf"
XDG_ROOT = Path.home() / ".config" / PROJECT
XDG_PROFILE_ROOT = XDG_ROOT / "site-conf"
SECRETS_ROOT = XDG_ROOT / "secrets"
SECRET_TEMPLATE = TEMPLATE_ROOT / "secrets.toml"
TEXT_SUFFIXES = {".conf", ".cfg", ".ini", ".toml"}
TOML_SUFFIXES = {".conf", ".toml"}
SITE_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
SENSITIVE_MARKERS = (
    "password",
    "passwd",
    "token",
    "secret",
    "api_key",
    "apikey",
    "private_key",
)


class UserError(Exception):
    """An operational error that can be shown without a traceback."""


def mode_of(path: Path) -> int:
    return path.stat().st_mode & 0o777


def ensure_external_path(path: Path, description: str) -> None:
    resolved = path.expanduser().resolve()
    if resolved.is_relative_to(REPO_ROOT.resolve()):
        raise UserError(f"{description} must be outside the repository: {path}")


def ensure_dir(path: Path, mode: int) -> None:
    if path.is_symlink():
        raise UserError(f"Refusing to follow symlinked directory: {path}")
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
    if external_dir is not None:
        ensure_external_path(external_dir, "Secret backup directory")
        if external_dir == SECRETS_ROOT:
            ensure_dir(XDG_ROOT, 0o700)
        ensure_dir(external_dir, 0o700)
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
    if not site or any(character not in SITE_CHARS for character in site):
        raise UserError(
            f"Invalid site ID {site!r}; use only ASCII letters, digits, '_' or '-'."
        )
    return site


def profile_roots(explicit_root: Path | None) -> list[Path]:
    roots = [explicit_root.expanduser()] if explicit_root else []
    roots.extend((XDG_PROFILE_ROOT, LOCAL_PROFILE_ROOT))
    return list(dict.fromkeys(roots))


def find_profile(
    site: str, explicit_root: Path | None, required: bool = True
) -> Path | None:
    for root in profile_roots(explicit_root):
        if root.is_symlink():
            raise UserError(f"Refusing to follow symlinked profile root: {root}")
        candidate = root / site
        if candidate.is_symlink():
            raise UserError(f"Refusing to follow symlinked profile: {candidate}")
        if candidate.is_dir():
            return candidate
    if required:
        raise UserError(f"Site profile {site!r} was not found in any profile root.")
    return None


def available_sites(explicit_root: Path | None) -> list[str]:
    sites: dict[str, None] = {}
    for root in profile_roots(explicit_root):
        if root.is_symlink():
            raise UserError(f"Refusing to follow symlinked profile root: {root}")
        if not root.is_dir():
            continue
        for candidate in root.iterdir():
            if candidate.is_symlink():
                raise UserError(f"Refusing to follow symlinked profile: {candidate}")
            if candidate.is_dir():
                sites.setdefault(candidate.name, None)
    return sorted(sites)


def resolve_site(
    cli_site: str | None, explicit_root: Path | None, allow_create: bool
) -> str:
    if cli_site:
        return validate_site_name(cli_site)

    sites = available_sites(explicit_root)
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
    while True:
        try:
            choice = input(f"Selection [1-{len(sites)}]: ").strip()
            selected = int(choice)
            if 1 <= selected <= len(sites):
                return sites[selected - 1]
        except (ValueError, EOFError, KeyboardInterrupt) as error:
            raise UserError("Invalid or cancelled site selection.") from error
        print("[-] Invalid selection; enter a listed number.", file=sys.stderr)


def is_secret_template(path: Path) -> bool:
    return path.name in {
        "secrets.toml",
        "secrets.toml.example",
        f"{PROJECT}-secrets.toml",
    }


def profile_templates() -> list[Path]:
    if TEMPLATE_ROOT.is_symlink():
        raise UserError(
            f"Refusing to follow symlinked template directory: {TEMPLATE_ROOT}"
        )
    if not TEMPLATE_ROOT.is_dir():
        raise UserError(f"Upstream template directory not found: {TEMPLATE_ROOT}")
    templates = [
        path
        for path in sorted(TEMPLATE_ROOT.iterdir())
        if path.is_file() and not path.is_symlink() and not is_secret_template(path)
    ]
    if not templates:
        raise UserError(f"No non-secret templates found in {TEMPLATE_ROOT}")
    return templates


def secret_path(site: str, explicit_file: Path | None) -> Path:
    path = (
        explicit_file.expanduser() if explicit_file else SECRETS_ROOT / f"{site}.toml"
    )
    ensure_external_path(path, "Secret file")
    return path


def ensure_secret_parent(path: Path) -> None:
    if path.parent == SECRETS_ROOT:
        ensure_dir(XDG_ROOT, 0o700)
    ensure_dir(path.parent, 0o700)


def ensure_secret_file(site: str, explicit_file: Path | None) -> Path:
    path = secret_path(site, explicit_file)
    ensure_secret_parent(path)
    if path.is_symlink():
        raise UserError(f"Refusing to follow symlinked secret file: {path}")
    if not path.exists():
        data = (
            SECRET_TEMPLATE.read_bytes()
            if SECRET_TEMPLATE.is_file()
            else b"# Add site credentials as TOML key/value pairs.\n"
        )
        secure_write(path, data, 0o600)
        print(f"[+] Initialized external secrets: {path} (0600)")
    elif not path.is_file():
        raise UserError(f"Secret path is not a regular file: {path}")
    os.chmod(path, 0o600)
    return path


def initialize_profile(
    site: str, explicit_root: Path | None, explicit_secret: Path | None
) -> None:
    root = explicit_root.expanduser() if explicit_root else XDG_PROFILE_ROOT
    ensure_external_path(root, "New profile root")
    if not explicit_root:
        ensure_dir(XDG_ROOT, 0o700)
    destination = root / site
    ensure_dir(destination, 0o755)
    for template in profile_templates():
        target = destination / template.name
        secure_write(target, template.read_bytes(), 0o644)
        print(f"[+] Initialized: {target}")
    ensure_secret_file(site, explicit_secret)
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
    """Add missing TOML keys/sections while preserving all existing site lines."""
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


def update_profile(profile: Path) -> None:
    for template in profile_templates():
        target = profile / template.name
        if not target.exists():
            secure_write(target, template.read_bytes(), 0o644)
            print(f"[+] Added new upstream file: {target}")
            continue
        if target.is_symlink() or not target.is_file():
            raise UserError(f"Profile target is not a regular file: {target}")
        if template.suffix.lower() not in TEXT_SUFFIXES:
            continue
        template_text = template.read_text(encoding="utf-8")
        site_text = target.read_text(encoding="utf-8")
        reject_repo_secret_backup(target, site_text)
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


def reject_repo_secret_backup(target: Path, site_text: str) -> None:
    if not target.resolve().is_relative_to(REPO_ROOT.resolve()):
        return
    for line in site_text.splitlines():
        key = key_of(line)
        if key is not None and is_sensitive(key) and not is_placeholder(line):
            raise UserError(
                f"Refusing to back up repo-local credentials in {target}; "
                f"run --migrate {target.parent.name} first."
            )


def edit_secrets(site: str, explicit_file: Path | None) -> None:
    path = ensure_secret_file(site, explicit_file)
    editor = os.environ.get("EDITOR") or "nano"
    print(f"[*] Editing external secrets: {path}")
    try:
        subprocess.run([editor, str(path)], check=True)
    finally:
        if path.is_symlink():
            raise UserError(f"Editor replaced the secret with a symlink: {path}")
        if path.exists():
            ensure_secret_parent(path)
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
    site: str, explicit_root: Path | None, explicit_file: Path | None
) -> int:
    profile = find_profile(site, explicit_root)
    assert profile is not None
    errors: list[str] = []

    for path in [profile, *sorted(profile.rglob("*"))]:
        if path.is_symlink():
            errors.append(f"Symlink is forbidden: {path}")
            continue
        if path.is_file():
            if path.suffix.lower() in TOML_SUFFIXES and path.name != "secrets.toml":
                try:
                    parse_toml(path)
                except UserError as error:
                    errors.append(str(error))
            if ".bak" in path.name and mode_of(path) != 0o600:
                errors.append(
                    f"Backup must be 0600: {path} (found {mode_of(path):04o})"
                )

    if explicit_file:
        candidates = [secret_path(site, explicit_file)]
    else:
        candidates = [
            SECRETS_ROOT / f"{site}.toml",
            profile / "secrets.toml",
            profile / "api-token",
        ]
    selected = next((path for path in candidates if path.is_file()), None)
    if selected is None:
        errors.append(f"No secrets file found for {site!r}.")
    else:
        expected = secret_path(site, explicit_file)
        if selected != expected:
            errors.append(
                f"Legacy repo-local credential requires migration: {selected}"
            )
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
            if selected.parent == SECRETS_ROOT and mode_of(XDG_ROOT) != 0o700:
                errors.append(
                    f"XDG project directory must be 0700: {XDG_ROOT} "
                    f"(found {mode_of(XDG_ROOT):04o})"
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


def is_sensitive(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(marker in normalized for marker in SENSITIVE_MARKERS)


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


def is_placeholder(line: str) -> bool:
    try:
        values = assignment_value(line)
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
) -> None:
    migrated_indexes = {int(item["index"]) for item in items}
    source_items = [item for item in all_assignments if item["source"] == source]
    if source.name in {"api-token", "secrets.toml"} and len(items) == len(source_items):
        backup_file(source, SECRETS_ROOT)
        source.unlink()
        print(f"[+] Removed migrated legacy secret file: {source}")
        return

    backup_file(source, SECRETS_ROOT)
    lines = source.read_text(encoding="utf-8").splitlines()
    remaining = [
        line for index, line in enumerate(lines) if index not in migrated_indexes
    ]
    atomic_write(source, "\n".join(remaining) + "\n", mode_of(source))
    if len(items) != len(source_items):
        os.chmod(source, 0o600)
    print(f"[+] Removed {len(items)} migrated secret assignments from {source}")


def migrate_secrets(
    site: str, explicit_root: Path | None, explicit_file: Path | None
) -> int:
    profile = find_profile(site, explicit_root)
    assert profile is not None
    external = ensure_secret_file(site, explicit_file)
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
        and path.suffix.lower() in TOML_SUFFIXES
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
        backup_file(external, SECRETS_ROOT)
        atomic_write(external, merged, 0o600)
    ensure_secret_parent(external)
    os.chmod(external, 0o600)

    for source in dict.fromkeys(item["source"] for item in migrated):
        assert isinstance(source, Path)
        source_items = [item for item in migrated if item["source"] == source]
        remove_migrated_lines(source, source_items, assignments)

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


def enforce_permissions() -> None:
    if XDG_ROOT.exists():
        ensure_dir(XDG_ROOT, 0o700)
    for root, directory_mode, file_mode in (
        (SECRETS_ROOT, 0o700, 0o600),
        (XDG_PROFILE_ROOT, 0o755, 0o644),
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
                    0o600 if root == SECRETS_ROOT or ".bak" in path.name else file_mode
                )
                os.chmod(path, mode)


def backup_sites(output: str | None) -> None:
    enforce_permissions()
    if not XDG_PROFILE_ROOT.exists() and not SECRETS_ROOT.exists():
        raise UserError("There are no XDG site profiles or secrets to back up.")
    out_dir = Path(output).expanduser() if output else XDG_ROOT / "backups"
    ensure_external_path(out_dir, "Backup directory")
    ensure_dir(out_dir, 0o700)
    descriptor, archive_name = tempfile.mkstemp(
        dir=out_dir, prefix=f"{PROJECT}-sites-", suffix=".tar.gz"
    )
    archive_path = Path(archive_name)
    try:
        with os.fdopen(descriptor, "wb") as raw:
            os.fchmod(raw.fileno(), 0o600)
            with tarfile.open(fileobj=raw, mode="w:gz") as archive:
                for root in (XDG_PROFILE_ROOT, SECRETS_ROOT):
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


def restore_sites(archive_path: Path) -> None:
    archive_path = archive_path.expanduser()
    ensure_external_path(archive_path, "Backup archive")
    if archive_path.is_symlink() or not archive_path.is_file():
        raise UserError(f"Backup archive is not a regular file: {archive_path}")
    os.chmod(archive_path, 0o600)
    XDG_ROOT.parent.mkdir(parents=True, exist_ok=True)

    with tarfile.open(archive_path, mode="r:*") as archive:
        members = archive.getmembers()
        validate_archive_members(members)
        with tempfile.TemporaryDirectory(
            prefix=".site-profile-restore-", dir=XDG_ROOT.parent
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

            ensure_dir(XDG_ROOT, 0o700)
            for root_name, directory_mode in (("site-conf", 0o755), ("secrets", 0o700)):
                source_root = temporary / root_name
                if not source_root.exists():
                    continue
                directories = [source_root, *sorted(source_root.rglob("*"))]
                for source in directories:
                    if source.is_dir():
                        destination = XDG_ROOT / source.relative_to(temporary)
                        ensure_dir(destination, directory_mode)
                for source in directories:
                    if source.is_file():
                        destination = XDG_ROOT / source.relative_to(temporary)
                        mode = (
                            0o600
                            if root_name == "secrets" or ".bak" in source.name
                            else 0o644
                        )
                        secure_write(destination, source.read_bytes(), mode)
    enforce_permissions()
    print(f"[+] Restored profiles and secrets to {XDG_ROOT}; permissions enforced.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            f"Manage {PROJECT} profiles under ~/.config/{PROJECT}/ with a "
            "read-only repo-local legacy fallback."
        )
    )
    parser.add_argument(
        "site", nargs="?", help="Site ID for initialization or Run N merge"
    )
    parser.add_argument(
        "--site-conf-dir",
        type=Path,
        help="Explicit profile root containing <site>/ directories (highest precedence)",
    )
    parser.add_argument(
        "--secrets-file",
        type=Path,
        help="Explicit external secrets file (distinct from the --secrets editor action)",
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--secrets", nargs="?", const="", metavar="SITE", help="Edit external secrets"
    )
    actions.add_argument(
        "--validate", nargs="?", const="", metavar="SITE", help="Validate a site"
    )
    actions.add_argument(
        "--migrate", nargs="?", const="", metavar="SITE", help="Migrate legacy secrets"
    )
    actions.add_argument(
        "--backup",
        nargs="?",
        const="",
        metavar="OUT_DIR",
        help="Back up XDG profiles and secrets to a 0600 tar.gz archive",
    )
    actions.add_argument(
        "--restore", type=Path, metavar="FILE", help="Restore a backup tar.gz archive"
    )
    return parser


def selected_action_site(
    args: argparse.Namespace, action_value: str | None
) -> str | None:
    if action_value and args.site and action_value != args.site:
        raise UserError("Conflicting positional and action-specific site arguments.")
    return action_value or args.site


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.restore is not None:
            restore_sites(args.restore)
            return 0
        if args.backup is not None:
            backup_sites(args.backup or None)
            return 0

        for action in ("secrets", "validate", "migrate"):
            action_value = getattr(args, action)
            if action_value is None:
                continue
            site = resolve_site(
                selected_action_site(args, action_value), args.site_conf_dir, False
            )
            if action == "secrets":
                edit_secrets(site, args.secrets_file)
                return 0
            if action == "validate":
                return validate_profile(site, args.site_conf_dir, args.secrets_file)
            return migrate_secrets(site, args.site_conf_dir, args.secrets_file)

        site = resolve_site(args.site, args.site_conf_dir, True)
        profile = find_profile(site, args.site_conf_dir, required=False)
        if profile is None:
            initialize_profile(site, args.site_conf_dir, args.secrets_file)
        else:
            update_profile(profile)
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
