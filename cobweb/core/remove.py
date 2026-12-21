"""Remove one item: plan() says what will happen, run() does it. Both are slow."""

import re
import shlex
from dataclasses import dataclass, replace
from fnmatch import fnmatch
from pathlib import Path

from cobweb.core import facts, gpk, host, inventory, rules
from cobweb.core.models import App


class RemoveError(Exception):
    """The removal is refused or failed; the message is shown to the user."""


class ProtectedError(RemoveError):
    """Refused because of protected software, but the user may force it."""


@dataclass(frozen=True)
class Plan:
    command: tuple[str, ...]  # exactly what run() executes
    packages: tuple[str, ...] = ()  # everything apt removes
    bytes_freed: int | None = None
    note: str = ""
    protected: tuple[str, ...] = ()  # forced: protected software this removes
    offer_snapshot: bool = False


def _appimage(app: App) -> str | None:
    """The AppImage file the launcher starts, only inside the home folder."""
    try:
        words = shlex.split(app.exec)
    except ValueError:
        return None
    home = f"{Path.home()}/"
    return next(
        (w for w in words if w.casefold().endswith(".appimage") and w.startswith(home) and "/../" not in w), None
    )


def app_command(app: App, force: bool = False) -> tuple[str, ...]:
    """Empty when Cobweb cannot remove the app safely; why_not() says why."""
    if app.is_web_app:
        return ()
    if _is_protected_name(app.package):
        return rules.removal_command(app.source, app.package) if force and not _never_forced(app.package) else ()
    if app.source in ("local", "appimage"):
        # ponytail: AppImages only; /opt and other manual installs are often root-owned, so no trash.
        path = _appimage(app)
        return ("gio", "trash", path) if path else ()
    return rules.removal_command(app.source, app.package)


def can_force(app: App) -> bool:
    """True when only the protected list stops the removal."""
    return not app_command(app) and bool(app_command(app, force=True))


def why_not(app: App) -> str:
    """Why app_command() is empty, for the user. Empty when the app can be removed."""
    if app_command(app):
        return ""
    if app.is_web_app:
        return "This is a web app. Remove it from the browser that installed it."
    if _is_protected_name(app.package):
        if can_force(app):
            return "Your system needs it, so Cobweb protects it."
        return "Your system needs it, so Cobweb never removes it."
    if app.source == "appimage":
        return "Cobweb only moves AppImage files in your home folder to the Trash. This one is somewhere else."
    if app.source == "local":
        return "It was installed by hand, so Cobweb does not know which files belong to it."
    if app.source not in inventory.SOURCES:
        return f"Cobweb does not know how to remove {app.source} apps yet."
    return "The package it belongs to is unknown."


def parse_apt_simulation(text: str) -> tuple[str, ...]:
    """Package names from the "Remv" lines of `apt-get -s remove`."""
    return tuple(re.findall(r"^Remv (\S+)", text, re.MULTILINE))


def _output(argv: list[str]) -> str:
    result = host.run(["env", "LC_ALL=C.UTF-8", *argv])
    if result.returncode != 0:
        raise RemoveError(result.stderr.strip() or f"{argv[0]} failed with exit code {result.returncode}")
    return result.stdout


def _is_protected_name(name: str) -> bool:
    return any(fnmatch(name.partition(":")[0], p) for p in rules.PROTECTED)


def _never_forced(name: str) -> bool:
    return name.partition(":")[0] in rules.NEVER_FORCE


def _refuse_protected(names, force: bool) -> tuple[str, ...]:
    """The protected names that a forced removal takes away; raises when it is not allowed."""
    found = tuple(sorted({n for n in names if _is_protected_name(n)}))
    if not found:
        return ()
    message = f"This would remove protected software: {', '.join(found)}"
    if any(map(_never_forced, found)):
        raise RemoveError(message)
    if not force:
        raise ProtectedError(message)
    return found


def _plan_apt(command: tuple[str, ...], force: bool) -> Plan:
    packages = parse_apt_simulation(_output(["apt-get", "-s", "remove", command[-1]]))
    if not packages:
        raise RemoveError(f"apt would not remove anything: {command[-1]} may already be gone.")
    protected = _refuse_protected(packages, force)
    sizes = _output(["dpkg-query", "-W", "-f=${Installed-Size}\\n", *packages])
    return Plan(command, packages, sum(map(int, sizes.split())) * 1024, "Settings files are kept.", protected)


def _plan_flatpak(command: tuple[str, ...]) -> Plan:
    ref = command[-1]
    for line in _output(["flatpak", "list", "--columns=application,ref,installation"]).splitlines():
        application, full_ref, installation = line.split("\t")
        if ref in (application, full_ref) and installation in ("user", "system"):
            command = (*command[:-1], f"--{installation}", ref)
            return Plan(command, note="Your data in ~/.var/app is kept.")
    raise RemoveError(f"Flatpak does not list {ref}: it may already be gone.")


def _check_still_unused(command: tuple[str, ...], apps: list[App]) -> None:
    """Something may have been installed since the list was loaded."""
    name = command[-1]
    for runtime in facts.collect(apps).runtimes:
        if runtime.name == name:
            if runtime.users:
                raise RemoveError(f"{name} is now used by: {', '.join(runtime.users)}")
            return
    raise RemoveError(f"{name} is not installed any more.")


def plan(command: tuple[str, ...], runtime_check: list[App] | None = None, force: bool = False) -> Plan:
    """Preview one removal command. Pass the loaded apps when the target is a runtime.

    force allows protected software, except rules.NEVER_FORCE.
    """
    if runtime_check is not None:
        _check_still_unused(command, runtime_check)
    planned = _plan(command, force)
    if planned.protected:
        # Without gpk a ticked box would only make the removal fail.
        planned = replace(planned, offer_snapshot=_has_gpk())
    return planned


def _has_gpk() -> bool:
    try:
        gpk.find()
    except gpk.GpkNotFound:
        return False
    return True


def _plan(command: tuple[str, ...], force: bool) -> Plan:
    if command[:3] == ("pkexec", "apt-get", "remove"):
        return _plan_apt(command, force)
    if command[:3] == ("pkexec", "snap", "remove"):
        return Plan(command, protected=_refuse_protected([command[-1]], force))
    if command[:2] == ("flatpak", "uninstall"):
        protected = _refuse_protected([command[-1]], force)
        return replace(_plan_flatpak(command), protected=protected)
    if command[:2] == ("gio", "trash"):
        return Plan(command, note="The file goes to the Trash. Empty it to free the space.")
    raise RemoveError("Cobweb does not know how to remove this.")


def with_launcher(command: tuple[str, ...], desktop_id: str) -> tuple[str, ...]:
    """Also trash the user's own launcher, or the AppImage stays in the list."""
    launcher = Path.home() / ".local/share/applications" / f"{desktop_id.removesuffix('.desktop')}.desktop"
    if command[:2] == ("gio", "trash") and host.run(["test", "-f", str(launcher)]).returncode == 0:
        return (*command, str(launcher))
    return command


def run(planned: Plan, snapshot: bool = False) -> bool:
    """Execute the plan. False if the user dismissed the password prompt."""
    if snapshot:
        # A failed snapshot stops the removal: the user asked for it first.
        result = host.run([gpk.find(), "snapshot", "save", "-q"], timeout=300)
        if result.returncode != 0:
            raise RemoveError(f"Snapshot failed, nothing removed.\n{result.stderr.strip()}")
    # No timeout and no --watch-bus: killing apt halfway can break dpkg.
    result = host.run(list(planned.command), timeout=None, watch=False)
    if planned.command[0] == "pkexec" and result.returncode == 126:
        return False
    if result.returncode != 0:
        raise RemoveError(result.stderr.strip() or result.stdout.strip() or f"Exit code {result.returncode}")
    return True
