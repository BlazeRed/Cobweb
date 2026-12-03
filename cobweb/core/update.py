"""Ask GitHub whether a newer Cobweb release exists. Slow."""

import json
import re
import urllib.request

LATEST_URL = "https://api.github.com/repos/BlazeRed/Cobweb/releases/latest"


def _parse(version: str) -> tuple[int, ...]:
    """"v1.2.3" or "1.2.3"; empty for anything else, such as "dev"."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version)
    return tuple(map(int, match.groups())) if match else ()


def newer_than(current: str, latest: str) -> str:
    """The latest version without "v" if it is newer than current, else empty."""
    ours, theirs = _parse(current), _parse(latest)
    return latest.removeprefix("v") if ours and theirs > ours else ""


def check(current: str) -> str | None:
    """Newer version, empty if up to date, None if unknown: no network, no release, odd answer."""
    if not _parse(current):
        return None
    try:
        with urllib.request.urlopen(LATEST_URL, timeout=20) as response:
            return newer_than(current, str(json.load(response)["tag_name"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None
