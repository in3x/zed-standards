# Z-Standards Repository Audit — Findings, Patch Plan, Required Tests

- **Mode**: STRICTLY READ-ONLY audit per `docs/AUDIT_PROMPT.md`. No source files, `AGENTS.md`, or skills were modified. This file is the only artifact written.
- **Repo state at audit time**: working copy `@` = `yrzmppss` (only uncommitted change: `A docs/AUDIT_PROMPT.md`); parent `wxnlswou` on `main`.
- **Scope covered**: (1) symlinked contracts (`AGENTS.md`, `.agents/skills/`), (2) diceware/password helpers (`lib/python/dev_bootstrap/secret.py`, `lib/sh/lib-secret.sh`), (3) shared Python UI (`lib/python/dev_bootstrap/site_profile.py`, `secret.py` ceremony), (4) non-symlinked libs, `.local` artifacts and sync scripts (`lib/sh/*`, `admin/*`, `install.py`, `to-be-deleted/`).

## Verified-clean items (no action needed)

- Python secret generation is CSPRNG-only: `secrets.choice` / `secrets.randbelow` / `secrets.token_urlsafe` (`secret.py:116,120,131`; `site_profile.py` `generate_secret_token`). No `random` module, no `$RANDOM`, no index/modulo bias anywhere (grep-verified). The `lib-secret.sh:31` emergency fallback reads `/dev/urandom` (CSPRNG) — not a non-CSPRNG fallback.
- `admin/jj-install.py` uses `tarfile.extractall(..., filter="data")` (path-traversal-safe) and all network calls have timeouts (`urlopen(timeout=...)`, `curl -m 10` in `lib-telemetry.sh`, `curl --max-time 1` in `target-switch.sh:150`).
- Wordlist is the full EFF-large 7776 entries (`lib/python/dev_bootstrap/wordlists/eff-large-words.txt`).
- Python menu (`site_profile.py:56`) correctly refuses non-TTY stdin; ceremony main loop catches `EOFError`/`KeyboardInterrupt` (`secret.py:163,175,186,192`).
- `AGENTS.md` naming/`jj`/link-format rules are internally consistent; `package-scaffolding` consistently uses `/opt/<project>/` + `/usr/local/bin` symlinks (no `/usr/local/home` paths exist anywhere — verified by grep).

## Prioritized findings

| # | Severity | File:Line | Category | Root Cause | Concrete Fix |
|---|----------|-----------|----------|------------|--------------|
| 1 | Critical | `lib/python/dev_bootstrap/secret.py:236-243,274` + `lib/sh/lib-secret.sh:52,54` | Secret leakage via argv | `ceremony <secret>` takes the secret as a CLI positional, passed through the bash wrapper as `diceware ceremony "${secret}"` → secret visible in `ps` output and shell history | Remove the `secret` positional; read the secret via `getpass`/`stdin`/env (e.g. `DICEWARE_SECRET` or prompt). Update `lib-secret.sh` to pipe it via stdin, never argv |
| 2 | Critical | `lib/python/dev_bootstrap/site_profile.py:314-315` | chmod 0600 after write (TOCTOU) | `target_config.write_text(rendered)` creates the secret-bearing config with default umask (typically 0644), then `os.chmod(..., 0o600)` — world-readable window + secrets on disk before chmod | Create with `os.open(path, O_WRONLY\|O_CREAT\|O_TRUNC, 0o600)` or write temp file + chmod 0600 + `os.replace` (atomic) |
| 3 | High | `lib/sh/lib-secret.sh:20,27` | Silent error swallowing | `"${args[@]}"` / `python3 ...` followed by unconditional `return 0` masks CLI failure → caller captures an **empty secret with exit status 0** | Let the command's exit status propagate (drop `return 0`, or `return $?`) and fail loudly on empty output |
| 4 | High | `lib/sh/lib-deploy.sh:32-33` | Permission reset on unchanged files | `[UNCHANGED]` path still runs `chmod "$mode"` (default 0644) + `chown` on the existing dest → silently loosens a 0600 secret file to 0644 | Only chmod/chown on the CREATED/UPDATED paths (lines 50, 70); on UNCHANGED, verify mode and warn instead of forcing it |
| 5 | High | `lib/sh/lib-deploy.sh:41,49,69` | Non-atomic write, no backup | `cp "$src" "$dest"` overwrites in place; no timestamped backup before overwrite (violates the timestamped-backup defensive standard); `read` prompt has no TTY check | Write to `dest.tmp.$$` in same dir + `mv` (atomic); create `dest.bak.<UTC timestamp>` before overwrite; require `--yes` flag or TTY for the prompt |
| 6 | High | `skills/hypervisor-doc-pattern/SKILL.md:111-118` | Unredacted private infrastructure in committed docs | The "Prohibited Antipattern" column embeds real values (`192.168.21.99`, `192.168.21.12`, `192.168.21.1`, `192.168.21.106`, `192.168.21.0/24`, `thyme`, `doombox`) — violates the skill's own §5 rule and AGENTS.md's zero-hardcoded-infra rule | Replace with clearly fake placeholders (e.g. `203.0.113.10` TEST-NET-3, `<example-host>`) |
| 8 | High | `lib/python/dev_bootstrap/secret.py:153,281` and `:171-174` | Secret printed to stdout when piped | Ceremony prints the secret to stdout and `generate-and-confirm` re-prints it; when stdout is a pipe/file the secret lands in logs/redirects silently. Non-TTY verify path uses echoing `input()` | Require `sys.stdout.isatty()` (or an explicit `--force`) before printing the secret; on non-TTY, write secret only to stderr via getpass prompt or refuse |
| 9 | Medium | `lib/python/dev_bootstrap/secret.py:102-131,77-99` | Missing input validation / wordlist bounds | No validation of `words_count`/`digits_count` (0 or negative → malformed output like `-123-4567`); no minimum wordlist-size check (a 3-word list silently yields weak passphrases); wordlist entries containing `-` (the bundled EFF list has `drop-down`, `felt-tip`, `t-shirt`, `yo-yo` at lines 2009/2528/6640/7748) collide with the `-` separator; `find_wordlist` honors `$REPO_ROOT` env and falls back to `/usr/share/dict/words` | Validate `words_count >= 1`, `digits_count >= 0` (raise `ValueError`); require wordlist ≥ 7776 entries (or explicit `--min-words`); skip/reject words containing `-`; drop the `REPO_ROOT` env lookup and the `/usr/share/dict/words` fallback |
| 10 | Medium | `lib/python/dev_bootstrap/site_profile.py:334` | Non-atomic, unbacked-up merge write | Run-N merge overwrites the site config via `write_text` with no timestamped backup and no temp+rename | Backup to `target.bak.<timestamp>`, write temp, `os.replace`; preserve 0600 mode |
| 11 | Medium | `lib/python/dev_bootstrap/site_profile.py:90-98,295-299` + `:40` | UI robustness / hardcoded default | `input()` for the new-site prompt is not wrapped in `try/except (EOFError, KeyboardInterrupt)` (raw traceback, unlike the menu loop); `resolve_or_create_site` mkdirs `site-conf/` even on `--dry-run`/error paths; domain prompt unwrapped; fallback domain hardcoded to `<site>.dc.paradigm-works.com` (line 299) | Wrap all `input()` calls; skip `mkdir` under `--dry-run`; remove the hardcoded `dc.paradigm-works.com` default (require `--domain` or prompt on TTY) |
| 12 | Medium | `lib/sh/lib-site.sh:42,87,94`, `admin/target-switch.sh:194,206` | Non-TTY/pipe unsafety in bash menus | `read -rp` with no `[[ -t 0 ]]` check: piped stdin is silently consumed as a selection; EOF under `set -euo pipefail` aborts with no message. The Python twin (`site_profile.py:56`) handles this correctly — the two implementations of the same contract diverge | Mirror the Python behavior: if `! [[ -t 0 ]]`, error out demanding the CLI arg (add `--yes` escape hatch for automation) |
| 13 | Medium | `admin/target-switch.sh:139-153` | Insecure shared /tmp cache | Fixed predictable path `/tmp/jj-latest-tag.cache` written via `echo >` (symlink-attack / cache-poisoning target in shared /tmp, non-atomic) | Use `mktemp` or `$XDG_CACHE_HOME/...` with mode 0600 and atomic rename |
| 14 | Medium | `admin/dependencies.sh:229,258` (+ `:219-220,239-240`) | Predictable temp dir; silenced sudo failures | `TMP_VENV="/tmp/vmp-pip-bootstrap-$$"` is predictable (venv populated by `python3 -m venv` in attacker-writable path, then `rm -rf`); `sudo apt ... >/dev/null 2>&1 \|\| true` hides failures | `TMP_VENV="$(mktemp -d)"` with trap cleanup; surface apt failure messages |
| 15 | Medium | `admin/jj-install.py:150-175` | No integrity verification; non-atomic install | Downloaded jj tarball is installed with no SHA256/signature check (HTTPS only); `sudo cp` / `shutil.copy2` overwrite the live binary in place | Fetch the release `checksums.txt` / `.sha256` asset and verify before install; install via temp file + atomic `mv` |
| 16 | Medium | Stale CLI references: `README.md:301-302`, `docs/design.md:94,98,102,161,174,187-195,205,216,222`, `.gitignore:4`, `admin/host-bootstrap.sh:69,224`; stale copies tracked in `to-be-deleted/install.sh`, `to-be-deleted/jj-install.sh` | Stale CLI assumptions / shadowed copies | Docs and even `host-bootstrap.sh:224` (prints `${REPO_ROOT}/install.sh --project .`, which does not exist) reference `install.sh`/`admin/jj-install.sh`; canonical files are `install.py`/`admin/jj-install.py`. `PROBLEMS-FOR-FUTURE-ME.md` already tracks deleting `to-be-deleted/` | Update all references to `install.py`/`jj-install.py`; fix the printed command in `host-bootstrap.sh:224`; delete `to-be-deleted/` once the trigger criteria are met |
| 17 | Medium | `skills/site-conf-pattern/SKILL.md` `merge_profile` heredoc (lines ~100-125) | Canonical example is a silent no-op + would drop comments | The Run-N example merges into an in-memory dict and prints "Merged N keys" but **never writes the file back**; had it written via `tomllib`, comments would be lost (contradicting `toml-config-pattern`'s comment-preservation promise) | Fix the example to write back via a comment-preserving merge (tomlkit) with backup; align with the real `site_profile.py` INI merger |
| 18 | Low | `install.py:282-285`; `admin/host-bootstrap.sh:~150-165`; `skills/script-conventions/SKILL.md` §5 example | No timestamped backup before dotfile/config edits | `install.py` backs up global AGENTS.md to fixed-name `AGENTS.md.bak` (overwrites previous backup); `host-bootstrap.sh` appends the loader to `~/.bashrc` with **no backup at all**; the script-conventions example also lacks a backup step — all contradict the timestamped-backup defensive standard | Use `<file>.bak.<UTC-timestamp>` in `install.py`; add a timestamped `~/.bashrc.bak.<ts>` in `host-bootstrap.sh` and in the skill example |
| 19 | Low | `skills/repo-logs/SKILL.md:14` | Broken case-sensitive path | References `~/Projects/zed-standards/agents.md`; the tracked file is `AGENTS.md` | Fix to `AGENTS.md` |
| 20 | Low | `skills/jj-workflow/SKILL.md:1-64` | Duplicated/stale copy | The entire SKILL.md (frontmatter + body) appears twice verbatim (two `name: jj-workflow` blocks at lines 1 and 33) | Dedupe to a single copy |
| 21 | Low | `lib/sh/lib-secret.sh:31` | Silent empty-output fallback | `tr -dc ... </dev/urandom 2>/dev/null \| head -c 32` silences errors; can emit an empty string with success status when pipefail is absent | Check output length == 32, else `return 1` with a stderr message |
| 22 | Low | `lib/sh/lib-deploy.sh:83`; `admin/host-bootstrap.sh:180`, `install.py:234`; `admin/target-switch.sh:246+` ssh strings | Misc hygiene | `ln -sf` into an existing real directory nests the link; `.pth` writes are non-atomic; remote ssh command strings interpolate `$REMOTE_PATH`/`$BOOKMARK` inside single quotes (break on `'`) and later ssh calls lack `ConnectTimeout` | Guard `[[ -d $link && ! -L $link ]]`; write `.pth` via temp+rename; use `ssh -o ConnectTimeout=5` everywhere and pass remote vars via env, not quoting |
| 23 | Low | `site-conf-pattern` vs `docs/implemented-updates-notify.md:53` | Gap: no 99-*.conf override rule | `99-local.conf` drop-in ordering is only mentioned in one implemented doc; no skill codifies `99-*.conf` local-override precedence for site-conf merges | Add a short "local overrides via `99-*.conf`" rule to `site-conf-pattern` |
| 24 | Low | repo root | Untracked build artifacts | `__pycache__/install.cpython-314.pyc` (stale compiled `install.py`) and `.ruff_cache/` exist on disk; `.ruff_cache/` is not in `.gitignore` (only saved by global excludes) | Add `.ruff_cache/` to `.gitignore`; leave `__pycache__/` (already ignored) |

## Proposed `jj` change split

Keep contract/skill edits separate from code fixes, per the audit prompt. All changes land in WSL on this repo only; nothing is pushed.

1. **`jj` change A — contracts & skills (AGENTS.md + `skills/` + `.agents/skills/` only)**
   - Findings 6, 7, 17, 19, 20, 23 (and the `script-conventions` §5 backup tweak from 18).
   - Add missing `.agents/skills/` symlinks (`jj-workflow`, `ruff-linting`, `repo-logs`, `vm-provisioner-pattern`); redact IPs in `hypervisor-doc-pattern`; dedupe `jj-workflow`; fix `repo-logs` path; fix `site-conf-pattern` merge example; document `99-*.conf`.
2. **`jj` change B — docs & housekeeping (`README.md`, `docs/`, `.gitignore`, `to-be-deleted/`)**
   - Finding 16 (+ 24): repair every `install.sh`/`jj-install.sh` reference to `install.py`/`jj-install.py`; add `.ruff_cache/` to `.gitignore`; remove `to-be-deleted/` once its PROBLEMS-FOR-FUTURE-ME trigger is confirmed.
3. **`jj` change C — Python secret/UI library (`lib/python/dev_bootstrap/secret.py`, `site_profile.py`)**
   - Findings 1 (Python side), 2, 8, 9, 10, 11: argv-secret removal, atomic 0600 writes, TTY-guarded secret printing, input/wordlist validation, timestamped backups, EOF handling, drop hardcoded domain.
4. **`jj` change D — shell libs & admin/sync scripts (`lib/sh/*`, `admin/*`, `install.py`)**
   - Findings 1 (bash side), 3, 4, 5, 12, 13, 14, 15, 18 (host-bootstrap/install.py parts), 21, 22.
5. **`jj` change E — tests (`tests/`)**
   - Add the contract/unit tests below; run `/home/eric/.local/bin/ruff check .` and `python3 -m unittest discover -s tests -v` before each change is marked done.

Sequence: A and B first (pure docs/links, zero runtime risk), then C, then D, then E runs green across all.

## Required tests to add before marking items done

`tests/test_secret.py` (new; `unittest`, stdlib only):
1. `test_passphrase_format_and_wordlist_membership`: generate 500 passphrases (default 4 words/7 digits); assert regex `^([a-z]+-){3}[a-z]+-[0-9]{3}-[0-9]{4}$` and every word ∈ wordlist set.
2. `test_csprng_only`: `monkeypatch`-style (`unittest.mock.patch`) `random.choice`/`random.randbelow` to raise; generation must still succeed; assert module never imports `random` (source scan).
3. `test_invalid_counts_rejected`: `words_count` in {0, -1} or `digits_count` < 0 → `ValueError`.
4. `test_wordlist_bounds`: custom wordlist with 3 words → `ValueError` (below min); wordlist containing a hyphenated entry → entry skipped or error; missing wordlist → fallback path only, never `/usr/share/dict/words` (assert `find_wordlist()` returns `None` when env `REPO_ROOT` points at a dir without wordlists — env lookup removed).
5. `test_ceremony_secret_not_in_argv`: inspect the argparse parser — no `secret` positional on `ceremony`; `main(["ceremony", ...])` with any secret-looking argv must not consume it as the secret.
6. `test_ceremony_non_tty_never_prints_secret`: run `proof_of_capture_ceremony` with `sys.stdout.isatty()` patched `False`; assert captured stdout/stderr never contains the secret value; with `isatty()` `True` and scripted `input`/`getpass` (mock), assert `True` on correct re-entry, `False` on EOF and on `KeyboardInterrupt` (no traceback).
7. `test_generate_and_confirm_no_echo_on_pipe`: `generate-and-confirm` with non-TTY stdout must not print the passphrase to stdout.

`tests/test_site_profile.py` (new):
8. `test_greenfield_mode_is_0600_and_atomic`: run `main([site, "-t", tpl, "-s", tmp, "--domain", "example.test"])`; assert `oct(os.stat(target).st_mode)[-3:] == "600"`; additionally patch `pathlib.Path.write_text` to raise → `main` must still succeed (proves temp-file + `os.replace` path, no write-then-chmod).
9. `test_merge_is_non_destructive_and_backed_up`: template INI with `[s] k=default`; site file with `k=custom` + a comment line; run merge twice → second run adds nothing; custom value and comment preserved; a `*.bak.<timestamp>` sibling with the pre-merge content exists.
10. `test_non_tty_requires_cli_site`: `main(["-t", tpl, "-s", tmp])` with `sys.stdin.isatty()` → `False` exits 1 and prints the site list to stderr; no prompt on stdin.
11. `test_invalid_site_id_rejected`: site `"../etc"` → exit 1, no directory created.
12. `test_eof_on_new_site_prompt_clean_exit`: mock `input` to raise `EOFError` at the new-site-ID prompt → clean exit (no traceback).
13. `test_dry_run_writes_nothing`: `--dry-run` on a fresh `-s` dir → directory and files not created.
14. `test_no_hardcoded_domain_default`: fresh profile without `--domain` on non-TTY → error requiring `--domain` (no `paradigm-works` string anywhere in output/source — grep test).

`tests/test_shell_libs.sh` (bash contract tests, run via `bash tests/test-shell-libs.sh`):
15. `test_lib_secret_failure_propagates`: stub `diceware` on PATH that exits 1 → `generate_diceware_passphrase` returns non-zero and prints nothing.
16. `test_lib_secret_no_argv_secret`: stub `diceware` records its argv to a file; after `proof_of_capture_ceremony "s3cr3t"` assert the recorded argv does not contain `s3cr3t`.
17. `test_urandom_fallback`: with a PATH lacking `diceware`/`python3`, output is exactly 32 chars of `[A-Za-z0-9_-]`; simulate read failure → non-zero exit, empty output.
18. `test_install_file_safely_preserves_mode_on_unchanged`: dest with mode 0600, src identical → after call, mode still 0600.
19. `test_install_file_safely_backup_and_atomic`: dest differs, answer `y` via stdin → timestamped `*.bak.*` exists with original bytes; dest equals src; temp files cleaned up.
20. `test_install_file_safely_non_tty_requires_flag`: stdin not a TTY, no `--yes` → exit 1 and dest untouched.
21. `test_resolve_site_non_tty`: `lib-site.sh` `resolve_site` with no arg and non-TTY stdin → exit 1 with usage on stderr; with arg → echoes site, never prompts.
22. `test_target_switch_cache_safe`: with `HOME` pointed at a tmp dir, cache file lives under `$XDG_CACHE_HOME` (or mktemp) with mode 0600, never the fixed `/tmp/jj-latest-tag.cache`; EOF on menu → exit 1, no hang.

`tests/test_jj_install.py`:
23. `test_checksum_verified_before_install`: mock the download to return a tarball and a checksums asset; wrong checksum → aborts before any file is written to the target dir; correct checksum → installs via temp+rename (target bin never observed in a partial state — assert install used `os.replace`).

Docs/contract tests (`tests/test_docs_contract.py` or a CI shell step):
24. `test_agents_skill_links_resolve`: every `](.agents/skills/...)` target in `AGENTS.md` exists on disk.
25. `test_no_private_infra_in_docs`: grep `AGENTS.md`, `README.md`, `docs/`, `skills/` for `192.168.`, `10.`, `172.1[6-9]|2[0-9]|3[01].`, and known hostnames (`lake`, `pond`, `monk8`, `thyme`, `doombox`) outside explicitly-approved example contexts → zero hits (allow only `<...>` symbolic names and TEST-NET ranges).
26. `test_no_stale_installer_names`: grep for `install\.sh` / `jj-install\.sh` outside `to-be-deleted/` and `PROBLEMS-FOR-FUTURE-ME.md` → zero hits.
27. `test_wordlist_contract`: 7776 lines, all matching `^[a-z]+$`.
28. `test_skills_frontmatter_unique`: each `skills/*/SKILL.md` contains exactly one `^name:` line.

---
*Audit performed read-only; findings above are proposals only — no `jj` changes were described, recorded, or pushed.*
