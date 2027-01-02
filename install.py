#!/usr/bin/env python3
"""Bag of Parts installer — stateless platform library and CLI placement.

Bag of Parts is the runtime engine (lib/sh, lib/python/dev_bootstrap, admin/
CLIs). This installer only places artifacts; it never touches live config
(see the `admin-lifecycle` skill — use deploy.py for that).

Skills and AGENTS.md are owned by bag-of-skills and its own install.py; this
installer deliberately does not cross-link into that repository. If a project
needs skills, run bag-of-skills' installer; a missing dependency is an
explicit error, never a silent cross-repo reach.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
LIB_DIR = REPO_DIR / "lib"
SH_LIB_DIR = LIB_DIR / "sh"
PY_LIB_DIR = LIB_DIR / "python"

# Registered in .gitignore (jj repos) or .git/info/exclude (git repos) when
# linking admin/dependencies.sh into a project workspace.
EXCLUDE_PATTERNS = [
    ".agents/",
    "AGENTS.md",
    ".zed/",
    "admin/dependencies.sh",
    "STANDARDS-QUEUE.md",
]


def _fail(message: str) -> int:
    print(f"[-] Error: {message}", file=sys.stderr)
    return 1


def _register_excludes(target_proj: Path) -> None:
    def _register(path: Path, label: str) -> None:
        existing_lines = (
            path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
        )
        new_entries = [e for e in EXCLUDE_PATTERNS if e not in existing_lines]
        if new_entries:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                if existing_lines and existing_lines[-1].strip() != "":
                    handle.write("\n")
                for entry in new_entries:
                    handle.write(f"{entry}\n")
                    print(f"    [+] Registered '{entry}' in {label}")

    if (target_proj / ".jj").is_dir() or (target_proj / ".gitignore").is_file():
        _register(target_proj / ".gitignore", ".gitignore")
    if (target_proj / ".git").is_dir():
        _register(target_proj / ".git" / "info" / "exclude", ".git/info/exclude")


def link_lib_only() -> int:
    """Install the shared platform library + CLI entrypoints into ~/.local."""
    user_lib_dir = Path.home() / ".local" / "lib"
    user_lib_dir.mkdir(parents=True, exist_ok=True)
    target_symlink = user_lib_dir / "dev-bootstrap"

    print("[+] Installing dev-bootstrap shared platform library (headless)...")

    # 1. Shell library link: ~/.local/lib/dev-bootstrap -> bag-of-parts/lib/sh
    if target_symlink.is_symlink() or target_symlink.is_file():
        target_symlink.unlink()
    elif target_symlink.exists():
        shutil.rmtree(target_symlink)
    target_symlink.symlink_to(SH_LIB_DIR, target_is_directory=True)
    print(f"    [+] Linked Bash library: {target_symlink} -> {SH_LIB_DIR}")
    for module in sorted(SH_LIB_DIR.glob("lib-*.sh")):
        print(f"      - {module.name}")

    # Clean up any legacy dev_bootstrap symlink from older layouts
    legacy_py_symlink = user_lib_dir / "dev_bootstrap"
    if legacy_py_symlink.is_symlink():
        legacy_py_symlink.unlink()

    # 2. Python package registration via user site-packages .pth file
    try:
        import site

        user_site = Path(site.getusersitepackages())
        user_site.mkdir(parents=True, exist_ok=True)
        pth_file = user_site / "dev_bootstrap.pth"
        pth_tmp = user_site / f".dev_bootstrap.pth.{os.getpid()}.tmp"
        pth_tmp.write_text(f"{PY_LIB_DIR}\n", encoding="utf-8")
        os.replace(pth_tmp, pth_file)
        print(
            f"    [+] Registered Python package path (.pth): {pth_file} -> {PY_LIB_DIR}"
        )
    except (OSError, AttributeError, RuntimeError) as exc:
        print(f"    [!] Notice: could not register user site .pth file: {exc}")

    # 3. CLI utilities into ~/.local/bin
    user_bin = Path.home() / ".local" / "bin"
    user_bin.mkdir(parents=True, exist_ok=True)

    for cli_name, source in (
        ("diceware", PY_LIB_DIR / "dev_bootstrap" / "secret.py"),
        ("site-profile", PY_LIB_DIR / "dev_bootstrap" / "site_profile.py"),
        ("target-switch", REPO_DIR / "admin" / "target-switch.sh"),
    ):
        if not source.is_file():
            return _fail(
                f"Expected CLI source missing: {source}. Incomplete bag-of-parts clone?"
            )
        cli_link = user_bin / cli_name
        if cli_link.is_symlink() or cli_link.exists():
            cli_link.unlink()
        cli_link.symlink_to(source)
        print(f"    [+] Linked CLI: {cli_link} -> {source}")

    print("[+] Platform library and Python package ready.")
    return 0


def clean_lib_only() -> int:
    """Remove the global artifacts link_lib_only created."""
    home = Path.home()
    repo_str = str(REPO_DIR)
    removed = False

    def _points_to_this_repo(link: Path) -> bool:
        try:
            return repo_str in os.readlink(link)
        except OSError:
            return False

    lib_link = home / ".local" / "lib" / "dev-bootstrap"
    if lib_link.is_symlink() and _points_to_this_repo(lib_link):
        lib_link.unlink()
        print(f"    [-] Removed symlink: {lib_link}")
        removed = True

    for cli_name in ("diceware", "site-profile", "target-switch"):
        cli_link = home / ".local" / "bin" / cli_name
        if cli_link.is_symlink() and _points_to_this_repo(cli_link):
            cli_link.unlink()
            print(f"    [-] Removed symlink: {cli_link}")
            removed = True

    try:
        import site

        pth_file = Path(site.getusersitepackages()) / "dev_bootstrap.pth"
        if pth_file.is_file() and pth_file.read_text(encoding="utf-8").strip() == str(
            PY_LIB_DIR
        ):
            pth_file.unlink()
            print(f"    [-] Removed .pth registration: {pth_file}")
            removed = True
    except (OSError, AttributeError, RuntimeError):
        pass

    if not removed:
        print("    [=] No bag-of-parts artifacts found.")
    print("[+] Global library cleanup complete.")
    return 0


def link_project(raw_target: str = ".") -> int:
    """Link only bag-of-parts-owned files into a project workspace:
    admin/dependencies.sh. Skills/AGENTS.md belong to bag-of-skills."""
    target_proj = Path(raw_target).resolve()
    if not target_proj.is_dir():
        return _fail(f"Project directory '{target_proj}' does not exist.")

    print(f"[+] Linking bag-of-parts into project: {target_proj}")

    # admin/dependencies.sh symlink (the only parts-owned project artifact)
    if (target_proj / "admin").is_dir():
        target_dep = target_proj / "admin" / "dependencies.sh"
        source_dep = REPO_DIR / "admin" / "dependencies.sh"
        if not source_dep.is_file():
            return _fail(
                f"Expected admin script missing: {source_dep} (incomplete clone?)"
            )
        if target_dep.is_symlink():
            target_dep.unlink()
            target_dep.symlink_to(source_dep)
            print(f"    [+] Refreshed admin/dependencies.sh -> {source_dep}")
        elif not target_dep.exists():
            target_dep.symlink_to(source_dep)
            print(f"    [+] Linked admin/dependencies.sh -> {source_dep}")
        else:
            print(
                "    [!] Notice: admin/dependencies.sh exists as a real file (left untouched)."
            )

    _register_excludes(target_proj)

    dep_script = REPO_DIR / "admin" / "dependencies.sh"
    if dep_script.is_file() and os.access(dep_script, os.X_OK):
        print("    [*] Running workstation dependency audit...")
        subprocess.run([str(dep_script), "--check"], check=False)

    print(f"[+] Project setup complete for: {target_proj}")
    return 0


def clean_project(raw_target: str = ".") -> int:
    """Remove only symlinks that point back into this bag-of-parts repo."""
    target_proj = Path(raw_target).resolve()
    if not target_proj.is_dir():
        return _fail(f"Project directory '{target_proj}' does not exist.")

    def _points_to_this_repo(link: Path) -> bool:
        try:
            target = os.readlink(link)
        except OSError:
            return False
        return "bag-of-parts" in target

    print(f"[*] Cleaning bag-of-parts links from: {target_proj}")

    target_dep = target_proj / "admin" / "dependencies.sh"
    if target_dep.is_symlink() and _points_to_this_repo(target_dep):
        target_dep.unlink()
        print("    [-] Removed symlink: admin/dependencies.sh")
    elif target_dep.exists():
        print("    [=] Kept project-native file: admin/dependencies.sh")

    print(f"[+] Project cleanup complete for: {target_proj}")
    return 0


def link_global() -> int:
    """Full host setup: platform library + CLIs only. Skills/AGENTS.md are
    installed by bag-of-skills' own installer — no cross-repo linking."""
    print(f"[+] Global bag-of-parts install into: {Path.home()}")
    result = link_lib_only()
    if result != 0:
        return result

    is_wsl = False
    proc_ver = Path("/proc/version")
    if proc_ver.is_file():
        is_wsl = (
            "microsoft" in proc_ver.read_text(encoding="utf-8", errors="ignore").lower()
        )
    if is_wsl or "SSH_CONNECTION" in os.environ:
        print()
        print("=" * 68)
        print(" [NOTICE] Remote / Client Architecture Detected")
        print("=" * 68)
        print(" Global Linux links are not visible to a Windows Zed client.")
        print(" To enable standards in a remote workspace, also run each repo's")
        print(" installer with --project <path-to-workspace>.")
        print("=" * 68)

    print("[+] Global installation complete.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Bag of Parts installer — platform library & CLI placement (stateless).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Profiles & Examples:
  %(prog)s --project .                 # Link admin/dependencies.sh into current workspace
  %(prog)s --project ~/Projects/my-app # Link into a specific workspace
  %(prog)s --global                    # Full host install: library + CLIs into ~/.local
  %(prog)s --lib-only                  # Headless server install (library + CLIs only)
  %(prog)s --clean ~/Projects/my-app   # Remove bag-of-parts links from a workspace
  %(prog)s --clean-global              # Remove global library/CLI artifacts

Note: skills and AGENTS.md are installed by bag-of-skills/install.py, not here.
        """,
    )

    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "-p",
        "--project",
        nargs="?",
        const=".",
        metavar="PATH",
        help="Link admin/dependencies.sh into a project workspace (default: cwd).",
    )
    group.add_argument(
        "-g",
        "--global",
        "-a",
        "--all",
        dest="global_install",
        action="store_true",
        help="Full host setup: platform library and CLIs into ~/.local (no skills/AGENTS.md).",
    )
    group.add_argument(
        "-l",
        "--lib-only",
        "--headless",
        dest="lib_only",
        action="store_true",
        help="Headless server install: library + CLIs into ~/.local only.",
    )
    group.add_argument(
        "-c",
        "--clean",
        "--unlink",
        nargs="?",
        const=".",
        metavar="PATH",
        help="Remove bag-of-parts symlinks from a project workspace (default: cwd).",
    )
    group.add_argument(
        "--clean-global",
        dest="clean_global",
        action="store_true",
        help="Remove the global ~/.local library/CLI artifacts.",
    )
    parser.add_argument(
        "target_dir",
        nargs="?",
        metavar="TARGET_PATH",
        help="Positional alias for --project <TARGET_PATH>.",
    )

    args = parser.parse_args()

    if args.project is not None:
        return link_project(args.project)
    if args.global_install:
        return link_global()
    if args.lib_only:
        return link_lib_only()
    if args.clean is not None:
        return clean_project(args.clean)
    if args.clean_global:
        return clean_lib_only()
    if args.target_dir:
        return link_project(args.target_dir)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
