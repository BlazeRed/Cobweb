import unittest

from cobweb.core import update


class NewerThanTest(unittest.TestCase):
    def test_newer(self):
        self.assertEqual(update.newer_than("0.1.0", "v0.2.0"), "0.2.0")
        self.assertEqual(update.newer_than("0.9.0", "v0.10.0"), "0.10.0")

    def test_not_newer(self):
        self.assertEqual(update.newer_than("0.2.0", "v0.2.0"), "")
        self.assertEqual(update.newer_than("0.2.0", "v0.1.9"), "")

    def test_unknown_versions(self):
        self.assertEqual(update.newer_than("dev", "v1.0.0"), "")
        self.assertEqual(update.newer_than("0.1.0", "nightly"), "")


if __name__ == "__main__":
    unittest.main()
