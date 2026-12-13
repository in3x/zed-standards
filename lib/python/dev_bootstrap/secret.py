#!/usr/bin/env python3
"""Diceware Passphrase Generation & Proof-of-Capture Ceremony Library.

Standard Python library and CLI for generating cryptographically secure
Diceware passphrases, friendly petnames, and interactive verification ceremonies.
"""

from __future__ import annotations

import argparse
import getpass
import os
import secrets
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_WORDLIST = PACKAGE_DIR / "wordlists" / "eff-large-words.txt"

ADJECTIVES = (
    "amber",
    "bold",
    "bright",
    "calm",
    "cedar",
    "clever",
    "crisp",
    "eager",
    "frost",
    "gentle",
    "golden",
    "keen",
    "lunar",
    "noble",
    "quiet",
    "rapid",
    "rustic",
    "silver",
    "solar",
    "subtle",
    "swift",
    "tidal",
    "valiant",
    "vivid",
    "warm",
)

NOUNS = (
    "beacon",
    "canyon",
    "cliff",
    "comet",
    "falcon",
    "fjord",
    "forest",
    "glacier",
    "harbor",
    "haven",
    "island",
    "meadow",
    "orbit",
    "peak",
    "pine",
    "quarry",
    "ridge",
    "river",
    "shadow",
    "spire",
    "summit",
    "tundra",
    "valley",
    "voyage",
    "zephyr",
)


def find_wordlist(custom_path: str | Path | None = None) -> Path | None:
    """Find the first available wordlist file among standard candidate paths."""
    if custom_path:
        p = Path(custom_path).expanduser().resolve()
        if p.is_file():
            return p

    candidates = [
        DEFAULT_WORDLIST,
        Path("/usr/local/share/dict/eff-words.txt"),
        Path("/usr/share/dict/words"),
    ]

    repo_root = os.environ.get("REPO_ROOT")
    if repo_root:
        candidates.insert(
            0, Path(repo_root) / "provisioning/wordlists/eff-large-words.txt"
        )

    for c in candidates:
        if c.is_file():
            return c
    return None


def generate_diceware_passphrase(
    words_count: int = 4,
    digits_count: int = 7,
    wordlist: str | Path | None = None,
) -> str:
    """Generate a cryptographically secure Diceware passphrase (~75+ bits entropy).

    Format: <word>-<word>-<word>-<word>-<xxx>-<xxxx>
    """
    wl_path = find_wordlist(wordlist)
    if wl_path and wl_path.is_file():
        text = wl_path.read_text(encoding="utf-8", errors="replace")
        words = [line.strip().lower() for line in text.splitlines() if line.strip()]
        if words:
            selected_words = [secrets.choice(words) for _ in range(words_count)]
            words_part = "-".join(selected_words)

            raw_digits = "".join(
                str(secrets.randbelow(10)) for _ in range(digits_count)
            )
            if digits_count == 7:
                digits_part = f"{raw_digits[:3]}-{raw_digits[3:]}"
            else:
                digits_part = raw_digits

            return f"{words_part}-{digits_part}" if digits_part else words_part

    # High-entropy fallback if no wordlist is available
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(32))


def generate_friendly_name() -> str:
    """Generate a human-friendly <adjective>-<noun> petname identifier."""
    return f"{secrets.choice(ADJECTIVES)}-{secrets.choice(NOUNS)}"


def proof_of_capture_ceremony(secret: str, label: str = "Credential") -> bool:
    """Run an interactive proof-of-capture security ceremony.

    Forces the operator to confirm having saved the credential, and
    verifies it by requiring re-entry.
    """
    banner_width = 72
    separator = "=" * banner_width

    while True:
        print(f"\n{separator}")
        print(f" [SECURITY CEREMONY] {label.upper()} PROOF-OF-CAPTURE")
        print(separator)
        print(f"\n Generated credential for: {label}\n")
        print(f"   -->   {secret}   <--\n")
        print(" INSTRUCTIONS:")
        print(
            " 1. Copy and store this credential in a password manager or secure vault."
        )
        print(" 2. Type 'captured' or 'got it' when you have safely saved it.")
        print(f"{separator}\n")

        try:
            confirm_input = input("Confirmation: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n[-] Ceremony aborted by operator.", file=sys.stderr)
            return False

        if confirm_input in ("captured", "got it"):
            print("\nProof of capture required:")
            print(f"Please re-type or paste the {label} to verify:")
            try:
                if sys.stdin.isatty():
                    verify_input = getpass.getpass(f"Verify {label}: ").strip()
                else:
                    verify_input = input(f"Verify {label}: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n[-] Ceremony aborted by operator.", file=sys.stderr)
                return False

            if verify_input == secret:
                print(f"\n[OK] {label} successfully verified.\n")
                return True

            print(
                "\n[-] Error: Verification mismatch. Please re-check what you saved and retry."
            )
            try:
                input("Press Enter to try again...")
            except (EOFError, KeyboardInterrupt):
                return False
        else:
            print("\n[-] You must enter 'captured' or 'got it' to proceed.")
            try:
                input("Press Enter to retry...")
            except (EOFError, KeyboardInterrupt):
                return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Diceware Passphrase Generation & Proof-of-Capture Ceremony",
    )
    parser.add_argument(
        "-w", "--words", type=int, default=4, help="Number of words (default: 4)"
    )
    parser.add_argument(
        "-d", "--digits", type=int, default=7, help="Number of digits (default: 7)"
    )
    parser.add_argument(
        "--wordlist", type=str, default=None, help="Path to custom wordlist"
    )

    subparsers = parser.add_subparsers(dest="command")

    # diceware subcommand
    diceware_p = subparsers.add_parser(
        "diceware", help="Generate a Diceware passphrase"
    )
    diceware_p.add_argument(
        "-w", "--words", type=int, default=4, help="Number of words (default: 4)"
    )
    diceware_p.add_argument(
        "-d", "--digits", type=int, default=7, help="Number of digits (default: 7)"
    )
    diceware_p.add_argument(
        "--wordlist", type=str, default=None, help="Path to custom wordlist"
    )

    # petname subcommand
    subparsers.add_parser(
        "petname", help="Generate a friendly <adjective>-<noun> petname"
    )

    # ceremony subcommand
    ceremony_p = subparsers.add_parser(
        "ceremony", help="Run interactive proof-of-capture ceremony"
    )
    ceremony_p.add_argument("secret", help="Secret to verify")
    ceremony_p.add_argument(
        "label", nargs="?", default="Credential", help="Credential label"
    )

    # generate-and-confirm subcommand
    gen_conf_p = subparsers.add_parser(
        "generate-and-confirm",
        help="Generate Diceware passphrase and immediately run ceremony",
    )
    gen_conf_p.add_argument(
        "label", nargs="?", default="Credential", help="Credential label"
    )
    gen_conf_p.add_argument(
        "-w", "--words", type=int, default=4, help="Number of words (default: 4)"
    )
    gen_conf_p.add_argument(
        "-d", "--digits", type=int, default=7, help="Number of digits (default: 7)"
    )
    gen_conf_p.add_argument(
        "--wordlist", type=str, default=None, help="Path to custom wordlist"
    )

    args = parser.parse_args()

    if not args.command or args.command == "diceware":
        words = getattr(args, "words", 4)
        digits = getattr(args, "digits", 7)
        wl = getattr(args, "wordlist", None)
        print(generate_diceware_passphrase(words, digits, wl))
        return 0

    if args.command == "petname":
        print(generate_friendly_name())
        return 0

    if args.command == "ceremony":
        ok = proof_of_capture_ceremony(args.secret, args.label)
        return 0 if ok else 1

    if args.command == "generate-and-confirm":
        pw = generate_diceware_passphrase(args.words, args.digits, args.wordlist)
        ok = proof_of_capture_ceremony(pw, args.label)
        if ok:
            print(pw)
            return 0
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
