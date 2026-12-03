import unittest

from cobweb.core import colors


class CssTest(unittest.TestCase):
    def test_only_hex_colors_reach_css(self):
        text = colors.css({"apt": "#FFbe6f", "snap": "red; } * { color: red", "a b{": "#000000"})
        self.assertIn(".source-dot.src-apt { background: #FFbe6f; }", text)
        self.assertNotIn("snap", text)
        self.assertIn(".source-dot.src-a-b- ", text)

    def test_unknown_source_gets_a_stable_color(self):
        self.assertEqual(colors.default_color("brew"), colors.default_color("brew"))
        self.assertIn(colors.default_color("brew"), colors.EXTRA_PALETTE)

    def test_light_style_darkens_text(self):
        self.assertIn("color: #737373;", colors.css({"apt": "#ffffff"}, dark=False))


if __name__ == "__main__":
    unittest.main()
