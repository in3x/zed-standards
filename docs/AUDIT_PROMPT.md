Audit the Z-standards repository as a high-blast-radius shared contract.
Do NOT modify files in this pass; output findings, a patch plan, and exact tests only.

Scope & checks:
1. Symlinked contracts (AGENTS.md & shared skills):
   - Flag contradictory rules, broken relative links, stale CLI/model assumptions, and unredacted secret examples.
   - Verify alignment with defensive standards: timestamped backups before edits, chmod 0600 on secrets, /usr/local/home/ paths, 99-*.conf local overrides, and non-destructive site-conf merges.
2. Diceware & password helpers:
   - Check for non-CSPRNG fallbacks, index/modulo bias, wordlist bounds checks, and any stdout/exception/log leakage of generated secrets.
3. Shared Python UI routines:
   - Check non-TTY/pipe safety, EOFError/KeyboardInterrupt handling, input validation, ANSI/terminal escaping, and separation of formatting vs. I/O.
4. Non-symlinked libraries, .local artifacts & sync scripts:
   - Flag shadowed/stale copies, non-atomic writes, permission resets, missing timeouts, and silent error swallowing.

Required output:
- Prioritized findings table (Severity, File:Line, Category, Root Cause, Concrete Fix).
- Proposed jj change split (keep AGENTS.md/skills separate from Python UI & .local sync fixes).
- Exact unit/contract tests to add before marking each item done.