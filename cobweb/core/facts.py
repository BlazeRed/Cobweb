"""Collect from the host what the cleanup rules need. Slow: never call on the UI thread."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from cobweb.core import host, sizes, usage
from cobweb.core.models import App


@dataclass(frozen=True)
class SnapRevision:
    name: str
    revision: str
    size_bytes: int
    version: str = ""
    current: str = ""  # version of the revision in use


@dataclass(frozen=True)
class Runtime:
    source: str  # snap, flatpak
    name: str  # snap name, or flatpak ref
    size_bytes: int
    users: tuple[str, ...]  # empty: nothing uses it
    version: str = ""  # snaps only; a flatpak ref already names its branch


@dataclass
class Facts:
    default_browser: str = ""  # desktop id
    preinstalled: frozenset[str] = frozenset()  # packages Ubuntu ships with
    categories: dict[str, tuple[str, ...]] = field(default_factory=dict)  # by desktop id
    installed_before: dict[str, datetime] = field(default_factory=dict)  # by desktop id
    old_revisions: list[SnapRevision] = field(default_factory=list)
    runtimes: list[Runtime] = field(default_factory=list)


def parse_disabled_revisions(text: str) -> list[tuple[str, str]]:
    """(name, revision) of the disabled rows of `snap list --all`."""
    rows = (line.split() for line in text.splitlines()[1:])
    return [(row[0], row[2]) for row in rows if len(row) >= 4 and "disabled" in row[-1].split(",")]


def snap_runtimes(yamls: dict[str, str], connections: str) -> dict[str, tuple[str, ...]]:
    """Map each base or content snap to the snaps that use it.

    yamls is {snap name: its snap.yaml}, connections is `snap connections --all`.
    """
    users = {name: set() for name, text in yamls.items() if re.search(r"^type: base$", text, re.MULTILINE)}
    for line in connections.splitlines():
        fields = line.split()
        if len(fields) < 3 or not fields[0].startswith("content"):
            continue
        plug, slot = fields[1].split(":")[0], fields[2].split(":")[0]
        if slot not in yamls:
            continue
        users.setdefault(slot, set())
        if plug not in ("-", slot):
            users[slot].add(plug)
    for name, text in yamls.items():
        if (base := re.search(r"^base: (\S+)$", text, re.MULTILINE)) and base[1] in users:
            users[base[1]].add(name)
    return {name: tuple(sorted(found)) for name, found in users.items()}


def flatpak_runtimes(apps_text: str, runtimes_text: str) -> list[Runtime]:
    """From `flatpak list --app --columns=application,runtime` and
    `flatpak list --runtime --columns=ref,size`."""
    users = {}
    for line in apps_text.splitlines():
        app_id, _, ref = line.strip().partition("\t")
        users.setdefault(ref, []).append(app_id)
    runtimes = []
    for ref, size in sizes.parse_flatpak_sizes(runtimes_text).items():
        # Extensions (GL, codecs, ...) follow their platform; SDKs are installed on purpose.
        if ref.split("/")[0].endswith(".Platform"):
            runtimes.append(Runtime("flatpak", ref, size, tuple(sorted(users.get(ref, [])))))
    return runtimes


def parse_depends(text: str) -> frozenset[str]:
    """Package names from `apt-cache depends` of the Ubuntu metapackages."""
    return frozenset(re.findall(r"(?:Depends|Recommends): ([^\s<>:]+)", text))


def parse_categories(text: str) -> dict[str, tuple[str, ...]]:
    """From `grep -H -m1 ^Categories= <dirs>/*.desktop`, by desktop id."""
    categories = {}
    for line in text.splitlines():
        path, _, value = line.partition(".desktop:Categories=")
        if value:
            categories[path.rsplit("/", 1)[-1]] = tuple(filter(None, value.split(";")))
    return categories


def _desktop_dirs() -> list[str]:
    data = Path.home() / ".local" / "share"
    return [
        "/usr/share/applications",
        "/var/lib/snapd/desktop/applications",
        "/var/lib/flatpak/exports/share/applications",
        f"{data}/flatpak/exports/share/applications",
        f"{data}/applications",
    ]


def _snap_file(name: str, revision: str) -> str:
    return f"/var/lib/snapd/snaps/{name}_{revision}.snap"


def _file_sizes(paths: list[str]) -> dict[str, int]:
    if not paths:
        return {}
    lines = sizes._output(["stat", "-c", "%s %n", *paths]).splitlines()
    return {path: int(size) for size, path in (line.split(" ", 1) for line in lines)}


def _collect_snaps(facts: Facts) -> None:
    current = sizes.parse_snap_list(sizes._output(["snap", "list", "--unicode=never"]))
    if not current:
        return
    everything = sizes._output(["snap", "list", "--all", "--unicode=never"])
    disabled = parse_disabled_revisions(everything)
    versions = {(row[0], row[2]): row[1] for row in map(str.split, everything.splitlines()) if len(row) >= 3}
    yamls = {name: sizes._output(["cat", f"/snap/{name}/current/meta/snap.yaml"]) for name in current}
    users = snap_runtimes(yamls, sizes._output(["snap", "connections", "--all"]))
    files = _file_sizes(
        [_snap_file(*item) for item in disabled] + [_snap_file(name, current[name][1]) for name in users]
    )
    facts.old_revisions = [
        SnapRevision(*item, files.get(_snap_file(*item), 0), versions[item], current.get(item[0], ("",))[0])
        for item in disabled
    ]
    facts.runtimes += [
        Runtime(
            "snap", name, files.get(_snap_file(name, current[name][1]), 0), found,
            f"{current[name][0]} (revision {current[name][1]})",
        )
        for name, found in users.items()
    ]


def _age_paths(app: App) -> list[str]:
    """Paths whose modification time is not older than the install of the app."""
    if app.source == "apt":
        return [f"/var/lib/dpkg/info/{app.package}{arch}.list" for arch in ("", ":amd64", ":arm64")]
    if app.source == "snap":
        return [f"/snap/{app.package}"]
    if app.source == "flatpak":
        data = Path.home() / ".local" / "share"
        return [f"{root}/app/{app.package}" for root in ("/var/lib/flatpak", data / "flatpak")]
    return []


def _collect_ages(apps: list[App], facts: Facts) -> None:
    pairs = [(app, path) for app in apps for path in _age_paths(app)]
    for (app, _), times in zip(pairs, usage._stat([path for _, path in pairs])):
        if times:
            facts.installed_before[app.desktop_id] = datetime.fromtimestamp(times[1]).astimezone()
    for app in apps:
        known = facts.installed_before.get(app.desktop_id)
        if app.install_date and (known is None or app.install_date < known):
            facts.installed_before[app.desktop_id] = app.install_date


def collect(apps: list[App]) -> Facts:
    facts = Facts(default_browser=sizes._output(["xdg-settings", "get", "default-web-browser"]).strip())
    metapackages = ["ubuntu-minimal", "ubuntu-standard", "ubuntu-desktop-minimal", "ubuntu-desktop"]
    facts.preinstalled = parse_depends(sizes._output(["apt-cache", "depends", *metapackages]))
    # The shell expands the globs; the folder paths are passed as arguments, not as script text.
    script = 'for dir; do grep -H -m1 "^Categories=" "$dir"/*.desktop 2>/dev/null; done'
    facts.categories = parse_categories(sizes._output(["sh", "-c", script, "sh", *_desktop_dirs()]))
    _collect_ages(apps, facts)
    _collect_snaps(facts)
    facts.runtimes += flatpak_runtimes(
        sizes._output(["flatpak", "list", "--app", "--columns=application,runtime"]),
        sizes._output(["flatpak", "list", "--runtime", "--columns=ref,size"]),
    )
    return facts
