#!/usr/bin/env python3
"""
Bag of Parts Developer Platform Library Installer
Manages project workspace links, global configuration, and the shared dev-bootstrap library.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
SKILLS_DIR = (REPO_DIR.parent / "bag-of-skills" / "skills").resolve()
LIB_DIR = REPO_DIR / "lib"
SH_LIB_DIR = LIB_DIR / "sh"
PY_LIB_DIR = LIB_DIR / "python"
SOURCE_AGENTS = REPO_DIR / "AGENTS.md"


def is_in_virtualenv() -> bool:
    """Check if Python is running in a virtual environment."""
    return hasattr(sys, "real_prefix") or (
        hasattr(sys, "base_prefix") and sys.base_prefix != sys.prefix
    )


def link_project(raw_target: Path | str = ".") -> int:
    target_proj = Path(raw_target).resolve()
    if not target_proj.is_dir():
        print(
            f"[-] Error: Project directory '{target_proj}' does not exist.",
            file=sys.stderr,
        )
        return 1

    print(f"[+] Linking Zed standards to project: {target_proj}")

    # 1. Project Skills Directory (.agents/skills -> zed-standards/skills)
    proj_agents_dir = target_proj / ".agents"
    proj_skills = proj_agents_dir / "skills"
    proj_agents_dir.mkdir(parents=True, exist_ok=True)

    if proj_skills.is_symlink():
        proj_skills.unlink()
        proj_skills.symlink_to(SKILLS_DIR, target_is_directory=True)
        print(f"    [+] Refreshed skills symlink: .agents/skills -> {SKILLS_DIR}")
    elif proj_skills.is_dir():
        has_real_files = any(not item.is_symlink() for item in proj_skills.iterdir())
        if has_real_files:
            print(
                "    [!] Warning: '.agents/skills' is a real directory containing non-symlink files."
            )
            print(
                "        Move custom skills to 'skills/' or remove '.agents/skills' to upgrade."
            )
        else:
            shutil.rmtree(proj_skills)
            proj_skills.symlink_to(SKILLS_DIR, target_is_directory=True)
            print(
                f"    [+] Migrated legacy directory to single symlink: .agents/skills -> {SKILLS_DIR}"
            )
    else:
        proj_skills.symlink_to(SKILLS_DIR, target_is_directory=True)
        print(f"    [+] Linked skills directory: .agents/skills -> {SKILLS_DIR}")

    # 2. AGENTS.md (Non-destructive)
    target_agents = target_proj / "AGENTS.md"
    if target_agents.is_symlink():
        target_agents.unlink()
        target_agents.symlink_to(SOURCE_AGENTS)
        print(f"    [+] Refreshed symlink: AGENTS.md -> {SOURCE_AGENTS}")
    elif target_agents.exists():
        print(
            "    [!] Notice: Project has an existing AGENTS.md file (left untouched)."
        )
    else:
        target_agents.symlink_to(SOURCE_AGENTS)
        print(f"    [+] Linked AGENTS.md -> {SOURCE_AGENTS}")

    # 3. Prevent Git / Jujutsu working-copy pollution
    # In Jujutsu (.jj) repositories, unignored files are auto-snapshotted into
    # commits. Register patterns in .gitignore when a .jj repo or a .gitignore
    # already exists, and in .git/info/exclude when a .git repo exists.

    EXCLUDE_PATTERNS = [
        ".agents/",
        "AGENTS.md",
        ".zed/",
        "admin/dependencies.sh",
        "STANDARDS-QUEUE.md",
    ]

    def _register(path: Path, label: str) -> None:
        existing_lines = (
            path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
        )
        new_entries = [e for e in EXCLUDE_PATTERNS if e not in existing_lines]
        if new_entries:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                if existing_lines and existing_lines[-1].strip() != "":
                    f.write("\n")
                for entry in new_entries:
                    f.write(f"{entry}\n")
                    print(f"    [+] Registered '{entry}' in {label}")

    if (target_proj / ".jj").is_dir() or (target_proj / ".gitignore").is_file():
        _register(target_proj / ".gitignore", ".gitignore")

    if (target_proj / ".git").is_dir():
        _register(target_proj / ".git" / "info" / "exclude", ".git/info/exclude")

    # 4. Workstation & Platform Dependency Checker (admin/dependencies.sh)
    if (target_proj / "admin").is_dir():
        target_dep = target_proj / "admin" / "dependencies.sh"
        source_dep = REPO_DIR / "admin" / "dependencies.sh"
        if target_dep.is_symlink():
            target_dep.unlink()
            target_dep.symlink_to(source_dep)
            print(f"    [+] Refreshed admin/dependencies.sh -> {source_dep}")
        elif not target_dep.exists():
            target_dep.symlink_to(source_dep)
            print(f"    [+] Linked admin/dependencies.sh -> {source_dep}")

    # 5. Run workstation dependency audit
    dep_script = REPO_DIR / "admin" / "dependencies.sh"
    if dep_script.is_file() and os.access(dep_script, os.X_OK):
        print("    [*] Running workstation dependency audit...")
        import subprocess

        subprocess.run([str(dep_script), "--check"], check=False)

    print(f"[+] Project setup complete for: {target_proj}")
    return 0


def clean_project(raw_target: Path | str = ".") -> int:
    target_proj = Path(raw_target).resolve()
    if not target_proj.is_dir():
        print(
            f"[-] Error: Project directory '{target_proj}' does not exist.",
            file=sys.stderr,
        )
        return 1

    print(f"[*] Cleaning zed-standards links from: {target_proj}")

    def _points_to_standards(link: Path) -> bool:
        """True only if the symlink target references this zed-standards repo."""
        try:
            target = os.readlink(link)
        except OSError:
            return False
        return "zed-standards" in target

    # 1. Safely remove AGENTS.md ONLY if it points to zed-standards
    target_agents = target_proj / "AGENTS.md"
    if target_agents.is_symlink():
        if _points_to_standards(target_agents):
            target_agents.unlink()
            print("    [-] Removed zed-standards symlink: AGENTS.md")
        else:
            print(
                f"    [=] Kept external symlink: AGENTS.md -> {os.readlink(target_agents)}"
            )
    elif target_agents.exists():
        print("    [=] Kept project-native file: AGENTS.md")

    # 2. Safely remove .agents/skills if it points to zed-standards
    proj_skills = target_proj / ".agents" / "skills"
    if proj_skills.is_symlink() and _points_to_standards(proj_skills):
        proj_skills.unlink()
        print("    [-] Removed zed-standards symlink: .agents/skills")
    elif proj_skills.is_dir():
        for item in sorted(proj_skills.iterdir()):
            if item.is_symlink() and _points_to_standards(item):
                item.unlink()
                print(f"    [-] Removed zed-standards skill: {item.name}")

    # 3. Safely remove admin/dependencies.sh if it points to zed-standards
    target_dep = target_proj / "admin" / "dependencies.sh"
    if target_dep.is_symlink() and _points_to_standards(target_dep):
        target_dep.unlink()
        print("    [-] Removed zed-standards symlink: admin/dependencies.sh")

    try:
        proj_skills.rmdir()
        (target_proj / ".agents").rmdir()
    except OSError:
        pass

    print(f"[+] Project cleanup complete for: {target_proj}")
    return 0


def link_lib_only() -> int:
    user_lib_dir = Path.home() / ".local" / "lib"
    user_lib_dir.mkdir(parents=True, exist_ok=True)
    target_symlink = user_lib_dir / "dev-bootstrap"

    print(
        "[+] Installing dev-bootstrap shared platform library (Audience B / Headless)..."
    )

    # 1. Shell Library Link (~/.local/lib/dev-bootstrap -> zed-standards/lib/sh)
    if target_symlink.is_symlink() or target_symlink.exists():
        if target_symlink.is_symlink() or target_symlink.is_file():
            target_symlink.unlink()
        else:
            shutil.rmtree(target_symlink)

    target_symlink.symlink_to(SH_LIB_DIR, target_is_directory=True)
    print(f"    [+] Linked Bash library: {target_symlink} -> {SH_LIB_DIR}")
    print("    Available Bash modules:")
    for mod in sorted(SH_LIB_DIR.glob("lib-*.sh")):
        print(f"      - {mod.name}")

    # Clean up any legacy dev_bootstrap symlink
    legacy_py_symlink = user_lib_dir / "dev_bootstrap"
    if legacy_py_symlink.is_symlink():
        legacy_py_symlink.unlink()

    # 2. Python Package Registration via user site-packages .pth file
    try:
        import site

        user_site = Path(site.getusersitepackages())
        user_site.mkdir(parents=True, exist_ok=True)
        pth_file = user_site / "dev_bootstrap.pth"
        pth_content = f"{PY_LIB_DIR}\n"
        # Atomic write: temp file in the same directory, then rename.
        pth_tmp = user_site / f".dev_bootstrap.pth.{os.getpid()}.tmp"
        pth_tmp.write_text(pth_content, encoding="utf-8")
        os.replace(pth_tmp, pth_file)
        print(
            f"    [+] Registered Python package path (.pth): {pth_file} -> {PY_LIB_DIR}"
        )
    except (OSError, AttributeError, RuntimeError) as exc:
        print(f"    [!] Notice: could not register user site .pth file: {exc}")

    # 3. Link user CLI utilities into ~/.local/bin
    user_bin = Path.home() / ".local" / "bin"
    user_bin.mkdir(parents=True, exist_ok=True)

    diceware_cli = user_bin / "diceware"
    diceware_src = PY_LIB_DIR / "dev_bootstrap" / "secret.py"
    if diceware_src.is_file():
        if diceware_cli.is_symlink() or diceware_cli.exists():
            diceware_cli.unlink()
        diceware_cli.symlink_to(diceware_src)
        print(f"    [+] Linked CLI: {diceware_cli} -> {diceware_src}")

    site_profile_cli = user_bin / "site-profile"
    site_profile_src = PY_LIB_DIR / "dev_bootstrap" / "site_profile.py"
    if site_profile_src.is_file():
        if site_profile_cli.is_symlink() or site_profile_cli.exists():
            site_profile_cli.unlink()
        site_profile_cli.symlink_to(site_profile_src)
        print(f"    [+] Linked CLI: {site_profile_cli} -> {site_profile_src}")

    print("[+] Platform library and Python package ready.")
    return 0


def link_global() -> int:
    raw_xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    xdg_config = (
        Path(raw_xdg).expanduser().resolve() if raw_xdg else (Path.home() / ".config")
    )
    xdg_config.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(xdg_config, 0o700)
    zed_config_dir = xdg_config / "zed"
    zed_skills_dir = Path.home() / ".agents" / "skills"

    print(f"[+] Bootstrapping Zed global standards to: {Path.home()}")
    print(f"    Config dir: {zed_config_dir}")
    print(f"    Skills dir: {zed_skills_dir}")

    # 1. Global AGENTS.md
    zed_config_dir.mkdir(parents=True, exist_ok=True)
    global_agents = zed_config_dir / "AGENTS.md"
    if global_agents.is_symlink():
        global_agents.unlink()
        global_agents.symlink_to(SOURCE_AGENTS)
        print(f"    [+] Refreshed: {global_agents} -> {SOURCE_AGENTS}")
    elif global_agents.exists():
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # noqa: UP017
        bak_file = global_agents.with_name(f"AGENTS.md.bak.{ts}")
        print(f"    [!] Notice: {global_agents} is an existing regular file.")
        print(f"        Backing up to {bak_file.name} before replacing with symlink.")
        shutil.copy2(global_agents, bak_file)
        global_agents.unlink()
        global_agents.symlink_to(SOURCE_AGENTS)
        print(f"    [+] Linked: {global_agents} -> {SOURCE_AGENTS}")
    else:
        global_agents.symlink_to(SOURCE_AGENTS)
        print(f"    [+] Linked: {global_agents} -> {SOURCE_AGENTS}")

    # 2. Global Skills (~/.agents/skills/)
    zed_skills_dir.mkdir(parents=True, exist_ok=True)
    if SKILLS_DIR.is_dir():
        for skill in sorted(SKILLS_DIR.iterdir()):
            if not skill.is_dir():
                continue
            skill_name = skill.name
            dest_skill = zed_skills_dir / skill_name

            if dest_skill.is_symlink():
                dest_skill.unlink()
                dest_skill.symlink_to(skill, target_is_directory=True)
                print(f"    [+] Refreshed skill: {dest_skill} -> {skill}")
            elif dest_skill.exists():
                print(
                    f"    [!] Notice: {dest_skill} is a local directory (left untouched)."
                )
            else:
                dest_skill.symlink_to(skill, target_is_directory=True)
                print(f"    [+] Linked skill: {dest_skill} -> {skill}")

    # 3. Shared Library (~/.local/lib/dev-bootstrap) and Python package
    link_lib_only()

    # 4. CLI Utilities (~/.local/bin/target-switch)
    target_switch_src = REPO_DIR / "admin" / "target-switch.sh"
    if target_switch_src.is_file():
        user_bin_dir = Path.home() / ".local" / "bin"
        user_bin_dir.mkdir(parents=True, exist_ok=True)
        dest_bin = user_bin_dir / "target-switch"
        if dest_bin.is_symlink() or dest_bin.exists():
            dest_bin.unlink()
        dest_bin.symlink_to(target_switch_src)
        print(f"    [+] Linked CLI utility: {dest_bin} -> {target_switch_src}")

    # 5. Check for client-remote architecture notice
    is_wsl = False
    proc_ver = Path("/proc/version")
    if proc_ver.is_file():
        is_wsl = (
            "microsoft" in proc_ver.read_text(encoding="utf-8", errors="ignore").lower()
        )

    if is_wsl or "SSH_CONNECTION" in os.environ:
        print()
        print("====================================================================")
        print(" [NOTICE] Remote / Client Architecture Detected")
        print("====================================================================")
        print(" If running Zed as a Windows client connecting to this Linux host,")
        print(" the Windows client reads global configuration from:")
        print(r"   - %APPDATA%\Zed\AGENTS.md")
        print(r"   - %USERPROFILE%\.agents\skills\\")
        print()
        print(" Global Linux links (~/.config/zed) will not be visible to the client.")
        print(" To enable these standards for your remote workspace, run:")
        print("   ./install.py --project <path-to-workspace>")
        print("====================================================================")

    print("[+] Global installation complete.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Bag of Parts Developer Platform Library Installer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Profiles & Examples:
  %(prog)s --project .                 # [Audience A] Link standards into current workspace
  %(prog)s --project ~/Projects/my-app # [Audience A] Link into specific workspace
  %(prog)s --all                       # [Audience A] Full host install (skills + AGENTS.md + library)
  %(prog)s --lib-only                  # [Audience B] Headless server install (library only)
  %(prog)s --python                    # Install Python packages in user-local space
  %(prog)s --clean ~/Projects/my-app   # Safely unlink standards from a workspace
        """,
    )

    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "-p",
        "--project",
        nargs="?",
        const=".",
        metavar="PATH",
        help="Link skills and AGENTS.md into a project workspace (defaults to current directory).",
    )
    group.add_argument(
        "-a",
        "--all",
        "-g",
        "--global",
        dest="global_install",
        action="store_true",
        help="Full host setup: links skills, AGENTS.md, and platform library (~/.local/lib/dev-bootstrap).",
    )
    group.add_argument(
        "-l",
        "--lib-only",
        "--headless",
        dest="lib_only",
        action="store_true",
        help="Install ONLY the shared platform library (~/.local/lib/dev-bootstrap) for headless servers or CI/CD.",
    )
    group.add_argument(
        "--python",
        dest="python_install",
        action="store_true",
        help="Install Python packages in user-local space (checks ensurepip, installs with --user flag).",
    )
    group.add_argument(
        "-c",
        "--clean",
        "--unlink",
        nargs="?",
        const=".",
        metavar="PATH",
        help="Safely remove zed-standards symlinks from a project workspace "
        "without deleting native project files or non-standards skills.",
    )

    parser.add_argument(
        "target_dir",
        nargs="?",
        metavar="TARGET_PATH",
        help="Optional positional target directory (treated as --project <TARGET_PATH> if provided).",
    )

    args = parser.parse_args()

    # Route based on flags
    if args.python_install:
        return link_lib_only()
    elif args.project is not None:
        return link_project(args.project)
    elif args.clean is not None:
        return clean_project(args.clean)
    elif args.lib_only:
        return link_lib_only()
    elif args.global_install:
        return link_global()
    elif args.target_dir:
        target_path = Path(args.target_dir)
        if target_path.is_dir():
            return link_project(target_path)
        else:
            print(
                f"[-] Error: Directory '{args.target_dir}' does not exist.",
                file=sys.stderr,
            )
            return 1
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
