"""Sizes gpk does not report: flatpak and snap apps, and a few apt ones."""

import re

from cobweb.core import host
from cobweb.core.models import App

# flatpak prints decimal units.
UNITS = {"bytes": 1, "byte": 1, "kB": 10**3, "MB": 10**6, "GB": 10**9, "TB": 10**12}


def parse_flatpak_sizes(text: str) -> dict[str, int]:
    """Parse `LC_ALL=C.UTF-8 flatpak list --app --columns=application,size`."""
    sizes = {}
    for line in text.splitlines():
        # The space before the unit is a non-breaking one, which \s also matches.
        if match := re.fullmatch(r"(\S+)\t([\d.]+)\s(\w+)", line.strip()):
            app_id, number, unit = match.groups()
            if unit in UNITS:
                sizes[app_id] = round(float(number) * UNITS[unit])
    return sizes


def parse_snap_list(text: str) -> dict[str, tuple[str, str]]:
    """Map snap name to (version, revision) from `snap list`."""
    rows = (line.split() for line in text.splitlines()[1:])
    return {row[0]: (row[1], row[2]) for row in rows if len(row) >= 3}


def _output(argv: list[str]) -> str:
    """Untranslated command output, empty if the tool is not installed."""
    return host.run(["env", "LC_ALL=C.UTF-8", *argv]).stdout


def _apply_flatpak(apps: list[App]) -> None:
    sizes = parse_flatpak_sizes(_output(["flatpak", "list", "--app", "--columns=application,size"]))
    for app in apps:
        app.size_bytes = sizes.get(app.package, app.size_bytes)


def _apply_snap(apps: list[App]) -> None:
    snaps = parse_snap_list(_output(["snap", "list", "--unicode=never"]))
    installed = [app for app in apps if app.package in snaps]
    if not installed:
        return
    files = []
    for app in installed:
        app.version, revision = snaps[app.package]
        files.append(f"/var/lib/snapd/snaps/{app.package}_{revision}.snap")
    # The size of the .snap file: much faster than walking the mounted squashfs.
    sizes = {}
    for line in _output(["stat", "-c", "%s %n", "--", *files]).splitlines():
        size, path = line.split(" ", 1)
        sizes[path] = int(size)
    for app, path in zip(installed, files):
        app.size_bytes = sizes.get(path, app.size_bytes)


# Total bytes of the regular files a dpkg package installed.
DPKG_SIZE_SCRIPT = (
    'dpkg -L "$1" | tr "\\n" "\\0" | xargs -0 -r stat -c "%F:%s" -- | '
    """awk -F: '/^regular/ {total += $2} END {print total + 0}'"""
)


def _apply_apt(apps: list[App]) -> None:
    # Only for packages without a size, e.g. third-party .deb files lacking Installed-Size.
    for app in apps:
        if app.size_bytes is None and app.package:
            total = _output(["sh", "-c", DPKG_SIZE_SCRIPT, "sh", app.package]).strip()
            if total.isdigit() and int(total):
                app.size_bytes = int(total)


def apply_sizes(apps: list[App]) -> None:
    """Fill the missing sizes, and the version of snaps."""
    # ponytail: a few host commands for all apps, so no cache; add one if reloads feel slow.
    for source, fill in (("flatpak", _apply_flatpak), ("snap", _apply_snap), ("apt", _apply_apt)):
        if selected := [app for app in apps if app.source == source]:
            fill(selected)
