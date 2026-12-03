"""Run commands on the host system, also from inside the Flatpak sandbox.

Every host command in Cobweb goes through run(). No other module calls
subprocess directly.
"""

import os
import subprocess

IN_FLATPAK = os.path.exists("/.flatpak-info")


def run(argv: list[str], timeout: float | None = 60, watch: bool = True) -> subprocess.CompletedProcess:
    """Run argv on the host and capture its output. Never raises on a non-zero exit."""
    if IN_FLATPAK:
        # --watch-bus: the host process exits if flatpak-spawn is killed (e.g. on timeout).
        argv = ["flatpak-spawn", "--host", *(["--watch-bus"] if watch else []), *argv]
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
