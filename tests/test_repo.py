import unittest

from cobweb.core import repo


def policy(*sources, newer=False):
    lines = ["demo:", "  Installed: 1.0", "  Candidate: 1.0", "  Version table:"]
    if newer:
        lines += ["     2.0 500", "        500 http://example.org/ubuntu new/main amd64 Packages"]
    lines += [" *** 1.0 500", *(f"        500 {source}" for source in sources)]
    lines += ["     0.9 500", "        500 http://example.org/ubuntu old/main amd64 Packages"]
    return "\n".join(lines)


STATUS = "/var/lib/dpkg/status"


class ParsePolicyTest(unittest.TestCase):
    def test_archive(self):
        text = policy("http://archive.ubuntu.com/ubuntu noble/main amd64 Packages", STATUS, newer=True)
        self.assertEqual(repo.parse_policy(text), "http://archive.ubuntu.com/ubuntu noble/main")

    def test_ppa(self):
        text = policy("https://ppa.launchpadcontent.net/owner/tools/ubuntu noble/main amd64 Packages", STATUS)
        self.assertEqual(repo.parse_policy(text), "PPA owner/tools")

    def test_manual_deb(self):
        self.assertEqual(repo.parse_policy(policy(STATUS)), repo.MANUAL)

    def test_unknown_package(self):
        self.assertIsNone(repo.parse_policy(""))


if __name__ == "__main__":
    unittest.main()
