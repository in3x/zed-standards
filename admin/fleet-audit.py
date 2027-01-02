#!/usr/bin/env python3
"""Read-only audit of project compliance with the bag-of-parts / bag-of-skills standards."""

import argparse
import os
import stat
import sys
from pathlib import Path

STANDARDS_ROOT = Path(__file__).resolve().parent.parent
EXPECTED_SKILLS = (STANDARDS_ROOT.parent / "bag-of-skills" / "skills").resolve()
SKIP_PROJECTS = {"zed-standards", "bag-of-parts", "bag-of-skills"}
VCS_DIRS = {".git", ".jj"}
WALK_SKIP_DIRS = {
    ".agents",
    ".git",
    ".jj",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "node_modules",
    "venv",
}
CONFIG_SUFFIXES = {".cfg", ".conf", ".env", ".ini", ".json", ".toml", ".yaml", ".yml"}
SECRET_SUFFIXES = {".key", ".p12", ".pem", ".pfx"}
SECRET_FILENAMES = {".netrc", ".pgpass", "id_dsa", "id_ecdsa", "id_ed25519", "id_rsa"}
SENSITIVE_MARKERS = (
    "api_key",
    "apikey",
    "connect_key",
    "credential",
    "credentials",
    "passwd",
    "password",
    "private_key",
    "secret",
    "token",
)
MASKED_VALUES = {
    "~",
    "change_me",
    "changeme",
    "change-me",
    "dummy",
    "example",
    "masked",
    "none",
    "null",
    "placeholder",
    "redacted",
    "tbd",
    "todo",
    "xxx",
}
COLORS = {"PASS": "\033[32m", "WARN": "\033[33m", "FAIL": "\033[31m"}
RESET = "\033[0m"

REMINDER = """======================================================================
 COPY-PASTE PLUMBING PROMPT FOR LOW-POWERED LLM (Mistral Small / Haiku)
======================================================================

Paste the following into a fresh thread in the target repository:
----------------------------------------------------------------------
You are a precision coding agent. Bring this repository up to the current
bag-of-skills / bag-of-parts baseline for XDG configuration and global site-profile:

1. Remove legacy in-repo site-profile wrappers:
   rm -f admin/site-profile.sh admin/site-profile.py admin/merge-toml.py

2. Run `site-profile --migrate` to move any legacy in-repo
   site-conf/ and api-token files to ~/.config/<project>/ (chmod 0600).

3. Verify paths and permissions:
   site-profile -p
   site-profile -v

4. Run the installers to link skills, AGENTS.md, and register gitignore
   patterns (each repo installs only its own files):
   /home/eric/Projects/bag-of-skills/install.py --project .
   /home/eric/Projects/bag-of-parts/install.py --project .
5. Run /home/eric/.local/bin/ruff check --fix . and format if Python files changed.
----------------------------------------------------------------------
"""


def get_xdg_config_home(home: Path | None = None) -> Path:
    raw = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    home = home or Path.home()
    return home / ".config"


def mode_of(path: Path) -> int:
    """Return permission bits without following a symbolic link."""
    return stat.S_IMODE(path.lstat().st_mode)


def resolved(path: Path) -> Path | None:
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return None


def discover_projects(search_dir: Path) -> list[Path]:
    """Find child repositories without descending into their worktrees."""
    projects: list[Path] = []
    for child in sorted(search_dir.iterdir()):
        if not child.is_dir() or child.name in SKIP_PROJECTS:
            continue
        if any((child / vcs_dir).is_dir() for vcs_dir in VCS_DIRS):
            projects.append(child)
    return projects


def has_concrete_sites(profile_root: Path) -> bool:
    if not profile_root.is_dir():
        return False
    try:
        return any(child.is_dir() for child in profile_root.iterdir())
    except OSError:
        return False


def has_conf_templates(repo: Path) -> bool:
    conf = repo / "conf"
    if not conf.is_dir():
        return False
    try:
        return any(child.is_file() for child in conf.iterdir())
    except OSError:
        return False


def skills_check(repo: Path) -> tuple[str, str]:
    link = repo / ".agents" / "skills"
    if link.is_symlink() and resolved(link) == resolved(EXPECTED_SKILLS):
        return "SYMLINK", "PASS"
    if link.is_symlink():
        return "WRONG LINK", "WARN"
    if link.exists():
        return "NOT SYMLINK", "WARN"
    return "MISSING", "WARN"


def config_check(
    repo: Path, home: Path, uses_multi_site: bool, has_local_sites: bool
) -> tuple[str, str]:
    if not uses_multi_site:
        return "N/A", "PASS"
    if has_local_sites:
        return "LEGACY (in-repo)", "WARN"
    external = get_xdg_config_home(home) / repo.name / "site-conf"
    if external.is_dir():
        return "XDG (~/.config)", "PASS"
    return "XDG MISSING", "WARN"


def site_profile_check(
    repo: Path, uses_multi_site: bool, home: Path | None = None
) -> tuple[str, str]:
    """Require the global executable and reject legacy in-repo wrappers."""
    runners = [repo / "admin" / "site-profile.sh", repo / "admin" / "site-profile.py"]
    if any(path.exists() or path.is_symlink() for path in runners):
        return "Legacy in-repo admin/site-profile detected (delete it)", "WARN"
    if not uses_multi_site:
        return "N/A", "PASS"

    home = home or Path.home()
    global_profile = home / ".local" / "bin" / "site-profile"
    expected_profile = (
        STANDARDS_ROOT / "lib" / "python" / "dev_bootstrap" / "site_profile.py"
    )
    if (
        not global_profile.is_symlink()
        or resolved(global_profile) != resolved(expected_profile)
        or not os.access(global_profile, os.X_OK)
    ):
        return "GLOBAL MISSING OR INVALID", "WARN"
    return "GLOBAL OK", "PASS"


def is_example(path: Path) -> bool:
    name = path.name.lower()
    return name.endswith(
        (".example", ".sample", ".template", ".dist")
    ) or name.startswith("example.")


def secret_like_name(path: Path) -> bool:
    name = path.name.lower()
    if name in SECRET_FILENAMES or path.suffix.lower() in SECRET_SUFFIXES:
        return True
    if name == ".env" or name.startswith(".env."):
        return True
    return any(
        marker in name
        for marker in (
            "api-token",
            "apikey",
            "api_key",
            "credential",
            "password",
            "secret",
        )
    )


def sensitive_key(key: str) -> bool:
    normalized = key.strip().strip("\"'").lower().replace("-", "_")
    if normalized.startswith("export "):
        normalized = normalized[7:].strip()
    normalized = normalized.split(".")[-1]
    if not normalized or any(
        marker in normalized for marker in ("example", "placeholder", "template")
    ):
        return False
    if normalized.startswith(("allow_", "disable_", "enable_", "require_", "use_")):
        return False
    if normalized.endswith(
        ("_auth", "_enabled", "_env", "_file", "_name", "_path", "_url")
    ):
        return False
    return any(
        normalized == marker
        or normalized.startswith(f"{marker}_")
        or normalized.endswith(f"_{marker}")
        or f"_{marker}_" in normalized
        for marker in SENSITIVE_MARKERS
    )


def credential_value(line: str) -> str | None:
    """Extract a literal credential value, or None for comments/non-assignments."""
    stripped = line.strip()
    if not stripped or stripped.startswith(("#", ";", "//")):
        return None
    if "=" in stripped:
        key, value = stripped.split("=", 1)
    elif ":" in stripped:
        key, value = stripped.split(":", 1)
    else:
        return None
    if not sensitive_key(key):
        return None

    value = value.strip().rstrip(",").strip()
    if not value:
        return ""
    if value[0] in {'"', "'"}:
        quote = value[0]
        end = value.find(quote, 1)
        if end >= 0:
            value = value[1:end]
    else:
        for comment in (" #", " ;"):
            value = value.split(comment, 1)[0].rstrip()
    return value.strip()


def masked_value(value: str) -> bool:
    normalized = value.strip().lower()
    if not normalized or normalized in MASKED_VALUES:
        return True
    if normalized.startswith(("$", "<", "{{", "replace_", "change_", "your_", "your-")):
        return True
    if normalized.endswith((">", "}}", "_here")):
        return True
    return "replace_with" in normalized or "replace-me" in normalized


def scan_repo_secrets(repo: Path) -> tuple[bool, bool]:
    """Return (credential_found, scan_error) without printing credential material."""
    found = False
    scan_error = False

    def walk_error(_error: OSError) -> None:
        nonlocal scan_error
        scan_error = True

    for root, directories, files in os.walk(
        repo, topdown=True, onerror=walk_error, followlinks=False
    ):
        root_path = Path(root)
        directories[:] = sorted(
            name
            for name in directories
            if name not in WALK_SKIP_DIRS and not (root_path / name).is_symlink()
        )
        for name in sorted(files):
            path = root_path / name
            relative = path.relative_to(repo)
            try:
                file_stat = path.lstat()
            except OSError:
                scan_error = True
                continue
            if stat.S_ISLNK(file_stat.st_mode):
                if name == "api-token" or secret_like_name(path):
                    found = True
                continue
            if not stat.S_ISREG(file_stat.st_mode):
                continue

            in_concrete_profile = (
                len(relative.parts) > 2
                and relative.parts[0] == "site-conf"
                and (repo / "site-conf" / relative.parts[1]).is_dir()
            )
            secret_name = secret_like_name(path)
            if name == "api-token" or (in_concrete_profile and secret_name):
                found = True
                continue
            automatic_secret_file = secret_name and not is_example(path)
            non_content_suffix = path.suffix.lower() in {
                ".bash",
                ".js",
                ".md",
                ".py",
                ".rst",
                ".sh",
                ".ts",
                ".txt",
            }
            if (
                automatic_secret_file
                and not non_content_suffix
                and (not relative.parts or relative.parts[0] != "conf")
            ):
                found = True
                continue

            is_config = path.suffix.lower() in CONFIG_SUFFIXES or name.startswith(
                ".env"
            )
            if not is_config:
                continue
            if file_stat.st_size > 1_000_000:
                if automatic_secret_file:
                    found = True
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                if automatic_secret_file:
                    found = True
                else:
                    scan_error = True
                continue
            for line in text.splitlines():
                value = credential_value(line)
                if value is not None and not masked_value(value):
                    found = True
                    break
    return found, scan_error


def external_secrets_check(secrets_dir: Path) -> tuple[bool, bool]:
    """Return (present, secure), inspecting metadata only."""
    if not secrets_dir.exists() and not secrets_dir.is_symlink():
        return False, False
    secure = True
    if secrets_dir.is_symlink() or not secrets_dir.is_dir():
        return True, False
    try:
        if mode_of(secrets_dir) != 0o700:
            secure = False
    except OSError:
        return True, False

    def walk_error(_error: OSError) -> None:
        nonlocal secure
        secure = False

    for root, directories, files in os.walk(
        secrets_dir, topdown=True, onerror=walk_error, followlinks=False
    ):
        root_path = Path(root)
        for name in sorted(directories + files):
            path = root_path / name
            try:
                file_stat = path.lstat()
                if (
                    stat.S_ISLNK(file_stat.st_mode)
                    or stat.S_ISDIR(file_stat.st_mode)
                    and stat.S_IMODE(file_stat.st_mode) != 0o700
                    or stat.S_ISREG(file_stat.st_mode)
                    and stat.S_IMODE(file_stat.st_mode) != 0o600
                    or not (
                        stat.S_ISDIR(file_stat.st_mode)
                        or stat.S_ISREG(file_stat.st_mode)
                    )
                ):
                    secure = False
            except OSError:
                secure = False
        directories[:] = [
            name for name in directories if not (root_path / name).is_symlink()
        ]
    return True, secure


def secrets_check(repo: Path, home: Path, uses_multi_site: bool) -> tuple[str, str]:
    found, scan_error = scan_repo_secrets(repo)
    external_present, external_secure = external_secrets_check(
        get_xdg_config_home(home) / repo.name / "secrets"
    )
    if found or scan_error:
        return "UNSECURED", "FAIL"
    if external_present:
        if external_secure:
            return "0600 OK", "PASS"
        return "UNSECURED", "FAIL"
    if uses_multi_site:
        return "UNSECURED", "WARN"
    return "N/A", "PASS"


def audit_repository(repo: Path, home: Path) -> dict[str, str]:
    has_local_sites = has_concrete_sites(repo / "site-conf")
    external_profiles = get_xdg_config_home(home) / repo.name / "site-conf"
    runners_exist = any(
        (repo / "admin" / name).is_file()
        for name in ("site-profile.sh", "site-profile.py")
    )
    uses_multi_site = (
        has_conf_templates(repo)
        or has_local_sites
        or external_profiles.is_dir()
        or runners_exist
    )

    skills, skills_status = skills_check(repo)
    config, config_status = config_check(repo, home, uses_multi_site, has_local_sites)
    secrets, secrets_status = secrets_check(repo, home, uses_multi_site)
    profile, profile_status = site_profile_check(repo, uses_multi_site, home)
    statuses = (skills_status, config_status, secrets_status, profile_status)
    if "FAIL" in statuses:
        overall = "FAIL"
    elif "WARN" in statuses:
        overall = "WARN"
    else:
        overall = "PASS"
    return {
        "PROJECT": repo.name,
        "SKILLS": skills,
        "CONFIG LAYOUT": config,
        "SECRETS": secrets,
        "SITE-PROFILE": profile,
        "STATUS": overall,
    }


def colored_status(status: str) -> str:
    token = f"[{status}]"
    if sys.stdout.isatty() and not os.environ.get("NO_COLOR"):
        return f"{COLORS[status]}{token}{RESET}"
    return token


def print_table(rows: list[dict[str, str]]) -> None:
    headers = [
        "PROJECT",
        "SKILLS",
        "CONFIG LAYOUT",
        "SECRETS",
        "SITE-PROFILE",
        "STATUS",
    ]
    table_rows = [
        [
            row[header] if header != "STATUS" else f"[{row[header]}]"
            for header in headers
        ]
        for row in rows
    ]
    widths = [
        max(len(header), *(len(row[index]) for row in table_rows))
        if table_rows
        else len(header)
        for index, header in enumerate(headers)
    ]

    def format_row(row: list[str], color_status: bool = False) -> str:
        cells = []
        for index, (value, width) in enumerate(zip(row, widths, strict=True)):
            cell = value.ljust(width)
            if color_status and index == len(headers) - 1:
                status = value.strip("[]")
                padding = " " * max(0, width - len(value))
                cell = f"{colored_status(status)}{padding}"
            cells.append(cell)
        return "  ".join(cells).rstrip()

    print(format_row(headers))
    print("─" * (sum(widths) + 2 * (len(headers) - 1)))
    for row in table_rows:
        print(format_row(row, color_status=True))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only audit of ~/Projects for bag-of-skills / bag-of-parts standards compliance."
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path.home() / "Projects",
        metavar="DIRECTORY",
        help="parent directory containing project checkouts (default: %(default)s)",
    )
    parser.add_argument(
        "--reminder",
        "--guide",
        action="store_true",
        help="print the copy-paste modernization prompt instead of scanning",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.reminder:
        print(REMINDER, end="")
        return 0

    search_dir = args.dir.expanduser()
    if not search_dir.is_dir():
        print(f"[-] Audit directory does not exist: {search_dir}", file=sys.stderr)
        return 2
    try:
        projects = discover_projects(search_dir)
    except OSError as error:
        print(f"[-] Cannot scan {search_dir}: {error}", file=sys.stderr)
        return 2

    rows = [audit_repository(repo, Path.home()) for repo in projects]
    print_table(rows)
    if not rows:
        print(f"No repositories found under {search_dir}")

    modernization_count = sum(row["STATUS"] in {"WARN", "FAIL"} for row in rows)
    if modernization_count:
        print(
            f"\n[!] Found {modernization_count} repositories requiring standards "
            "modernization or site-profile rework."
        )
        print("    To view the exact micro-model prompt and setup instructions, run:")
        print("    fleet-audit --reminder")
    return 0


if __name__ == "__main__":
    sys.exit(main())
