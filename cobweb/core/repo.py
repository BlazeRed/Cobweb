"""Find which repository an installed apt package came from."""

import re

from cobweb.core import host

MANUAL = "None (.deb file, or the repository was removed)"


def parse_policy(text: str) -> str | None:
    """Describe the origin of the installed version in `apt-cache policy` output."""
    lines = iter(text.splitlines())
    if not any(line.startswith(" *** ") for line in lines):
        return None  # not installed, or unknown package
    for line in lines:
        # Source lines are indented by 8 spaces; anything else is the next version.
        if not line.startswith(" " * 8):
            break
        fields = line.split()
        if len(fields) < 3 or "://" not in fields[1]:
            continue  # /var/lib/dpkg/status
        url, suite = fields[1], fields[2]
        if ppa := re.search(r"ppa\.launchpad(?:content)?\.net/([^/]+)/([^/]+)", url):
            return f"PPA {ppa[1]}/{ppa[2]}"
        return f"{url} {suite}"
    return MANUAL


def find(package: str) -> str | None:
    """Slow (runs a host command): never call it on the UI thread."""
    return parse_policy(host.run(["env", "LC_ALL=C.UTF-8", "apt-cache", "policy", package]).stdout)
