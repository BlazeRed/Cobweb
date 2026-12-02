import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from cobweb.core import gpk


def completed(returncode=0, stdout=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr="")


class ParseEnvelopeTest(unittest.TestCase):
    def test_supported_schema(self):
        text = json.dumps({"gpk_version": "0.7.1", "schema": 1, "data": [{"name": "apt"}]})
        self.assertEqual(gpk.parse_envelope(text), ("0.7.1", 1, [{"name": "apt"}]))

    def test_unsupported_schema(self):
        text = json.dumps({"gpk_version": "9.0.0", "schema": 99, "data": []})
        with self.assertRaisesRegex(gpk.GpkError, "schema 99"):
            gpk.parse_envelope(text)

    def test_not_json(self):
        with self.assertRaises(gpk.GpkError):
            gpk.parse_envelope("results for ...")

    def test_missing_keys(self):
        with self.assertRaises(gpk.GpkError):
            gpk.parse_envelope(json.dumps({"data": []}))

    def test_not_an_object(self):
        with self.assertRaises(gpk.GpkError):
            gpk.parse_envelope("[]")


class FindTest(unittest.TestCase):
    def test_prefers_path(self):
        with mock.patch.object(gpk.host, "run", return_value=completed(stdout="/usr/bin/gpk\n")):
            self.assertEqual(gpk.find(), "/usr/bin/gpk")

    def test_falls_back_to_go_bin(self):
        go_bin = str(Path.home() / "go" / "bin" / "gpk")

        def fake_run(argv, timeout=60):
            if argv[0] == "sh":
                return completed(returncode=1)
            return completed(returncode=0 if argv[-1] == go_bin else 1)

        with mock.patch.object(gpk.host, "run", side_effect=fake_run):
            self.assertEqual(gpk.find(), go_bin)

    def test_not_found(self):
        with mock.patch.object(gpk.host, "run", return_value=completed(returncode=1)):
            with self.assertRaises(gpk.GpkNotFound):
                gpk.find()


if __name__ == "__main__":
    unittest.main()
