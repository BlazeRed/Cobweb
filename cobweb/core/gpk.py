"""Find the gpk tool on the host and read its JSON output."""

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cobweb.core import host
from cobweb.core.models import App

SUPPORTED_SCHEMAS = {1}


class GpkError(Exception):
    """gpk exists but cannot be used (bad output, unsupported schema)."""


class GpkNotFound(GpkError):
    """gpk is not installed anywhere Cobweb looks."""


@dataclass(frozen=True)
class Gpk:
    path: str
    version: str
    schema: int


def private_copy_path() -> Path:
    """Where Cobweb saves its own copy of gpk (M11).

    In the Flatpak, XDG_DATA_HOME is ~/.var/app/<app id>/data: a real host
    path, so the host can run the file through flatpak-spawn.
    """
    data_home = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(data_home) / "cobweb" / "bin" / "gpk"


def parse_envelope(text: str) -> tuple[str, int, object]:
    """Return (gpk_version, schema, data) from gpk --json output."""
    try:
        envelope = json.loads(text)
        version, schema, data = envelope["gpk_version"], envelope["schema"], envelope["data"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise GpkError(f"gpk returned unexpected output: {error}") from error
    if schema not in SUPPORTED_SCHEMAS:
        raise GpkError(f"gpk JSON schema {schema} is not supported (supported: {sorted(SUPPORTED_SCHEMAS)})")
    return version, schema, data


def find() -> str:
    """Return the path of a gpk executable on the host."""
    result = host.run(["sh", "-c", "command -v gpk"])
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip()
    # go install puts gpk in ~/go/bin, which is often missing from the session PATH.
    for path in (Path.home() / "go" / "bin" / "gpk", private_copy_path()):
        if host.run(["test", "-x", str(path)]).returncode == 0:
            return str(path)
    raise GpkNotFound("gpk was not found in PATH, ~/go/bin or Cobweb's data folder")


def detect() -> Gpk:
    """Find gpk and check that Cobweb understands its JSON output."""
    path = find()
    # `managers` is the fastest command with the standard JSON envelope.
    result = host.run([path, "managers", "--json"], timeout=30)
    if result.returncode != 0:
        raise GpkError(f"{path} failed: {result.stderr.strip() or f'exit code {result.returncode}'}")
    version, schema, _ = parse_envelope(result.stdout)
    return Gpk(path=path, version=version, schema=schema)


def _is_web_app(entry: dict) -> bool:
    """A Chrome or Chromium PWA: a local launcher that opens the browser with --app-id."""
    command = entry.get("exec", "")
    return entry["source"] == "local" and "--app-id=" in command and "chrom" in command


def _install_dates(list_text: str) -> dict[tuple[str, str], datetime]:
    """Map (source, package) to install date from `gpk list --json`."""
    dates = {}
    for package in parse_envelope(list_text)[2]:
        if installed_at := package.get("installed_at"):
            dates[package["source"], package["name"]] = datetime.fromisoformat(installed_at)
    return dates


def load_apps(apps_text: str, list_text: str | None = None) -> list[App]:
    """Turn `gpk apps --json` (and optionally `gpk list --json`) into visible apps."""
    dates = _install_dates(list_text) if list_text else {}
    apps = []
    for entry in parse_envelope(apps_text)[2]:
        if entry.get("no_display"):
            continue
        is_web_app = _is_web_app(entry)
        package = entry.get("package", "")
        # gpk omits the size (or reports "?") when it does not know it. For a PWA
        # it reports the whole browser, but the app itself takes no real space.
        size = 0 if is_web_app else entry.get("size_bytes")
        if entry.get("size") == "?" and not is_web_app:
            size = None
        apps.append(
            App(
                desktop_id=entry["desktop_id"],
                name=entry["name"],
                source=entry["source"],
                package=package,
                version=entry.get("version", ""),
                size_bytes=size,
                location=entry.get("location", ""),
                icon=entry.get("icon", ""),
                exec=entry.get("exec", ""),
                install_date=dates.get((entry["source"], package)),
                is_web_app=is_web_app,
            )
        )
    return apps


def _megabytes(size: int | None) -> str:
    return "?" if size is None else f"{size / 10**6:.1f} MB"


def _main() -> None:
    """Print the apps on this system: python3 -m cobweb.core.gpk"""
    from cobweb.core import sizes, usage

    path = detect().path
    outputs = [host.run([path, command, "--json"], timeout=300).stdout for command in ("apps", "list")]
    apps = load_apps(*outputs)
    sizes.apply_sizes(apps)
    usage.apply_usage(apps)
    usage.apply_install_dates(apps)
    for app in sorted(apps, key=lambda app: app.name.casefold()):
        print(f"{app.source:8} {app.name[:40]:40} {app.version[:24]:24} {_megabytes(app.size_bytes):>10} {usage.last_used_label(app)}")
    print(f"{len(apps)} apps")


if __name__ == "__main__":
    _main()
