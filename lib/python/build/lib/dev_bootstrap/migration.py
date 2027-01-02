"""Legacy credential scanner, extraction, and migration engine."""

from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path

from .merge import ensure_secret_file, insertion_index, key_of, section_of
from .paths import find_profile
from .security import UserError, atomic_write, backup_file, mode_of

SENSITIVE_MARKERS = (
    "password",
    "passwd",
    "token",
    "secret",
    "api_key",
    "apikey",
    "private_key",
)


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
