"""Load every app with all its details, then filter and sort the result."""

from pathlib import Path

from cobweb.core import gpk, host, sizes, usage
from cobweb.core.models import App

SOURCES = ("apt", "snap", "flatpak", "appimage", "local")
SORT_ORDERS = ("name", "size", "last-used")


def _gpk_output(path: str, command: str, *options: str) -> str:
    result = host.run([path, command, "--json", *options], timeout=300)
    if result.returncode != 0:
        raise gpk.GpkError(f"gpk {command} failed: {result.stderr.strip() or f'exit code {result.returncode}'}")
    return result.stdout


def load(fresh: bool = False) -> list[App]:
    """Slow (runs host commands): never call it on the UI thread.

    fresh skips gpk's app cache, needed right after a removal.
    """
    path = gpk.detect().path
    apps = gpk.load_apps(_gpk_output(path, "apps", *(["--no-cache"] if fresh else [])))
    sizes.apply_sizes(apps)
    usage.apply_usage(apps)
    usage.apply_install_dates(apps)
    return apps


def export(target: Path) -> None:
    """Slow. Save gpk's list of every installed package as JSON.

    gpk prints it and Cobweb writes the file: the path from the file chooser
    can be a sandbox path that is only meant for Cobweb.
    """
    target.write_text(_gpk_output(gpk.find(), "export", "--no-cache", "-q"), encoding="utf-8")


def matches(app: App, query: str, source: str | None) -> bool:
    if source and app.source != source:
        return False
    query = query.strip().casefold()
    return query in app.name.casefold() or query in app.package.casefold()


def sort_key(app: App, order: str) -> tuple:
    name = app.name.casefold()
    if order == "size":  # largest first, unknown sizes last
        return (app.size_bytes is None, -(app.size_bytes or 0), name)
    if order == "last-used":  # oldest first, apps without a record before all
        return (app.last_used is not None, app.last_used.timestamp() if app.last_used else 0, name)
    return (name,)
