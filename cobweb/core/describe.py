"""A short text about one app and where it lives, from what is installed. No network."""

import re
import textwrap
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from cobweb.core import facts, host, usage
from cobweb.core.models import App

MAX_LENGTH = 1200
_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


def parse_dpkg(text: str) -> str:
    """dpkg's Description: a summary line, then lines indented by one space; " ." is a blank."""
    summary, _, rest = text.strip().partition("\n")
    body = textwrap.dedent(rest)
    paragraphs = [" ".join(p.split()) for p in re.split(r"^\.$", body, flags=re.MULTILINE)]
    return "\n\n".join(filter(None, [summary, *paragraphs]))


def parse_snap_yaml(text: str) -> str:
    """Only `summary:` and `description:`; the stdlib has no YAML parser."""
    found = {}
    for key in ("summary", "description"):
        match = re.search(rf"^{key}:[ \t]*(.*)\n?((?:(?:[ \t].*)?\n?)*)", text, re.MULTILINE)
        if not match:
            continue
        first, block = match[1].strip(), textwrap.dedent(match[2]).strip()
        if first[:1] in ("|", ">"):
            first = ""
        found[key] = "\n".join(filter(None, [first.strip("'\""), block]))
    return "\n\n".join(filter(None, found.values()))


def parse_metainfo(text: str) -> str:
    """Untranslated summary and description of an AppStream file."""
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return ""
    paragraphs = [root.findtext("summary", "")]
    description = root.find("description")
    for element in description.iter() if description is not None else ():
        if element.tag in ("p", "li") and _LANG not in element.attrib:
            words = " ".join("".join(element.itertext()).split())
            paragraphs.append(f"• {words}" if element.tag == "li" and words else words)
    return "\n\n".join(filter(None, (p.strip() for p in paragraphs)))


def _output(argv: list[str]) -> str:
    return host.run(argv).stdout


def _from_package(app: App) -> str:
    if app.source == "apt":
        return parse_dpkg(_output(["dpkg-query", "-W", "-f=${Description}", app.package]))
    if app.source == "snap":
        return parse_snap_yaml(_output(["cat", f"/snap/{app.package}/current/meta/snap.yaml"]))
    if app.source == "flatpak":
        for base in (Path("/var/lib/flatpak"), Path.home() / ".local/share/flatpak"):
            folder = base / "app" / app.package / "current/active/files/share"
            for name in (f"metainfo/{app.package}.metainfo.xml", f"appdata/{app.package}.appdata.xml",
                         f"metainfo/{app.package}.appdata.xml"):
                if text := parse_metainfo(_output(["cat", str(folder / name)])):
                    return text
    return ""


def _launcher_comment(app: App) -> str:
    name = f"{app.desktop_id.removesuffix('.desktop')}.desktop"
    # The user's own launcher comes last in the list and wins, as on the desktop.
    for folder in reversed(facts._desktop_dirs()):
        if found := re.search(r"^Comment=(.+)$", _output(["cat", f"{folder}/{name}"]), re.MULTILINE):
            return found[1].strip()
    return ""


def find_path(app: App) -> str:
    """Slow. The app's folder (flatpak, snap) or program, else its launcher file. Empty if unknown."""
    if app.source == "flatpak" and app.package:
        return _output(["flatpak", "info", "--show-location", app.package]).strip()
    if app.source == "snap" and app.package:
        return f"/snap/{app.package}/current"
    if program := usage._executable(app):
        if found := _output(["sh", "-c", 'command -v -- "$1"', "sh", program]).strip():
            return found
    # Web apps and wrappers like `env` have no program of their own.
    name = f"{app.desktop_id.removesuffix('.desktop')}.desktop"
    for folder in reversed(facts._desktop_dirs()):
        if host.run(["test", "-f", f"{folder}/{name}"]).returncode == 0:
            return f"{folder}/{name}"
    return ""


def find(app: App) -> str:
    """Slow (runs host commands): never call it on the UI thread. Empty when nothing is known."""
    # A web app's package is not its own: only its launcher describes it.
    text = ("" if app.is_web_app or not app.package else _from_package(app)) or _launcher_comment(app)
    return text if len(text) <= MAX_LENGTH else text[:MAX_LENGTH].rsplit(" ", 1)[0] + "…"
