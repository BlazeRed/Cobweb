"""When was each app last used? GNOME's records first, file timestamps as fallback."""

import re
import shlex
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path, PurePath

from cobweb.core import host
from cobweb.core.models import App

STATE_PATH = Path.home() / ".local" / "share" / "gnome-shell" / "application_state"

# Programs that only start something else: their access time says nothing about one app.
LAUNCHERS = {"env", "sh", "bash", "python3", "flatpak", "snap", "gapplication", "gjs", "java", "pkexec", "sudo"}

# One output line per argument, empty if the path does not exist.
STAT_SCRIPT = 'for p; do r=$(command -v -- "$p") || r=$p; stat -L -c "%X %Y %Z" -- "$r" 2>/dev/null || echo; done'


def parse_application_state(xml_text: str) -> dict[str, tuple[float, datetime]]:
    """Map desktop_id to (score, last seen). Unreadable input gives an empty map."""
    try:
        root = ET.fromstring(xml_text)
        return {
            entry.attrib["id"].removesuffix(".desktop"): (
                float(entry.attrib["score"]),
                datetime.fromtimestamp(int(entry.attrib["last-seen"])).astimezone(),
            )
            for entry in root.iter("application")
        }
    except (ET.ParseError, KeyError, ValueError):
        return {}


def _executable(app: App) -> str | None:
    """The program whose access time tells when an apt or local app last ran."""
    if app.source not in ("apt", "local", "appimage") or app.is_web_app:
        return None
    try:
        words = shlex.split(app.exec)
    except ValueError:
        return None
    if not words or PurePath(words[0]).name in LAUNCHERS:
        return None
    return words[0]


def _fallback_path(app: App) -> tuple[str, str] | None:
    """Return (usage_source, path) to stat when GNOME has no record."""
    if app.source == "flatpak" and app.package:
        return "data-dir", str(Path.home() / ".var" / "app" / app.package)
    if app.source == "snap" and app.package:
        return "data-dir", str(Path.home() / "snap" / app.package)
    if executable := _executable(app):
        return "atime", executable
    return None


def _stat(paths: list[str]) -> list[tuple[int, int, int] | None]:
    """(atime, mtime, ctime) of each path on the host, in one call."""
    if not paths:
        return []
    lines = host.run(["sh", "-c", STAT_SCRIPT, "sh", *paths]).stdout.split("\n")
    lines += [""] * len(paths)
    return [tuple(map(int, line.split())) if line else None for line in lines[: len(paths)]]


def apply_usage(apps: list[App], state_text: str | None = None) -> None:
    """Fill last_used, usage_score and usage_source on each app."""
    if state_text is None:
        state_text = host.run(["cat", str(STATE_PATH)]).stdout  # empty if the file is missing
    records = parse_application_state(state_text)
    pending = []
    for app in apps:
        if record := records.get(app.desktop_id):
            app.usage_score, app.last_used = record
            app.usage_source = "gnome"
        elif fallback := _fallback_path(app):
            pending.append((app, *fallback))

    # A program shared by several launchers cannot tell which one was used.
    paths = [path for _, _, path in pending]
    pending = [item for item in pending if item[1] != "atime" or paths.count(item[2]) == 1]
    for (app, source, _), times in zip(pending, _stat([path for _, _, path in pending])):
        if times is None:
            continue
        atime, mtime, ctime = times
        if source == "data-dir":
            timestamp = mtime
        elif atime > ctime + 60:  # accessed after it was installed or updated
            timestamp = atime
        else:
            continue
        app.last_used = datetime.fromtimestamp(timestamp).astimezone()
        app.usage_source = source


def parse_dpkg_log(text: str) -> dict[str, datetime]:
    """Map package name to its first "install" line in dpkg logs."""
    dates = {}
    for day, time, package in re.findall(r"^(\S+) (\S+) install ([^:\s]+)", text, re.MULTILINE):
        date = datetime.fromisoformat(f"{day} {time}").astimezone()
        dates[package] = min(date, dates.get(package, date))
    return dates


def apply_install_dates(apps: list[App]) -> None:
    """Fill apt install dates from the dpkg logs. Best effort.

    gpk's `installed_at` is not used: it is the time of gpk's own scan.
    """
    apt_apps = [app for app in apps if app.source == "apt"]
    if not apt_apps:
        return
    # ponytail: dpkg logs are rotated away after about a year; older installs stay None.
    dates = parse_dpkg_log(host.run(["sh", "-c", "zcat -f /var/log/dpkg.log*"]).stdout)
    for app in apt_apps:
        app.install_date = dates.get(app.package)


def last_used_label(app: App) -> str:
    # Never say "never opened": a missing record does not prove that.
    if app.last_used is None:
        return "No recent use recorded"
    return f"{app.last_used:%Y-%m-%d}"
