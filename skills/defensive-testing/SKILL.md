---
name: defensive-testing
version: "1.0"
description: Standards, sanitization, and structural rules for authoring defensive boundary, input validation, cryptographic integrity, and concurrency regression tests.
---

# Defensive Security & Hardening Testing Standards

When to Apply This Skill

Load and enforce these rules whenever creating, modifying, or auditing test suites that cover:
• Cryptographic integrity and signature verification (HMAC checks, timestamp skew, token expiration).
• Parser robustness and literal string handling (verifying string inputs are never executed as commands).
• Concurrency safety, lock contention, race conditions, and memory stability.

Mandatory Pre-Commit & Generation Rules

1. Named Target VM & Live Reachability Guardrails

Defensive boundary tests MUST NOT run blindly against localhost or unverified hosts. The test runner MUST enforce this exact three-step gate before executing any test payload:
1. Explicit Opt-In Gate: Abort immediately unless RUN_SECURITY_TESTS=1 (or RUN_ADVERSARIAL_TESTS=1) is set in the environment.
2. Named Target VM Resolution: Resolve TARGET_HOST using the project's floating target remote in Jujutsu (never fall back to a hardcoded IP or default public host):
```bash
TARGET_HOST="${TARGET_HOST:-$(target-switch --current 2>/dev/null || ~/Projects/zed-standards/admin/target-switch.sh --current 2>/dev/null || jj --no-pager git remote list | awk '/^target / {print $2}')}"
if [[ -z "${TARGET_HOST}" ]]; then
    echo "ERROR: No named target VM configured. Run 'target-switch <host>' or set TARGET_HOST." >&2
    exit 1
fi
```
3. Live VM Existence & Liveness Check: Verify the named target VM exists, resolves, and is actively reachable over SSH before running tests:
```bash
if ! ssh -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new "${TARGET_HOST}" "true" >/dev/null 2>&1; then
    echo "ERROR: Target VM '${TARGET_HOST}' does not exist or is unreachable via SSH. Aborting." >&2
    exit 1
fi
```
• Zero Hardcoded Infrastructure: Strip all internal hostnames, private LAN IP addresses, real usernames, and fixed system paths from code and docs. Use tempfile (Python) or mktemp -d (Bash) for test directories, and symbolic <sacrificial-vm-host> placeholders in documentation.

2. Cryptographic & Secret Hygiene

• Ephemeral Keys Only: Generate HMAC keys dynamically at runtime using a CSPRNG (e.g., os.urandom(32) or openssl rand -hex 32), or use unmistakably fake dummy constants (e.g., INSECURE_TEST_HMAC_KEY_DO_NOT_USE_00000000).
• Zero Real Secrets: Verify no real tokens, keys, or credentials exist in test fixtures, logs, or version history.

3. Safe Input Canaries

• Harmless Payloads Only: Variable expansion, quote-escaping, and delimiter parsing test inputs MUST use benign, non-destructive canaries.
• Permitted Canary Actions: Canaries may only perform safe local side effects inside the test's isolated temporary directory on ${TARGET_HOST} to prove boundary containment:
	• Creating a marker file (e.g., touch "$TEST_TMPDIR/canary_triggered").
	• Echoing a known detection string to stdout/stderr.
• Prohibited Payloads: Never include destructive commands, privilege escalation attempts, or outbound network calls to external hosts in test strings.

4. Concurrency, Load & Resource Limits

• Bounded Stress Tests: Race condition, lock contention, and memory stability tests must enforce strict upper bounds on worker threads/processes, file descriptors, and execution timeouts so they cannot exhaust resources on the sandbox VM.
• Guaranteed Teardown: All spawned child processes, background listeners, and lock files must be cleaned up via trap (Bash) or try/finally / context managers (Python), even when assertions fail.

5. Naming Conventions & Documentation

• File Naming: Place defensive regression tests under tests/security/. Use hyphens (-) for shell runners, fixtures, and docs, reserving underscores (_) strictly for Python test modules (test_*.py) required by unittest/pytest.
• Required README.md: Ensure tests/security/README.md exists and explicitly states:
	1. The suite consists of defensive regression tests designed exclusively to run against an isolated sandbox VM (<sacrificial-vm-host>).
	2. How to select a target VM (target-switch <sacrificial-vm-host>) and set RUN_SECURITY_TESTS=1 to run the suite.
	3. The defensive invariants verified by the tests.

Pre-Snapshot Verification Checklist

Before finalizing changes or creating a jj snapshot, verify:
• [ ] Running the runner without RUN_SECURITY_TESTS=1 exits non-zero or skips tests cleanly.
• [ ] Running with no target remote / empty TARGET_HOST exits non-zero immediately.
• [ ] Running against a stopped or non-existent TARGET_HOST fails the SSH liveness check and aborts cleanly.
• [ ] No external IPs, real keys, or destructive shell commands appear anywhere in tests/security/.
• [ ] All temporary files and child processes on ${TARGET_HOST} are cleaned up upon completion or failure.
