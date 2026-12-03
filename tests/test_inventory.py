import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cobweb.core import gpk, inventory
from cobweb.core.models import App


def app(name, source="apt", size=None, last_used=None):
    return App(name, name, source, name.lower(), "1", size, "", "", last_used=last_used)


APPS = [
    app("Beta", size=10, last_used=datetime(2026, 1, 1, tzinfo=timezone.utc)),
    app("alpha", "snap", size=20, last_used=datetime(2026, 5, 1, tzinfo=timezone.utc)),
    app("Gamma", "flatpak"),
]


def names(order):
    return [a.name for a in sorted(APPS, key=lambda a: inventory.sort_key(a, order))]


class ListingTest(unittest.TestCase):
    def test_sort_orders(self):
        self.assertEqual(names("name"), ["alpha", "Beta", "Gamma"])
        self.assertEqual(names("size"), ["alpha", "Beta", "Gamma"])
        self.assertEqual(names("last-used"), ["Gamma", "Beta", "alpha"])

    def test_matches_query_and_source(self):
        self.assertTrue(inventory.matches(APPS[0], " bet ", None))
        self.assertTrue(inventory.matches(APPS[0], "", "apt"))
        self.assertFalse(inventory.matches(APPS[0], "", "snap"))
        self.assertFalse(inventory.matches(APPS[0], "zzz", None))


class LoadTest(unittest.TestCase):
    def test_failed_gpk_command_raises(self):
        failed = subprocess.CompletedProcess([], 1, "", "boom")
        with mock.patch.object(inventory.gpk, "detect", return_value=gpk.Gpk("gpk", "1", 1)):
            with mock.patch.object(inventory.host, "run", return_value=failed):
                with self.assertRaisesRegex(gpk.GpkError, "boom"):
                    inventory.load()


class ExportTest(unittest.TestCase):
    def test_writes_gpk_output_to_file(self):
        done = subprocess.CompletedProcess([], 0, '{"data": []}', "")
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(gpk, "find", return_value="gpk"):
            with mock.patch.object(inventory.host, "run", return_value=done):
                inventory.export(Path(folder) / "list.json")
            self.assertEqual((Path(folder) / "list.json").read_text(), '{"data": []}')


if __name__ == "__main__":
    unittest.main()
