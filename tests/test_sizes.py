import subprocess
import unittest
from unittest import mock

from cobweb.core import sizes
from cobweb.core.models import App

FLATPAK = "org.videolan.VLC\t98.5\xa0MB\norg.gimp.GIMP\t1.2\xa0GB\nio.example.Tiny\t36.4\xa0kB\n"
SNAP = """Name     Version  Rev   Tracking       Publisher  Notes
firefox  140.0-1  6200  latest/stable  mozilla**  -
"""


def app(source, package):
    return App(package, package, source, package, "", None, "system", "")


class SizesTest(unittest.TestCase):
    def test_parse_flatpak(self):
        self.assertEqual(
            sizes.parse_flatpak_sizes(FLATPAK),
            {"org.videolan.VLC": 98_500_000, "org.gimp.GIMP": 1_200_000_000, "io.example.Tiny": 36_400},
        )

    def test_parse_snap_list(self):
        self.assertEqual(sizes.parse_snap_list(SNAP), {"firefox": ("140.0-1", "6200")})

    def test_apt_fills_only_unknown(self):
        unknown, known = app("apt", "rustdesk"), app("apt", "vlc")
        known.size_bytes = 5
        result = subprocess.CompletedProcess([], 0, "102400\n", "")
        with mock.patch.object(sizes.host, "run", return_value=result):
            sizes.apply_sizes([unknown, known])
        self.assertEqual((unknown.size_bytes, known.size_bytes), (102_400, 5))

    def test_apply(self):
        outputs = {"flatpak": FLATPAK, "snap": SNAP, "stat": "270000000 /var/lib/snapd/snaps/firefox_6200.snap\n"}

        def fake_run(argv, timeout=60):
            return subprocess.CompletedProcess(argv, 0, outputs[argv[2]], "")

        vlc, firefox, gone = app("flatpak", "org.videolan.VLC"), app("snap", "firefox"), app("snap", "gone")
        with mock.patch.object(sizes.host, "run", side_effect=fake_run):
            sizes.apply_sizes([vlc, firefox, gone])
        self.assertEqual(vlc.size_bytes, 98_500_000)
        self.assertEqual((firefox.size_bytes, firefox.version), (270_000_000, "140.0-1"))
        self.assertIsNone(gone.size_bytes)


if __name__ == "__main__":
    unittest.main()
