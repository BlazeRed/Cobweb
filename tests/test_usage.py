import subprocess
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from cobweb.core import gpk, usage

FIXTURES = Path(__file__).parent / "fixtures"


def load():
    return {app.name: app for app in gpk.load_apps((FIXTURES / "gpk_apps.json").read_text())}


def host_prints(stdout):
    result = subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")
    return mock.patch.object(usage.host, "run", return_value=result)


class UsageTest(unittest.TestCase):
    def test_join_on_fixture(self):
        apps = load()
        with host_prints(""):
            usage.apply_usage(list(apps.values()), (FIXTURES / "application_state").read_text())
        matched = [name for name, app in apps.items() if app.usage_source == "gnome"]
        self.assertEqual(sorted(matched), ["Calculator", "VLC media player"])
        self.assertEqual(apps["Calculator"].usage_score, 106.5)
        self.assertEqual(apps["Calculator"].last_used.timestamp(), 1795598349)

    def test_missing_file(self):
        apps = load()
        with host_prints(""):
            usage.apply_usage(list(apps.values()), "")
        self.assertEqual(usage.last_used_label(apps["Calculator"]), "No recent use recorded")

    def test_fallbacks(self):
        apps = load()
        wanted = [apps["Firefox"], apps["Zed"], apps["Unknown Size"], apps["Example (PWA)"]]
        # data dir: mtime; Zed: accessed after install; Unknown Size: untouched since install.
        with host_prints("1 2000 3\n5000 10 100\n130 10 100\n"):
            usage.apply_usage(wanted, "")
        self.assertEqual(
            [(app.usage_source, app.last_used and app.last_used.timestamp()) for app in wanted],
            [("data-dir", 2000), ("atime", 5000), (None, None), (None, None)],
        )

    def test_stat_script_keeps_one_line_per_path(self):
        # Run the script right here: the Flatpak build sandbox cannot reach the host.
        with mock.patch.object(usage.host, "IN_FLATPAK", False):
            found, missing = usage._stat([__file__, "/nonexistent"])
        self.assertEqual(len(found), 3)
        self.assertIsNone(missing)

    def test_dpkg_log_keeps_first_install(self):
        log = (
            "2026-03-02 10:00:00 install vlc:amd64 <none> 3.0\n"
            "2026-01-05 09:00:00 install vlc:amd64 <none> 2.0\n"
            "2025-01-01 09:00:00 upgrade vlc:amd64 1.0 2.0\n"
        )
        self.assertEqual(usage.parse_dpkg_log(log)["vlc"].date(), datetime(2026, 1, 5).date())


if __name__ == "__main__":
    unittest.main()
