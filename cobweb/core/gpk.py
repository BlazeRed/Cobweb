"""Find the gpk tool on the host and read its JSON output."""

import json
import os
from dataclasses import dataclass
from pathlib import Path

from cobweb.core import host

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
