# Standards Evaluation & Implemented Changes: updates-notify

## 1. Executive Summary

`updates-notify` provides fleet-wide automated security updates, unattended upgrade hooks, and conditional reboot orchestration across Ubuntu 22.04+ and RHEL 9+ systems (Python 3.9+ baseline).

The control plane has been modernized from legacy Bash networking and cryptography scripts into a zero-dependency, pure Python 3.9+ standard library package (`updates_notify/`) packaged into a standalone executable zipapp (`/usr/local/libexec/updates-notify.pyz`). Operational host-level runners remain thin, audited Bash scripts with kernel concurrency locks and backward-compatible wrappers.

---

## 2. Standards Compliance & Architecture

| Area | Architecture & Implementation | Standard Reference |
| :--- | :--- | :--- |
| **Control Plane Migration** | Stateful networking, HMAC signing/verification, and config parsing migrated to Python 3.9+ (`updates_notify/`) | Python Script Conventions |
| **Standalone Packaging** | Packaged into an executable zipapp (`updates-notify.pyz`) via `python3 -m zipapp` without third-party pip dependencies | Package Scaffolding |
| **Package Hierarchy & Symlinks** | Self-contained `/opt/updates-notify/` (`bin/`, `libexec/`) with `/usr/local/bin` entrypoint symlinks and SELinux `restorecon` | Package Scaffolding |
| **Backward Compatibility** | Existing entrypoints (`remote-update-listener.sh`, `generate-topic.sh`, `common-telemetry.sh`) maintained as thin wrappers in `scripts/`, installed to `/opt/updates-notify/bin/` and symlinked into `/usr/local/bin/` | Safe Operations |
| **Concurrency Locks** | `apply-all-updates.sh` and `conditional-reboot.sh` enforce non-blocking kernel locks via `flock -n 9` on `/run/*.lock` | Script Conventions |
| **Cryptographic Security** | Single-pass in-memory HMAC-SHA256 (`hmac.new()` & `hmac.compare_digest()`), persistent replay nonces (`/var/lib/updates-notify/consumed_nonces.json`, `0600`), and fail-closed `NTFY_VALID_USER` ACL | Security Invariants |
| **Dual-Key Secret Rotation** | Routine rotation with 24h grace window (`--rotate-secret`) and immediate lockout with nonce cache flush (`--rotate-emergency`) | Zero-Downtime Operations |
| **Failure Quarantine & Diagnostics** | Unit crash notifier (`systemd-failure-notify.sh`) enforces a 600s per-unit cooldown, attaches last 10 lines of `journalctl`, and isolates non-package crashes from `/run/package-update.failed` | Resilience & Observability |
| **Platform Provisioning Libraries** | `lib-telemetry.sh` (renamed functions to avoid runtime collision, token hidden from `/proc`), `lib-site.sh` (regex traversal guard and `mapfile`), `lib-cidata.sh` (array execution and error logging), `lib-secret.sh` (safe 32-char alphanumeric fallback) | Platform Libraries |

---

## 3. Repository Layout

```text
updates-notify/
├── deploy.sh                      # Unified root installer with ensure_python_dependencies preflight
├── runners/                       # OS Execution Layer (Bash) -> installed to /opt/updates-notify/bin/
│   ├── apply-all-updates.sh       # Full non-interactive package upgrade runner with flock lock
│   ├── conditional-reboot.sh      # Reboot checks, maintenance window, exact process matching, flock lock
│   ├── check-updates.sh           # Daily pending package scan and action button dispatcher
│   ├── pending-updates-digest.sh  # Weekly digest notifier
│   ├── post-boot-notify.sh        # Startup confirmation telemetry dispatcher
│   ├── systemd-failure-notify.sh  # Service failure dispatcher with 600s cooldown & journal logs
│   ├── build-zipapp.sh            # Automated builder for dist/updates-notify.pyz
│   ├── common-telemetry.sh        # Backward-compatible wrapper delegating to updates-notify.pyz
│   ├── remote-update-listener.sh  # Backward-compatible wrapper delegating to updates-notify.pyz listen
│   └── generate-topic.sh          # Backward-compatible wrapper delegating to updates-notify.pyz topic
├── src/
│   └── updates_notify/            # Control Plane (Python 3.9+ pure standard library package)
│       ├── __init__.py            # Package version declaration (2.0.0)
│       ├── cli.py                 # Unified CLI entrypoint (listen, notify, hc, action-btn, topic)
│       ├── config.py              # Inert config parser (validates 0600 and root ownership without source)
│       ├── crypto.py              # Single-pass HMAC-SHA256, 24h rotation window, persistent NonceStore
│       ├── listener.py            # Streaming ntfy JSON daemon with fail-closed ACL & async worker lock
│       ├── telemetry.py           # urllib.request ntfy and Healthchecks dispatcher
│       └── topic_manager.py       # Structured topic and fleet secret generation/rotation engine
├── conf/                          # Configuration templates & examples
│   └── 99-local.conf.example      # Node configuration template
├── apt/apt.conf.d/                # Debian/Ubuntu unattended-upgrades local overrides
├── dnf/                           # RHEL/CentOS DNF automatic local overrides
├── units/                         # Canonical systemd service and timer definitions
│   ├── check-updates.service / .timer
│   ├── conditional-reboot.service / .timer
│   ├── failure-notification@.service
│   ├── pending-updates-digest.service / .timer
│   ├── post-boot-notify.service
│   └── remote-update-listener.service
└── tests/                         # Automated security and regression test suite
    └── test_security.py           # 15 unit tests (config security, HMAC, replay, ACL, unsigned rejection)
```

---

## 4. Verification

- All shell scripts passed `bash -n` syntax validation.
- All systemd units and timers passed `systemd-analyze verify`.
- Python unit test suite passed: 15/15 unit tests running via `python3 -m unittest discover -s tests`.
- Executable zipapp verified: `./dist/updates-notify.pyz --version` outputs `updates-notify 2.0.0`.
