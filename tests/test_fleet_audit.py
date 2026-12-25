"""Contract tests for fleet-audit's global site-profile checks."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "admin" / "fleet-audit.py"
SPEC = importlib.util.spec_from_file_location("fleet_audit", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
fleet_audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fleet_audit)


class SiteProfileAuditTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = self.root / "demo"
        (self.repo / "admin").mkdir(parents=True)
        self.home = self.root / "home"
        self.home.mkdir()

    def install_global_profile(self) -> Path:
        link = self.home / ".local" / "bin" / "site-profile"
        link.parent.mkdir(parents=True)
        link.symlink_to(
            REPO_ROOT / "lib" / "python" / "dev_bootstrap" / "site_profile.py"
        )
        return link

    def test_legacy_wrapper_has_required_warning(self):
        (self.repo / "admin" / "site-profile.sh").write_text(
            "#!/usr/bin/env bash\n", encoding="utf-8"
        )
        self.install_global_profile()

        message, status = fleet_audit.site_profile_check(self.repo, True, self.home)

        self.assertEqual(status, "WARN")
        self.assertEqual(
            message, "Legacy in-repo admin/site-profile detected (delete it)"
        )

    def test_global_symlink_passes_without_local_wrapper(self):
        self.install_global_profile()

        message, status = fleet_audit.site_profile_check(self.repo, True, self.home)

        self.assertEqual((message, status), ("GLOBAL OK", "PASS"))

    def test_missing_global_executable_warns(self):
        message, status = fleet_audit.site_profile_check(self.repo, True, self.home)

        self.assertEqual((message, status), ("GLOBAL MISSING OR INVALID", "WARN"))

    def test_non_multi_site_repository_is_not_applicable(self):
        self.assertEqual(
            fleet_audit.site_profile_check(self.repo, False, self.home),
            ("N/A", "PASS"),
        )

    def test_reminder_contains_wrapper_removal_command(self):
        self.assertIn(
            "rm -f admin/site-profile.sh admin/site-profile.py admin/merge-toml.py",
            fleet_audit.REMINDER,
        )


if __name__ == "__main__":
    unittest.main()
