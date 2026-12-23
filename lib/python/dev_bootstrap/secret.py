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
from collections.abc import Sequence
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
    """Find the first available wordlist file among standard candidate paths.

    Only deterministic, package-local or system-dict locations are consulted.
    No environment-variable lookups (zero-magic) and no generic
    ``/usr/share/dict/words`` fallback that could silently yield weak lists.
    """
    if custom_path:
        p = Path(custom_path).expanduser().resolve()
        if p.is_file():
            return p

    candidates = [
        DEFAULT_WORDLIST,
        Path("/usr/local/share/dict/eff-words.txt"),
    ]

    for c in candidates:
        if c.is_file():
            return c
    return None


def generate_diceware_passphrase(
    words_count: int = 4,
    digits_count: int = 7,
    wordlist: str | Path | None = None,
    min_words: int = 7776,
) -> str:
    """Generate a cryptographically secure Diceware passphrase (~75+ bits entropy).

    Format: <word>-<word>-<word>-<word>-<xxx>-<xxxx>

    Raises ValueError on invalid counts or an undersized wordlist.
    """
    if words_count < 1:
        raise ValueError(f"words_count must be >= 1, got {words_count}")
    if digits_count < 0:
        raise ValueError(f"digits_count must be >= 0, got {digits_count}")

    wl_path = find_wordlist(wordlist)
    if wl_path and wl_path.is_file():
        text = wl_path.read_text(encoding="utf-8", errors="replace")
        entries = [line.strip().lower() for line in text.splitlines() if line.strip()]
        if len(entries) < min_words:
            raise ValueError(
                f"Wordlist at {wl_path} has {len(entries)} entries; "
                f"minimum is {min_words} (use --min-words to override)."
            )
        # Words containing '-' collide with the passphrase separator; skip them.
        words = [w for w in entries if "-" not in w]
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
        if sys.stdout.isatty():
            print(f"   -->   {secret}   <--\n")
        else:
            # Never leak the secret into pipes, redirects, or logs.
            print("   -->   [secret hidden: stdout is not a TTY]   <--\n")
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
                # getpass on all paths: never echo the secret back to the terminal.
                verify_input = getpass.getpass(f"Verify {label}: ").strip()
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


def main(argv: Sequence[str] | None = None) -> int:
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
    parser.add_argument(
        "--min-words",
        type=int,
        default=7776,
        help="Minimum required wordlist entries (default: 7776)",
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
    diceware_p.add_argument(
        "--min-words",
        type=int,
        default=7776,
        help="Minimum required wordlist entries (default: 7776)",
    )

    # petname subcommand
    subparsers.add_parser(
        "petname", help="Generate a friendly <adjective>-<noun> petname"
    )

    # ceremony subcommand
    # NOTE: the secret is NEVER taken as a CLI argument (it would leak via
    # `ps` and shell history). It is read from DICEWARE_SECRET or prompted.
    ceremony_p = subparsers.add_parser(
        "ceremony", help="Run interactive proof-of-capture ceremony"
    )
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
    gen_conf_p.add_argument(
        "--min-words",
        type=int,
        default=7776,
        help="Minimum required wordlist entries (default: 7776)",
    )

    args = parser.parse_args(argv)

    if not args.command or args.command == "diceware":
        words = getattr(args, "words", 4)
        digits = getattr(args, "digits", 7)
        wl = getattr(args, "wordlist", None)
        min_words = getattr(args, "min_words", 7776)
        try:
            print(generate_diceware_passphrase(words, digits, wl, min_words))
        except ValueError as exc:
            print(f"[-] Error: {exc}", file=sys.stderr)
            return 1
        return 0

    if args.command == "petname":
        print(generate_friendly_name())
        return 0

    if args.command == "ceremony":
        secret = os.environ.get("DICEWARE_SECRET")
        if not secret:
            if sys.stdin.isatty():
                try:
                    secret = getpass.getpass(
                        f"Enter the {args.label} to verify: "
                    )
                except (EOFError, KeyboardInterrupt):
                    print("\n[-] Aborted by operator.", file=sys.stderr)
                    return 1
            if not secret:
                print(
                    "[-] Error: set DICEWARE_SECRET or run interactively; "
                    "the secret is never accepted as a CLI argument.",
                    file=sys.stderr,
                )
                return 1
        ok = proof_of_capture_ceremony(secret, args.label)
        return 0 if ok else 1

    if args.command == "generate-and-confirm":
        try:
            pw = generate_diceware_passphrase(
                args.words, args.digits, args.wordlist, args.min_words
            )
        except ValueError as exc:
            print(f"[-] Error: {exc}", file=sys.stderr)
            return 1
        ok = proof_of_capture_ceremony(pw, args.label)
        if ok:
            if sys.stdout.isatty():
                print(pw)
            else:
                # Never write the passphrase to a pipe/redirect/log.
                print(
                    "[+] Verified. Passphrase not printed: stdout is not a TTY.",
                    file=sys.stderr,
                )
            return 0
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
