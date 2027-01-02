"""Comment-preserving INI/TOML merge engine and profile initialization."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from .paths import find_profile, resolve_site, resolve_xdg_root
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
    if not stripped or not stripped.startswith("["):
        return None
    match = re.match(r"^(\[\[?[a-zA-Z0-9_.\s-]+\]\]?)(\s*(?:[#;].*)?)?$", stripped)
    if match:
        return match.group(1).strip()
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


def count_balance(text: str, in_multiline: str | None = None) -> tuple[int, str | None]:
    i = 0
    n = len(text)
    depth = 0
    active = in_multiline
    while i < n:
        if active:
            if text[i : i + 3] == active:
                active = None
                i += 3
            else:
                if text[i] == "\\" and active == '"""':
                    i += 2
                else:
                    i += 1
            continue
        if text[i : i + 3] in ('"""', "'''"):
            active = text[i : i + 3]
            i += 3
            continue
        if text[i] == '"':
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    i += 2
                else:
                    i += 1
            if i < n and text[i] == '"':
                i += 1
            continue
        if text[i] == "'":
            i += 1
            while i < n and text[i] != "'":
                i += 1
            if i < n and text[i] == "'":
                i += 1
            continue
        if text[i] in ("#", ";"):
            break
        if text[i] in ("[", "{", "("):
            depth += 1
        elif text[i] in ("]", "}", ")"):
            depth -= 1
        i += 1
    return depth, active


def split_trailing_blanks(lines: list[str]) -> tuple[list[str], list[str]]:
    i = len(lines)
    while i > 0 and not lines[i - 1].strip():
        i -= 1
    return lines[:i], lines[i:]


def parse_site_blocks(
    lines: list[str],
) -> dict[str | None, dict[str, dict[str, object]]]:
    blocks = split_blocks(lines)
    site_data: dict[str | None, dict[str, dict[str, object]]] = {}
    for sec, block_lines in blocks:
        entries: dict[str, dict[str, object]] = {}
        pending_comments: list[str] = []
        is_removed = False
        idx = 0
        n = len(block_lines)
        while idx < n:
            line = block_lines[idx]
            stripped = line.strip()
            if re.match(r"^### removed(?:\s*\[.*\])?$", stripped):
                is_removed = True
                idx += 1
                continue
            k = key_of(line)
            if k is None:
                if stripped.startswith(("#", ";")):
                    pending_comments.append(line)
                elif not stripped:
                    pending_comments = []
                idx += 1
                continue
            rhs = line.split("=", 1)[1]
            depth, active = count_balance(rhs)
            key_lines = [line]
            while (depth > 0 or active is not None) and idx + 1 < n:
                idx += 1
                next_line = block_lines[idx]
                key_lines.append(next_line)
                d, active = count_balance(next_line, active)
                depth += d
            entries[k] = {
                "lines": key_lines,
                "is_removed": is_removed,
                "comments": pending_comments,
            }
            pending_comments = []
            is_removed = False
            idx += 1
        site_data[sec] = entries
    return site_data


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


def extract_schema_version(text: str) -> str | None:
    """Extract schema_version from TOML/INI text (e.g. '1.4' or 2)."""
    match = re.search(
        r'^\s*schema_version\s*=\s*["\']?([0-9]+(?:\.[0-9]+)?)["\']?',
        text,
        re.MULTILINE,
    )
    if match:
        return match.group(1)
    return None


def check_schema_compatibility(
    site_schema: str | None,
    template_schema: str | None,
    target_name: str,
) -> None:
    """Warn operator on breaking major schema migrations."""
    if not site_schema or not template_schema:
        return
    try:
        site_major = int(site_schema.split(".")[0])
        tpl_major = int(template_schema.split(".")[0])
        if site_major < tpl_major:
            print(
                f"[!] Warning: Major schema jump detected for {target_name} "
                f"({site_schema} -> {template_schema}). "
                "Breaking structural changes may require manual review.",
                file=sys.stderr,
            )
    except ValueError:
        pass


def merge_template_with_authoritative_site(
    template_text: str, site_text: str
) -> tuple[str, list[str]]:
    """Merge template structure with authoritative site data, marking removed keys."""
    template_lines = template_text.splitlines()
    template_blocks = split_blocks(template_lines)
    site_data = parse_site_blocks(site_text.splitlines())

    tpl_schema = extract_schema_version(template_text)
    site_schema = extract_schema_version(site_text)
    removal_tag = f"### removed [schema {tpl_schema}]" if tpl_schema else "### removed"

    result_lines: list[str] = []
    actions: list[str] = []

    emitted_site_keys: dict[str | None, set[str]] = {sec: set() for sec in site_data}
    template_sections = {sec for sec, _ in template_blocks if sec is not None}

    for sec, block_lines in template_blocks:
        content_lines, trailing_blanks = split_trailing_blanks(block_lines)
        site_entries = site_data.get(sec, {})
        idx = 0
        n = len(content_lines)
        sec_label = sec or "(root)"
        recent_comments: list[str] = []

        while idx < n:
            line = content_lines[idx]
            k = key_of(line)
            if k is None:
                stripped = line.strip()
                if stripped.startswith(("#", ";")):
                    recent_comments.append(line)
                elif not stripped:
                    recent_comments = []
                result_lines.append(line)
                idx += 1
                continue

            rhs = line.split("=", 1)[1]
            depth, active = count_balance(rhs)
            tpl_key_lines = [line]
            while (depth > 0 or active is not None) and idx + 1 < n:
                idx += 1
                next_line = content_lines[idx]
                tpl_key_lines.append(next_line)
                d, active = count_balance(next_line, active)
                depth += d
            idx += 1

            if k == "schema_version" and tpl_schema:
                # Upstream template schema version defines the schema of the merged result
                result_lines.extend(tpl_key_lines)
                emitted_site_keys[sec].add(k)
                if site_schema != tpl_schema:
                    actions.append(f"advanced schema_version to {tpl_schema}")
            elif k in site_entries:
                site_item = site_entries[k]
                site_lines = [str(item_line) for item_line in site_item["lines"]]  # type: ignore[union-attr]
                site_comments = [str(c) for c in site_item["comments"]]  # type: ignore[union-attr]
                custom_comments = [c for c in site_comments if c not in recent_comments]
                if custom_comments:
                    result_lines.extend(custom_comments)

                indent_match = re.match(r"^\s*", tpl_key_lines[0])
                indent = indent_match.group(0) if indent_match else ""
                if indent and not site_lines[0].startswith(indent):
                    site_lines[0] = indent + site_lines[0].lstrip()
                result_lines.extend(site_lines)
                emitted_site_keys[sec].add(k)
                if site_lines != tpl_key_lines:
                    actions.append(f"updated {sec_label}.{k}")
            else:
                result_lines.extend(tpl_key_lines)
                actions.append(f"added new {sec_label}.{k} from template")
            recent_comments = []

        for k, item in site_entries.items():
            if k not in emitted_site_keys.get(sec, set()):
                item_comments = [str(c) for c in item["comments"]]  # type: ignore[union-attr]
                item_lines = [str(item_line) for item_line in item["lines"]]  # type: ignore[union-attr]
                if item_comments:
                    result_lines.extend(item_comments)
                result_lines.append(removal_tag)
                result_lines.extend(item_lines)
                emitted_site_keys[sec].add(k)
                actions.append(f"marked removed {sec_label}.{k}")

        result_lines.extend(trailing_blanks)

    for sec, site_entries in site_data.items():
        if sec is not None and sec not in template_sections:
            if result_lines and result_lines[-1].strip():
                result_lines.append("")
            result_lines.append(removal_tag)
            result_lines.append(sec)
            for k, item in site_entries.items():
                if k not in emitted_site_keys.get(sec, set()):
                    item_comments = [str(c) for c in item["comments"]]  # type: ignore[union-attr]
                    item_lines = [str(item_line) for item_line in item["lines"]]  # type: ignore[union-attr]
                    if item_comments:
                        result_lines.extend(item_comments)
                    result_lines.extend(item_lines)
                    emitted_site_keys[sec].add(k)
            actions.append(f"marked removed section {sec}")

    merged_output = "\n".join(result_lines) + "\n"
    return merged_output, actions


def merge_text(template_text: str, site_text: str) -> tuple[str, list[str]]:
    """Merge template structure with authoritative site data, marking removed keys."""
    return merge_template_with_authoritative_site(template_text, site_text)


def infer_site_name(
    skeletal_path: Path, skeletal_text: str, project: str
) -> str | None:
    match = re.search(
        r'^\s*name\s*=\s*["\']([a-zA-Z0-9_-]+)["\']', skeletal_text, re.MULTILINE
    )
    if match:
        return match.group(1)
    stem = skeletal_path.stem
    generic_stems = {
        "config",
        "conf",
        "template",
        "skeletal",
        "site",
        "settings",
        "demo",
        "test",
        "app",
        project,
    }
    if stem not in generic_stems and re.match(r"^[a-zA-Z0-9_-]+$", stem):
        return stem
    return None


def merge_skeletal_profile(
    skeletal_path: Path,
    site_arg: str | None,
    repo_root: Path,
    project: str,
    profile_root: Path,
    legacy_root: Path,
    secrets_root: Path,
    template_override: Path | None = None,
    output_override: Path | None = None,
    secret_file: Path | None = None,
    is_secret: bool = False,
) -> None:
    skeletal = Path(os.path.abspath(skeletal_path.expanduser()))
    if not skeletal.is_file() or skeletal.is_symlink():
        raise UserError(
            f"Skeletal configuration file is not a regular file: {skeletal}"
        )

    skeletal_text = skeletal.read_text(encoding="utf-8")
    template: Path | None = None

    if is_secret:
        if template_override is not None:
            tpl = Path(os.path.abspath(template_override.expanduser()))
            if not tpl.is_file() or tpl.is_symlink():
                raise UserError(f"Secret template is not a regular file: {tpl}")
            template_text = tpl.read_text(encoding="utf-8")
        else:
            tpl_path = secret_template_path(repo_root, project)
            template_text = (
                tpl_path.read_text(encoding="utf-8")
                if tpl_path
                else "# Site credentials as TOML key/value pairs.\n"
            )
    else:
        templates = profile_templates(repo_root, project, template_override)
        template = templates[0]
        template_text = template.read_text(encoding="utf-8")

    if output_override is not None:
        if str(output_override) == "-":
            merged, _ = merge_template_with_authoritative_site(
                template_text, skeletal_text
            )
            sys.stdout.write(merged)
            return
        out_path = Path(os.path.abspath(output_override.expanduser()))
        ensure_dir(out_path.parent, 0o700 if is_secret else 0o755)
        merged, actions = merge_template_with_authoritative_site(
            template_text, skeletal_text
        )
        if out_path.exists():
            backup_file(out_path)
        atomic_write(out_path, merged, 0o600 if is_secret else 0o644)
        print(
            f"[+] Written merged {'secrets' if is_secret else 'configuration'} to {out_path} ({len(actions)} actions)."
        )
        return

    candidate = site_arg or infer_site_name(skeletal, skeletal_text, project)
    site = resolve_site(candidate, profile_root, legacy_root, True)

    xdg_root = resolve_xdg_root(project)
    ensure_dir(xdg_root, 0o700)

    if is_secret:
        target = secret_file or (secrets_root / f"{site}.toml")
        if target.is_symlink():
            raise UserError(f"Refusing to follow symlinked secret file: {target}")
        if target.resolve().is_relative_to(repo_root.resolve()):
            raise UserError(f"Secrets must be stored outside the repository: {target}")
        ensure_dir(target.parent, 0o700)
        if target.is_file():
            existing_secret_text = target.read_text(encoding="utf-8")
            base_merged, _ = merge_template_with_authoritative_site(
                template_text, existing_secret_text
            )
            merged, actions = merge_template_with_authoritative_site(
                base_merged, skeletal_text
            )
            backup = backup_file(target)
            atomic_write(target, merged, 0o600)
            print(
                f"[+] Merged skeletal secrets {skeletal.name} into {target} "
                f"(backup: {backup}, 0600)."
            )
        else:
            merged, actions = merge_template_with_authoritative_site(
                template_text, skeletal_text
            )
            secure_write(target, merged.encode("utf-8"), 0o600)
            print(
                f"[+] Initialized external secrets with skeletal data: {target} (0600)"
            )
        return

    assert template is not None
    profile = find_profile(site, profile_root, legacy_root)
    if profile is not None:
        target = profile / template.name
        if target.is_file():
            existing_site_text = target.read_text(encoding="utf-8")
            site_schema = extract_schema_version(existing_site_text)
            tpl_schema = extract_schema_version(template_text)
            check_schema_compatibility(site_schema, tpl_schema, target.name)
            base_merged, _ = merge_template_with_authoritative_site(
                template_text, existing_site_text
            )
            merged, actions = merge_template_with_authoritative_site(
                base_merged, skeletal_text
            )
            backup = backup_file(target)
            atomic_write(target, merged, mode_of(target))
            print(
                f"[+] Merged skeletal config {skeletal.name} into {target} "
                f"(backup: {backup}, 0600)."
            )
        else:
            merged, actions = merge_template_with_authoritative_site(
                template_text, skeletal_text
            )
            secure_write(target, merged.encode("utf-8"), 0o644)
            print(f"[+] Created {target} from skeletal config {skeletal.name}.")
    else:
        ensure_dir(profile_root, 0o755)
        destination = profile_root / site
        ensure_dir(destination, 0o755)
        target = destination / template.name
        merged, actions = merge_template_with_authoritative_site(
            template_text, skeletal_text
        )
        secure_write(target, merged.encode("utf-8"), 0o644)
        ensure_secret_file(site, secrets_root, repo_root, project, secret_file)
        print(
            f"[+] Initialized new site profile {site!r} with merged skeletal config: {target}"
        )
        print(f"[+] New site profile {site!r} created outside the repository.")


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
        site_schema = extract_schema_version(site_text)
        tpl_schema = extract_schema_version(template_text)
        check_schema_compatibility(site_schema, tpl_schema, target.name)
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
