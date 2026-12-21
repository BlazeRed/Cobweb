"""Decide what to suggest for removal. Pure functions; print: python3 -m cobweb.core.rules"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from fnmatch import fnmatch

from cobweb.core.facts import Facts, SnapRevision
from cobweb.core.models import App

UNUSED_DAYS = 90
PROTECTED = (
    "gnome-shell", "gnome-session", "gdm3", "nautilus", "gnome-control-center", "gnome-terminal", "ptyxis",
    "gnome-software", "ubuntu-desktop*", "snapd", "snap-store", "flatpak", "apt", "dpkg",
    "io.github.BlazeRed.Cobweb", "firmware-updater", "snapd-desktop-integration",
)
# Protected even when the user forces a removal: losing these cannot be undone from here.
NEVER_FORCE = ("apt", "dpkg", "io.github.BlazeRed.Cobweb")
# Desktop file categories of system tools.
SYSTEM_CATEGORIES = {"System", "Settings"}


@dataclass(frozen=True)
class Suggestion:
    kind: str  # orphan-runtime, old-revision, no-recent-use, unused, duplicate
    target: str
    reason: str
    bytes_freed: int
    command: tuple[str, ...]  # exact removal command

    @property
    def source(self) -> str:
        """Read from the command; empty when there is none."""
        return next((s for s, tool in (("apt", "apt-get"), ("snap", "snap"), ("flatpak", "flatpak"))
                     if tool in self.command), "")

    @property
    def uncertain(self) -> bool:
        """Shown in the separate "Check these" group and not counted as reclaimable."""
        return self.kind == "no-recent-use"


def removal_command(source: str, package: str) -> tuple[str, ...]:
    """Empty when Cobweb has no safe way to remove it (local, AppImage)."""
    if not package:
        return ()
    return {
        "apt": ("pkexec", "apt-get", "remove", "-y", package),
        "snap": ("pkexec", "snap", "remove", package),
        "flatpak": ("flatpak", "uninstall", "-y", package),
    }.get(source, ())


def _is_protected(app: App, facts: Facts) -> bool:
    """The default browser, core packages, and any system app or tool."""
    return (
        app.desktop_id.removesuffix(".desktop") == facts.default_browser.removesuffix(".desktop")
        or any(fnmatch(name, pattern) for name in (app.package, app.desktop_id) for pattern in PROTECTED)
        or (app.source in ("apt", "snap") and app.package in facts.preinstalled)
        or not SYSTEM_CATEGORIES.isdisjoint(facts.categories.get(app.desktop_id, ()))
    )


def removable(apps: list[App], facts: Facts) -> list[list[App]]:
    """Apps grouped by the package that removes them; one protected app protects its package."""
    packages = {}
    for app in apps:
        packages.setdefault((app.source, app.package), []).append(app)
    return [
        group
        for (source, package), group in packages.items()
        if removal_command(source, package) and not any(_is_protected(app, facts) for app in group)
    ]


def _latest_use(group: list[App]) -> App | None:
    return max((app for app in group if app.last_used), key=lambda app: app.last_used, default=None)


def unused(groups: list[list[App]], installed_before: dict, now: datetime, days: int) -> list[Suggestion]:
    """Not used for `days`, heaviest and oldest first."""
    limit = now - timedelta(days=days)
    ranked = []
    for group in groups:
        app = _latest_use(group)
        if app:
            if app.last_used >= limit:
                continue
            age = now - app.last_used
            if app.usage_source == "gnome":
                kind, reason = "unused", f"Last used {app.last_used:%Y-%m-%d}"
            else:
                kind = "no-recent-use"
                what = "data folder last changed" if app.usage_source == "data-dir" else "program last read"
                reason = f"No recent use recorded; {what} {app.last_used:%Y-%m-%d}"
        else:
            app = group[0]
            # Without a known age the app could have been installed today.
            known = [installed_before.get(each.desktop_id) for each in group]
            if not all(known) or max(known) >= limit:
                continue
            age = now - max(known)
            kind, reason = "no-recent-use", f"No recent use recorded in over {days} days"
        size = max(each.size_bytes or 0 for each in group)
        if len(group) > 1:
            reason += f" (also removes: {', '.join(each.name for each in group if each is not app)})"
        suggestion = Suggestion(kind, app.name, reason, size, removal_command(app.source, app.package))
        ranked.append((size * age.days, suggestion))
    return [suggestion for _, suggestion in sorted(ranked, key=lambda item: -item[0])]


def _old_reason(old: SnapRevision) -> str:
    if old.version and old.current:
        return f"Old copy, version {old.version}; version {old.current} is in use and stays"
    return "Old version that snap keeps"


def old_revisions(facts: Facts) -> list[Suggestion]:
    return [
        Suggestion(
            "old-revision", f"{old.name} (revision {old.revision})", _old_reason(old),
            old.size_bytes, ("pkexec", "snap", "remove", old.name, f"--revision={old.revision}"),
        )
        for old in facts.old_revisions
    ]


def orphan_runtimes(facts: Facts) -> list[Suggestion]:
    return [
        Suggestion(
            "orphan-runtime", runtime.name, "No installed app uses this runtime", runtime.size_bytes,
            removal_command(runtime.source, runtime.name),
        )
        for runtime in facts.runtimes
        if not runtime.users
    ]


def duplicates(groups: list[list[App]], apps: list[App]) -> list[Suggestion]:
    """The same name from two sources: suggest the removable copy used least recently."""
    names = {}
    for app in apps:
        names.setdefault(re.sub(r"[\W_]", "", app.name.casefold()), []).append(app)
    allowed = {id(app) for group in groups if len(group) == 1 for app in group}
    suggestions = []
    for copies in names.values():
        candidates = [app for app in copies if id(app) in allowed]
        if len({app.source for app in copies}) < 2 or not candidates:
            continue
        app = min(candidates, key=lambda a: a.last_used.timestamp() if a.last_used else 0)
        others = ", ".join(sorted({other.source for other in copies if other.source != app.source}))
        if others:
            suggestions.append(
                Suggestion(
                    "duplicate", app.name, f"Also installed from {others}; this is the {app.source} copy",
                    app.size_bytes or 0, removal_command(app.source, app.package),
                )
            )
    return suggestions


def suggest(apps: list[App], facts: Facts, now: datetime | None = None, days: int = UNUSED_DAYS,
            ignored: tuple[str, ...] = ()) -> list[Suggestion]:
    """ignored holds "source:package" keys the user never wants suggested."""
    now = now or datetime.now().astimezone()
    groups = removable(apps, facts)
    # A runtime that is also a protected name (snapd) is never suggested.
    runtimes = [s for s in orphan_runtimes(facts) if not any(fnmatch(s.target, p) for p in PROTECTED)]
    found = runtimes + old_revisions(facts) + unused(groups, facts.installed_before, now, days) + duplicates(groups, apps)
    # A prefix match, so old revisions of an ignored snap go too.
    commands = [removal_command(*key.split(":", 1)) for key in ignored if ":" in key]
    return [s for s in found if not any(c and s.command[:len(c)] == c for c in commands)]


def app_for(suggestion: Suggestion, apps: list[App]) -> tuple[App | None, bool]:
    """The app a suggestion is about, and whether it removes that app itself.

    An old snap revision belongs to an app (for its icon) but does not remove it.
    """
    matches = [
        app for app in apps
        if (command := removal_command(app.source, app.package)) and suggestion.command[:len(command)] == command
    ]
    app = next((a for a in matches if a.name == suggestion.target), matches[0] if matches else None)
    return app, app is not None and removal_command(app.source, app.package) == suggestion.command


def reasons_for(app: App, suggestions: list[Suggestion]) -> list[str]:
    """Why removing this app is suggested; empty if it is not."""
    command = removal_command(app.source, app.package)
    return [s.reason for s in suggestions if command and s.command == command]


def total_bytes(suggestions: list[Suggestion]) -> int:
    """Space freed by the certain suggestions, counting each removal once."""
    return sum({s.command: s.bytes_freed for s in suggestions if not s.uncertain}.values())


def _main() -> None:
    from cobweb.core import facts, inventory

    apps = inventory.load()
    suggestions = suggest(apps, facts.collect(apps))
    for uncertain, title in ((False, "Suggestions"), (True, "Check these")):
        group = [s for s in suggestions if s.uncertain == uncertain]
        print(f"== {title}: {len(group)}")
        for s in group:
            print(f"{s.kind:15} {s.target[:40]:40} {s.bytes_freed / 10**6:9.1f} MB  {s.reason}")
    print(f"{total_bytes(suggestions) / 10**9:.1f} GB reclaimable")


if __name__ == "__main__":
    _main()
