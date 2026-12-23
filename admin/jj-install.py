#!/usr/bin/env python3
"""
Jujutsu (jj) Install & Upgrade Script (Python implementation)
Fetches the latest (or specified) release of Jujutsu from GitHub.
Mirrors admin/jj-install.sh; the Bash script remains the reference.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import NoReturn

REPO = "jj-vcs/jj"


def log(msg: str) -> None:
    print(f"[+] {msg}")


def error_exit(msg: str) -> NoReturn:
    print(f"[-] Error: {msg}", file=sys.stderr)
    sys.exit(1)


def detect_target_arch() -> str:
    machine = os.uname().machine
    if sys.platform == "linux" or os.uname().sysname == "Linux":
        if machine in ("x86_64", "amd64"):
            return "x86_64-unknown-linux-musl"
        if machine in ("aarch64", "arm64"):
            return "aarch64-unknown-linux-musl"
    error_exit(f"Unsupported platform/arch: {os.uname().sysname} {machine}")


def fetch_latest_tag() -> str:
    url = f"https://api.github.com/repos/{REPO}/releases/latest"
    log(f"Checking GitHub for the latest stable Jujutsu release ({url})...")
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        tag = data.get("tag_name", "")
    except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
        error_exit(f"Could not retrieve latest release tag from GitHub API: {e}")
    if not tag:
        error_exit("Could not retrieve latest release tag from GitHub API.")
    return tag


def current_version(bin_path: Path) -> str | None:
    if not bin_path.is_file() or not os.access(bin_path, os.X_OK):
        return None
    try:
        out = subprocess.run(
            [str(bin_path), "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout
        # Output is typically "jj 0.47.1-hash..."
        parts = out.split()
        if len(parts) >= 2:
            return parts[1].split("-")[0]
    except (OSError, subprocess.SubprocessError) as e:
        print(
            f"[!] Warning: could not read version from {bin_path}: {e}", file=sys.stderr
        )
    return None


def download(url: str, dest: Path) -> None:
    log(f"Downloading {url} ...")
    try:
        with urllib.request.urlopen(url, timeout=120) as resp, open(dest, "wb") as f:
            shutil.copyfileobj(resp, f)
    except (urllib.error.URLError, OSError) as e:
        error_exit(f"Failed to download {url}: {e}")


def fetch_optional(url: str, dest: Path) -> bool:
    """Best-effort download; returns False instead of exiting on failure."""
    try:
        with urllib.request.urlopen(url, timeout=30) as resp, open(dest, "wb") as f:
            shutil.copyfileobj(resp, f)
        return True
    except (urllib.error.URLError, OSError):
        return False


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_sha256(tag: str, filename: str, work: Path) -> str:
    """Fetch the official SHA256 for filename from the release assets.

    Prefers the release ``checksums.txt`` manifest; falls back to the per-asset
    ``<filename>.sha256`` file. Refuses (exits) if no checksum can be obtained.
    """
    base = f"https://github.com/{REPO}/releases/download/{tag}"
    manifest = work / "checksums.txt"
    if fetch_optional(f"{base}/checksums.txt", manifest):
        for line in manifest.read_text(encoding="utf-8", errors="replace").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[-1].lstrip("*") == filename:
                return parts[0].lower()
    asset = work / f"{filename}.sha256"
    if fetch_optional(f"{base}/{filename}.sha256", asset):
        first = asset.read_text(encoding="utf-8", errors="replace").split()
        if first and len(first[0]) == 64:
            return first[0].lower()
    error_exit(
        f"Could not fetch an official SHA256 checksum for {filename} "
        f"(tried checksums.txt and {filename}.sha256); refusing to install an unverified binary."
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download and install/upgrade Jujutsu (jj) to the latest stable release."
    )
    parser.add_argument(
        "-v",
        "--version",
        metavar="TAG",
        help="Install a specific version (e.g. v0.47.1 or 0.47.1).",
    )
    parser.add_argument(
        "-d", "--dir", metavar="PATH", help="Target directory for the jj executable."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--user",
        action="store_true",
        help="Install to ~/.local/bin (default for non-root).",
    )
    mode.add_argument(
        "--system",
        action="store_true",
        help="Install to /usr/local/bin (default for root).",
    )
    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Force reinstall even if current version is up to date.",
    )
    args = parser.parse_args()

    if os.uname().sysname != "Linux":
        error_exit(
            f"This script currently only supports Linux (detected: {os.uname().sysname})."
        )

    target_arch = detect_target_arch()

    # Determine target installation directory
    if args.dir:
        target_dir = Path(args.dir)
    elif args.user:
        target_dir = Path.home() / ".local" / "bin"
    elif args.system:
        target_dir = Path("/usr/local/bin")
    else:
        existing = shutil.which("jj")
        if existing:
            target_dir = Path(existing).parent
        elif os.geteuid() == 0:
            target_dir = Path("/usr/local/bin")
        else:
            target_dir = Path.home() / ".local" / "bin"

    target_bin = target_dir / "jj"

    # Resolve version to install
    if args.version:
        target_tag = (
            args.version if args.version.startswith("v") else f"v{args.version}"
        )
        log(f"Requested version: {target_tag}")
    else:
        target_tag = fetch_latest_tag()
        log(f"Latest release found: {target_tag}")

    target_ver = target_tag.lstrip("v")

    # Check currently installed version
    if not args.force:
        cur = current_version(target_bin)
        if cur == target_ver:
            log(f"Jujutsu is already up to date (jj {cur} at {target_bin}).")
            log("Use --force to reinstall.")
            return 0
        if cur:
            log(f"Current installed version: {cur} -> Target version: {target_ver}")

    # Download and verify binary
    filename = f"jj-{target_tag}-{target_arch}.tar.gz"
    url = f"https://github.com/{REPO}/releases/download/{target_tag}/{filename}"

    with tempfile.TemporaryDirectory() as work_dir:
        work = Path(work_dir)
        archive = work / filename
        download(url, archive)

        # Integrity: verify the archive against the release's official checksum
        # before extracting or installing anything.
        expected = expected_sha256(target_tag, filename, work)
        actual = sha256_file(archive)
        if actual != expected:
            error_exit(
                f"SHA256 mismatch for {filename}: expected {expected}, got {actual}. Aborting install."
            )
        log(f"SHA256 verified: {actual}")

        log("Extracting binary...")
        with tarfile.open(archive, "r:gz") as tf:
            tf.extractall(work, filter="data")
        extracted = work / "jj"
        if not extracted.is_file():
            error_exit("Archive did not contain 'jj' executable.")
        extracted.chmod(0o755)

        new_ver = subprocess.run(
            [str(extracted), "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
        log(f"Extracted binary verified: {new_ver}")

        # Install
        need_sudo = False
        if not target_dir.is_dir():
            try:
                target_dir.mkdir(parents=True, exist_ok=True)
            except PermissionError:
                need_sudo = True
        elif not os.access(target_dir, os.W_OK) or (
            target_bin.exists() and not os.access(target_bin, os.W_OK)
        ):
            need_sudo = True

        log(f"Installing executable to {target_bin}...")
        # Atomic install: stage into the target directory, then rename over the
        # live binary so it is never observed in a partial state.
        staged = target_dir / f".jj-install.{os.getpid()}.tmp"
        try:
            if need_sudo:
                log(f"Sudo permissions required to install to {target_dir}")
                subprocess.run(["sudo", "mkdir", "-p", str(target_dir)], check=True)
                subprocess.run(["sudo", "cp", str(extracted), str(staged)], check=True)
                subprocess.run(["sudo", "chmod", "755", str(staged)], check=True)
                subprocess.run(
                    ["sudo", "mv", "-f", str(staged), str(target_bin)], check=True
                )
            else:
                target_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(extracted, staged)
                os.chmod(staged, 0o755)
                os.replace(staged, target_bin)
        finally:
            staged.unlink(missing_ok=True)

    log("Jujutsu upgraded successfully!")
    subprocess.run([str(target_bin), "--version"], check=False)
    log(f"Binary installed at: {target_bin}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
