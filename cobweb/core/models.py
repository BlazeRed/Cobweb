"""Data types shared by the core and the UI."""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class App:
    desktop_id: str
    name: str
    source: str  # apt, snap, flatpak, local
    package: str
    version: str
    size_bytes: int | None  # None: unknown, not zero
    location: str
    icon: str
    install_date: datetime | None = None
    last_used: datetime | None = None
    usage_score: float | None = None
    is_web_app: bool = False
