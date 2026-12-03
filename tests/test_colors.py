import unittest

from cobweb.core import colors


class CssTest(unittest.TestCase):
    def test_only_hex_colors_reach_css(self):
        text = colors.css({"apt": "#FFbe6f", "snap": "red; } * { color: red", "other": "#000000"})
        self.assertIn(".source-dot.apt { background: #FFbe6f; }", text)
        self.assertNotIn("snap", text)
        self.assertNotIn("other", text)

    def test_light_style_darkens_text(self):
        self.assertIn("color: #737373;", colors.css({"apt": "#ffffff"}, dark=False))


if __name__ == "__main__":
    unittest.main()
