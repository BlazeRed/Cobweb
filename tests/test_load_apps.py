import unittest
from datetime import date
from pathlib import Path

from cobweb.core import gpk

FIXTURES = Path(__file__).parent / "fixtures"


class LoadAppsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        apps = gpk.load_apps((FIXTURES / "gpk_apps.json").read_text(), (FIXTURES / "gpk_list.json").read_text())
        cls.apps = {app.name: app for app in apps}

    def test_hidden_entries_are_skipped(self):
        self.assertEqual(len(self.apps), 7)
        self.assertNotIn("About", self.apps)

    def test_pwa_takes_no_space(self):
        app = self.apps["Example (PWA)"]
        self.assertTrue(app.is_web_app)
        self.assertEqual(app.size_bytes, 0)
        self.assertFalse(self.apps["Zed"].is_web_app)

    def test_unknown_size_is_none(self):
        for name in ("Firefox", "VLC media player", "Unknown Size"):
            self.assertIsNone(self.apps[name].size_bytes, name)
        self.assertEqual(self.apps["Zed"].size_bytes, 239599616)

    def test_install_date_from_list(self):
        self.assertEqual(self.apps["Calculator"].install_date.date(), date(2024, 10, 22))
        self.assertIsNone(self.apps["VLC media player"].install_date)

    def test_missing_package(self):
        self.assertEqual(self.apps["No Package"].package, "")


if __name__ == "__main__":
    unittest.main()
