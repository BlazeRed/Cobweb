import hashlib
import json
import os
import tempfile
import unittest
from unittest import mock

from cobweb.core import gpk, install

BINARY = b"fake gpk"
NAMES = ("gpk-linux-amd64", "checksums.txt")


class InstallTest(unittest.TestCase):
    def install_with(self, digest):
        assets = [{"name": n, "browser_download_url": f"https://x/{n}"} for n in NAMES]
        files = {
            install.RELEASE_URL: json.dumps({"assets": assets}).encode(),
            "https://x/checksums.txt": f"{digest}  gpk-linux-amd64\n".encode(),
            "https://x/gpk-linux-amd64": BINARY,
        }
        with mock.patch.object(install, "_download", side_effect=files.__getitem__):
            with mock.patch("platform.machine", return_value="x86_64"):
                install.install()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.dict(os.environ, {"XDG_DATA_HOME": folder.name})
        patch.start()
        self.addCleanup(patch.stop)

    def test_saves_executable_copy(self):
        self.install_with(hashlib.sha256(BINARY).hexdigest())
        self.assertEqual(gpk.private_copy_path().read_bytes(), BINARY)
        self.assertTrue(os.access(gpk.private_copy_path(), os.X_OK))

    def test_wrong_checksum_installs_nothing(self):
        with self.assertRaisesRegex(install.InstallError, "checksum"):
            self.install_with("0" * 64)
        self.assertFalse(gpk.private_copy_path().exists())

    def test_refuses_plain_http(self):
        with self.assertRaises(install.InstallError):
            install._download("http://example.com/gpk")


if __name__ == "__main__":
    unittest.main()
