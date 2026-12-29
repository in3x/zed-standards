"""Isolated CLI tests for the global site-profile executable."""

import os
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "lib" / "python" / "dev_bootstrap" / "site_profile.py"


def mode_of(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


class SiteProfileCliTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.repo = self.root / "checkout" / "demo"
        self.repo.mkdir(parents=True)
        (self.repo / ".git").mkdir()
        self.conf = self.repo / "conf"
        self.conf.mkdir()
        (self.conf / "demo.conf").write_text(
            'title = "template"\n[server]\nhost = "default"\nport = 80\n',
            encoding="utf-8",
        )
        (self.conf / "secrets.toml").write_text(
            'api_token = "REPLACE_ME"\n', encoding="utf-8"
        )
        self.env = os.environ.copy()
        self.env["HOME"] = str(self.home)

    def run_cli(
        self, *args: str, cwd: Path | None = None
    ) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=cwd or self.repo,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )

    def assert_success(self, result: subprocess.CompletedProcess) -> None:
        self.assertEqual(
            result.returncode,
            0,
            msg=f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}",
        )

    def test_help_does_not_require_repository_discovery(self):
        outside = self.root / "outside"
        outside.mkdir()

        result = self.run_cli("--help", cwd=outside)

        self.assert_success(result)
        self.assertIn("--template", result.stdout)
        self.assertIn("--secrets-file", result.stdout)

    def test_auto_discovery_and_template_override(self):
        (self.conf / "other.conf").write_text('title = "other"\n', encoding="utf-8")
        nested = self.repo / "one" / "two"
        nested.mkdir(parents=True)

        discovered = self.run_cli("auto", cwd=nested)
        overridden = self.run_cli(
            "--template", "conf/other.conf", "custom", cwd=self.repo
        )

        self.assert_success(discovered)
        self.assert_success(overridden)
        profile_root = self.home / ".config" / "demo" / "site-conf"
        self.assertTrue((profile_root / "auto" / "demo.conf").is_file())
        self.assertFalse((profile_root / "auto" / "other.conf").exists())
        self.assertTrue((profile_root / "custom" / "other.conf").is_file())
        self.assertFalse((profile_root / "custom" / "demo.conf").exists())
        self.assertFalse((self.repo / "site-conf").exists())

    def test_exact_profile_and_secret_overrides(self):
        profile_root = self.root / "external-profiles"
        secret_file = self.root / "external-secrets" / "custom.toml"

        initialized = self.run_cli(
            "--site-conf",
            str(profile_root),
            "--secrets-file",
            str(secret_file),
            "prod",
        )
        validated = self.run_cli(
            "--site-conf",
            str(profile_root),
            "--secrets-file",
            str(secret_file),
            "--validate",
            "prod",
        )

        self.assert_success(initialized)
        self.assert_success(validated)
        self.assertTrue((profile_root / "prod" / "demo.conf").is_file())
        self.assertTrue(secret_file.is_file())
        self.assertEqual(mode_of(secret_file), 0o600)
        self.assertEqual(mode_of(secret_file.parent), 0o700)
        self.assertFalse(
            (self.home / ".config" / "demo" / "secrets" / "prod.toml").exists()
        )

    def test_editor_reapplies_secret_permissions(self):
        self.assert_success(self.run_cli("prod"))
        editor = self.root / "editor.sh"
        editor.write_text(
            '#!/bin/sh\nchmod 0777 "$1"\nchmod 0777 "$(dirname "$1")"\n',
            encoding="utf-8",
        )
        editor.chmod(0o755)
        self.env["EDITOR"] = str(editor)
        secret = self.home / ".config" / "demo" / "secrets" / "prod.toml"

        result = self.run_cli("--secrets", "prod")

        self.assert_success(result)
        self.assertEqual(mode_of(secret), 0o600)
        self.assertEqual(mode_of(secret.parent), 0o700)

    def test_repo_local_secret_override_is_rejected(self):
        secret_file = self.repo / "prod.toml"

        result = self.run_cli("--secrets-file", str(secret_file), "prod")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("outside the repository", result.stderr)
        self.assertFalse(secret_file.exists())

    def test_validate_rejects_legacy_token_with_xdg_profile(self):
        self.assert_success(self.run_cli("prod"))
        legacy = self.repo / "site-conf" / "prod"
        legacy.mkdir(parents=True)
        (legacy / "api-token").write_text("legacy-token\n", encoding="utf-8")

        result = self.run_cli("--validate", "prod")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Legacy repo-local credential requires migration", result.stderr)

    def test_run_n_refuses_to_back_up_legacy_credentials(self):
        legacy = self.repo / "site-conf" / "prod"
        legacy.mkdir(parents=True)
        (legacy / "demo.conf").write_text('host = "example"\n', encoding="utf-8")
        (legacy / "api-token").write_text("legacy-token\n", encoding="utf-8")

        result = self.run_cli("prod")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Refusing to merge or back up", result.stderr)
        self.assertEqual(list(legacy.glob("*.bak-*")), [])

    def test_merge_preserves_site_lines_and_secures_backup(self):
        self.assert_success(self.run_cli("prod"))
        profile = self.home / ".config" / "demo" / "site-conf" / "prod" / "demo.conf"
        profile.write_text(
            '# keep this comment\ntitle = "site"\n[server]\nhost = "site-host"\n',
            encoding="utf-8",
        )
        (self.conf / "demo.conf").write_text(
            'title = "template"\n[server]\nhost = "default"\nport = 80\ntimeout = 30\n',
            encoding="utf-8",
        )

        result = self.run_cli("prod")

        self.assert_success(result)
        merged = profile.read_text(encoding="utf-8")
        self.assertIn("# keep this comment", merged)
        self.assertIn('title = "site"', merged)
        self.assertIn('host = "site-host"', merged)
        self.assertIn("port = 80", merged)
        self.assertIn("timeout = 30", merged)
        backups = list(profile.parent.glob("demo.conf.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(mode_of(backups[0]), 0o600)

    def test_migration_moves_credentials_and_secures_backups(self):
        legacy = self.repo / "site-conf" / "legacy"
        legacy.mkdir(parents=True)
        profile = legacy / "demo.conf"
        profile.write_text(
            'host = "example"\npassword = "legacy-password"\n', encoding="utf-8"
        )
        token = legacy / "api-token"
        token.write_text("legacy-token\n", encoding="utf-8")

        result = self.run_cli("--migrate", "legacy")

        self.assert_success(result)
        secret = self.home / ".config" / "demo" / "secrets" / "legacy.toml"
        values = tomllib.loads(secret.read_text(encoding="utf-8"))
        self.assertEqual(values["password"], "legacy-password")
        self.assertEqual(values["api_token"], "legacy-token")
        self.assertFalse(token.exists())
        remaining = profile.read_text(encoding="utf-8")
        self.assertIn('host = "example"', remaining)
        self.assertNotIn("password", remaining)
        self.assertEqual(mode_of(secret), 0o600)
        backups = list(secret.parent.glob("*.bak-*"))
        self.assertTrue(backups)
        for backup in backups:
            self.assertEqual(mode_of(backup), 0o600)

    def test_backup_and_restore_enforce_permissions(self):
        self.assert_success(self.run_cli("prod"))
        backup_dir = self.root / "backups"

        backed_up = self.run_cli("--backup", str(backup_dir))

        self.assert_success(backed_up)
        archives = list(backup_dir.glob("demo-sites-*.tar.gz"))
        self.assertEqual(len(archives), 1)
        self.assertRegex(archives[0].name, r"^demo-sites-\d{8}T\d{6}Z-.*\.tar\.gz$")
        self.assertEqual(mode_of(archives[0]), 0o600)
        xdg_root = self.home / ".config" / "demo"
        secret = xdg_root / "secrets" / "prod.toml"
        original_secret = secret.read_bytes()
        for path in sorted(xdg_root.rglob("*"), reverse=True):
            if path.is_dir():
                path.rmdir()
            else:
                path.unlink()
        xdg_root.rmdir()

        restored = self.run_cli("--restore", str(archives[0]))

        self.assert_success(restored)
        self.assertEqual(secret.read_bytes(), original_secret)
        self.assertEqual(mode_of(xdg_root), 0o700)
        self.assertEqual(mode_of(secret.parent), 0o700)
        self.assertEqual(mode_of(secret), 0o600)

    def test_edit_config_invokes_editor(self):
        editor_script = self.root / "fake_editor.sh"
        editor_script.write_text(
            '#!/bin/sh\necho "edited=true" >> "$1"\n', encoding="utf-8"
        )
        editor_script.chmod(0o755)
        self.env["EDITOR"] = str(editor_script)

        res = self.run_cli("-e", "staging")
        self.assert_success(res)

        config_path = (
            self.home / ".config" / "demo" / "site-conf" / "staging" / "demo.conf"
        )
        self.assertTrue(config_path.is_file())
        self.assertIn("edited=true", config_path.read_text(encoding="utf-8"))
        self.assertEqual(mode_of(config_path), 0o644)
        self.assertEqual(mode_of(config_path.parent), 0o755)

    def test_xdg_config_home_override(self):
        custom_base = self.root / "custom_xdg"
        self.env["XDG_CONFIG_HOME"] = str(custom_base)

        res = self.run_cli("custom-site")
        self.assert_success(res)

        self.assertTrue(custom_base.is_dir())
        self.assertEqual(mode_of(custom_base), 0o700)
        site_conf = custom_base / "demo" / "site-conf" / "custom-site" / "demo.conf"
        self.assertTrue(site_conf.is_file())

    def test_missing_config_base_self_healing(self):
        config_base = self.home / ".config"
        self.assertFalse(config_base.exists())

        res = self.run_cli("new-site")
        self.assert_success(res)

        self.assertTrue(config_base.is_dir())
        self.assertEqual(mode_of(config_base), 0o700)
        project_root = config_base / "demo"
        self.assertEqual(mode_of(project_root), 0o700)

    def test_merge_skeletal_onto_template(self):
        raw_template = """# ==============================================================================
# vm-provisioner canonical upstream configuration template
# ==============================================================================

# --- Hypervisor connection ---------------------------------------------------
driver = "truenas"

[hypervisor]
# Hypervisor API endpoint
endpoint = "https://truenas.example.lan"
verify_ssl = true
timeout_sec = 30

[storage]
# Name label of the target Storage Repository
sr_name = "Local storage"
pool = "tank"
dataset = "vms"

[vm]
name = "generic-vm"
vcpus = 2
memory_mb = 4096
disk_gb = 64
mac_address = "52:54:00:10:00:01"

[packages]
include = ["python3", "openssh-server", "ufw"]

[hardening]
enable_firewall = true
"""
        (self.conf / "demo.conf").write_text(raw_template, encoding="utf-8")

        skeletal_file = self.root / "xo-xcpng.conf"
        skeletal_file.write_text(
            """driver = "xcpng"

[hypervisor]
endpoint = "https://192.168.21.99"
verify_ssl = false
timeout_sec = 30

[storage]
sr_name = "TrueNAS-VMs"      # or "Local storage"

[vm]
name = "xo-xcpng"
vcpus = 4
memory_mb = 4096
disk_gb = 30                 # 30-40 GB recommended
mac_address = "52:54:00:28:b4:8c"

[packages]
include = ["python3", "openssh-server", "ufw", "curl", "git", "sudo", "build-essential"]
""",
            encoding="utf-8",
        )

        # Merge using CLI subcommand alias: site-profile merge <skeletal_file> [site]
        res = self.run_cli("merge", str(skeletal_file))
        self.assert_success(res)

        target = self.home / ".config" / "demo" / "site-conf" / "xo-xcpng" / "demo.conf"
        self.assertTrue(target.is_file())
        content = target.read_text(encoding="utf-8")

        # Authoritative values updated
        self.assertIn('driver = "xcpng"', content)
        self.assertIn('endpoint = "https://192.168.21.99"', content)
        self.assertIn("verify_ssl = false", content)
        self.assertIn('sr_name = "TrueNAS-VMs"      # or "Local storage"', content)
        self.assertIn('name = "xo-xcpng"', content)
        self.assertIn("vcpus = 4", content)
        self.assertIn("disk_gb = 30                 # 30-40 GB recommended", content)
        self.assertIn('mac_address = "52:54:00:28:b4:8c"', content)
        self.assertIn(
            'include = ["python3", "openssh-server", "ufw", "curl", "git", "sudo", "build-essential"]',
            content,
        )

        # Unmentioned template fields and comments preserved intact
        self.assertIn(
            "# vm-provisioner canonical upstream configuration template", content
        )
        self.assertIn("# Hypervisor API endpoint", content)
        self.assertIn('pool = "tank"', content)
        self.assertIn('dataset = "vms"', content)
        self.assertIn("[hardening]", content)
        self.assertIn("enable_firewall = true", content)

        # Valid TOML syntax
        parsed = tomllib.loads(content)
        self.assertEqual(parsed["driver"], "xcpng")
        self.assertEqual(parsed["storage"]["pool"], "tank")
        self.assertEqual(parsed["vm"]["name"], "xo-xcpng")

    def test_merge_new_elements_and_removed_indicator(self):
        (self.conf / "demo.conf").write_text(
            """driver = "truenas"
[hypervisor]
endpoint = "https://truenas.example.lan"
new_feature_flag = true
""",
            encoding="utf-8",
        )

        skeletal_file = self.root / "legacy.conf"
        skeletal_file.write_text(
            """driver = "custom"
[hypervisor]
endpoint = "https://custom.lan"
deprecated_option = "obsolete"
""",
            encoding="utf-8",
        )

        res = self.run_cli("--merge", str(skeletal_file), "my-legacy-site")
        self.assert_success(res)

        target = (
            self.home
            / ".config"
            / "demo"
            / "site-conf"
            / "my-legacy-site"
            / "demo.conf"
        )
        content = target.read_text(encoding="utf-8")

        # Authoritative value
        self.assertIn('driver = "custom"', content)
        self.assertIn('endpoint = "https://custom.lan"', content)
        # New element from template added
        self.assertIn("new_feature_flag = true", content)
        # Removed element from template marked with ### removed
        self.assertIn('### removed\ndeprecated_option = "obsolete"', content)

        # Test idempotency: re-running merge does not duplicate ### removed
        res2 = self.run_cli("my-legacy-site")
        self.assert_success(res2)
        content2 = target.read_text(encoding="utf-8")
        self.assertEqual(content2.count("### removed"), 1)

    def test_merge_stdout_preview(self):
        skeletal_file = self.root / "preview.conf"
        skeletal_file.write_text('title = "preview"\n', encoding="utf-8")

        res = self.run_cli("--merge", str(skeletal_file), "-o", "-")
        self.assert_success(res)
        self.assertIn('title = "preview"', res.stdout)
        self.assertIn("[server]", res.stdout)
        self.assertFalse(
            (self.home / ".config" / "demo" / "site-conf" / "preview").exists()
        )

    def test_merge_secrets_with_template(self):
        # Template has comments and placeholders
        (self.conf / "secrets.toml").write_text(
            """# Canonical Upstream Secrets Template
# API token for administrative calls
api_token = "REPLACE_ME"

# Webhook signing key
webhook_secret = ""
""",
            encoding="utf-8",
        )

        skeletal_secrets = self.root / "skeletal-secrets.toml"
        skeletal_secrets.write_text(
            """api_token = "super-secret-token"
custom_key = "extra-value"
""",
            encoding="utf-8",
        )

        # Merge using --merge and --secret
        res = self.run_cli("--merge", str(skeletal_secrets), "--secret", "prod-cluster")
        self.assert_success(res)

        secret_target = self.home / ".config" / "demo" / "secrets" / "prod-cluster.toml"
        self.assertTrue(secret_target.is_file())
        self.assertEqual(mode_of(secret_target), 0o600)
        self.assertEqual(mode_of(secret_target.parent), 0o700)

        content = secret_target.read_text(encoding="utf-8")
        self.assertIn("# Canonical Upstream Secrets Template", content)
        self.assertIn('api_token = "super-secret-token"', content)
        self.assertIn('webhook_secret = ""', content)
        self.assertIn('### removed\ncustom_key = "extra-value"', content)

        # Update existing secret with another skeletal merge and verify backup
        update_secrets = self.root / "update-secrets.toml"
        update_secrets.write_text(
            """webhook_secret = "new-webhook-key"\n""", encoding="utf-8"
        )
        res2 = self.run_cli("merge", str(update_secrets), "--secret", "prod-cluster")
        self.assert_success(res2)

        content2 = secret_target.read_text(encoding="utf-8")
        self.assertIn('api_token = "super-secret-token"', content2)
        self.assertIn('webhook_secret = "new-webhook-key"', content2)
        backups = list(secret_target.parent.glob("prod-cluster.toml.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(mode_of(backups[0]), 0o600)

    def test_merge_rejects_incompatible_flags(self):
        skeletal_file = self.root / "sample.conf"
        skeletal_file.write_text('title = "sample"\n', encoding="utf-8")

        res = self.run_cli("--merge", str(skeletal_file), "--edit", "prod")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("cannot be combined with actions other than", res.stderr)

    def test_version_flag(self):
        res = self.run_cli("-V")
        self.assert_success(res)
        self.assertIn("site-profile 1.4", res.stdout)

        res2 = self.run_cli("--version")
        self.assert_success(res2)
        self.assertIn("site-profile 1.4", res2.stdout)

    def test_schema_version_advancement_and_versioned_removal_tag(self):
        (self.conf / "demo.conf").write_text(
            """schema_version = "1.4"
driver = "truenas"
[server]
port = 80
""",
            encoding="utf-8",
        )

        skeletal_file = self.root / "old_site.conf"
        skeletal_file.write_text(
            """schema_version = "1.2"
driver = "xcpng"
[server]
port = 8080
deprecated_flag = "old"
""",
            encoding="utf-8",
        )

        res = self.run_cli("--merge", str(skeletal_file), "prod-node")
        self.assert_success(res)

        target = (
            self.home / ".config" / "demo" / "site-conf" / "prod-node" / "demo.conf"
        )
        content = target.read_text(encoding="utf-8")

        # Schema version was advanced to template version
        self.assertIn('schema_version = "1.4"', content)
        # Removed field was tagged with [schema 1.4]
        self.assertIn('### removed [schema 1.4]\ndeprecated_flag = "old"', content)

        # Re-running merge preserves the versioned removal tag without stacking
        res2 = self.run_cli("prod-node")
        self.assert_success(res2)
        content2 = target.read_text(encoding="utf-8")
        self.assertEqual(content2.count("### removed"), 1)

    def test_major_schema_jump_warning(self):
        (self.conf / "demo.conf").write_text(
            """schema_version = "2.0"
[server]
port = 80
""",
            encoding="utf-8",
        )

        site_dir = self.home / ".config" / "demo" / "site-conf" / "v1-node"
        site_dir.mkdir(parents=True)
        (site_dir / "demo.conf").write_text(
            """schema_version = "1.5"
[server]
port = 8080
""",
            encoding="utf-8",
        )

        res = self.run_cli("v1-node")
        self.assert_success(res)
        self.assertIn("Major schema jump detected", res.stderr)
        self.assertIn("1.5 -> 2.0", res.stderr)


if __name__ == "__main__":
    unittest.main()
