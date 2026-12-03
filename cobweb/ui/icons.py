"""Show the icons of host apps, also from inside the Flatpak sandbox."""

from pathlib import Path

from gi.repository import Gdk, Gtk

from cobweb.core import host

FALLBACK = "application-x-executable"


def _host_path(path: str) -> str:
    # --filesystem=host-os mounts the host /usr under /run/host.
    return f"/run/host{path}" if host.IN_FLATPAK and path.startswith("/usr/") else path


def add_host_search_paths() -> None:
    if not host.IN_FLATPAK:
        return
    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    data = Path.home() / ".local" / "share"
    for path in (
        "/run/host/usr/share/icons",
        "/run/host/usr/share/pixmaps",
        "/var/lib/flatpak/exports/share/icons",
        data / "flatpak" / "exports" / "share" / "icons",
        data / "icons",
    ):
        theme.add_search_path(str(path))


def set_app_icon(image: Gtk.Image, icon: str) -> None:
    """icon is a theme icon name or an absolute host path."""
    # ponytail: icons in other folders (for example under ~/.local/<app>) show
    # the generic icon; reading them needs access to the whole home folder.
    if icon.startswith("/") and Path(_host_path(icon)).is_file():
        image.set_from_file(_host_path(icon))
        return
    theme = Gtk.IconTheme.get_for_display(image.get_display())
    image.set_from_icon_name(icon if icon and theme.has_icon(icon) else FALLBACK)
