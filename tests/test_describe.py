import unittest

from cobweb.core import describe
from cobweb.core.models import App


class ParseTest(unittest.TestCase):
    def test_dpkg(self):
        text = describe.parse_dpkg("Paint tool\n Draws\n pictures.\n .\n Fast.\n")
        self.assertEqual(text, "Paint tool\n\nDraws pictures.\n\nFast.")

    def test_snap_block_and_inline(self):
        yaml = "name: x\nsummary: 'A tool'\ndescription: |\n  Line one\n\n  Line two\nversion: 1\n"
        self.assertEqual(describe.parse_snap_yaml(yaml), "A tool\n\nLine one\n\nLine two")
        self.assertEqual(describe.parse_snap_yaml("description: Short\n"), "Short")
        self.assertEqual(describe.parse_snap_yaml(""), "")

    def test_metainfo_skips_translations(self):
        xml = ("<component><summary>Maps</summary><summary xml:lang='it'>Mappe</summary><description>"
               "<p>See <em>places</em>.</p><p xml:lang='it'>No</p><ul><li>Offline</li></ul></description></component>")
        self.assertEqual(describe.parse_metainfo(xml), "Maps\n\nSee places.\n\n• Offline")
        self.assertEqual(describe.parse_metainfo(""), "")

    def test_path_of_snap(self):
        app = App("x_x", "X", "snap", "x", "1", None, "system", "")
        self.assertEqual(describe.find_path(app), "/snap/x/current")


if __name__ == "__main__":
    unittest.main()
