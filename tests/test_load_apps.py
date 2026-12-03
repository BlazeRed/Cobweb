import unittest
from pathlib import Path

from cobweb.core import gpk

FIXTURES = Path(__file__).parent / "fixtures"


class LoadAppsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        apps = gpk.load_apps((FIXTURES / "gpk_apps.json").read_text())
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

    def test_missing_package(self):
        self.assertEqual(self.apps["No Package"].package, "")

    def test_appimage_is_told_apart_from_local(self):
        self.assertTrue(gpk._is_appimage('"/home/a/Apps/X.AppImage" %U'))
        self.assertFalse(gpk._is_appimage("/opt/x/x %U"))


if __name__ == "__main__":
    unittest.main()
