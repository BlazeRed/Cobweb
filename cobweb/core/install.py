"""Download gpk into Cobweb's data folder and check it before use. Slow."""

import hashlib
import json
import os
import platform
import urllib.request

from cobweb.core import gpk

RELEASE_URL = "https://api.github.com/repos/neur0map/glazepkg/releases/latest"
CHECKSUMS = "checksums.txt"
ARCHITECTURES = {"x86_64": "amd64", "aarch64": "arm64"}


class InstallError(gpk.GpkError):
    """Nothing was installed; the message is shown to the user."""


def _download(url: str) -> bytes:
    if not url.startswith("https://"):
        raise InstallError(f"Refusing to download from {url}")
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def _expected_hash(checksums: str, name: str) -> str:
    """Read a `sha256sum` style file: "<hash>  <file name>" per line."""
    for line in checksums.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1].lstrip("*") == name:
            return fields[0].lower()
    raise InstallError(f"The release has no checksum for {name}")


def install() -> None:
    """Save the latest gpk release as the private copy, replacing an old one.

    The checksum comes from the same release: it catches a broken download,
    not a compromised release.
    """
    arch = ARCHITECTURES.get(platform.machine())
    if not arch:
        raise InstallError(f"gpk has no download for this processor: {platform.machine()}")
    name = f"gpk-linux-{arch}"
    try:
        release = json.loads(_download(RELEASE_URL))
        urls = {asset["name"]: asset["browser_download_url"] for asset in release["assets"]}
        if name not in urls or CHECKSUMS not in urls:
            raise InstallError(f"The latest gpk release has no {name} or no {CHECKSUMS}")
        expected = _expected_hash(_download(urls[CHECKSUMS]).decode(), name)
        binary = _download(urls[name])
        if hashlib.sha256(binary).hexdigest() != expected:
            raise InstallError("The downloaded gpk does not match its checksum. Nothing was installed.")
        target = gpk.private_copy_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name("gpk.part")
        partial.write_bytes(binary)
        partial.chmod(0o755)
        os.replace(partial, target)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise InstallError(f"Could not download gpk: {error}") from error
