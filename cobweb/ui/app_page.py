"""Everything Cobweb knows about one app."""

import threading

from gi.repository import Adw, GLib, Gtk

from cobweb.core import remove, repo, usage
from cobweb.core.models import App
from cobweb.ui import icons
from cobweb.ui.app_row import SOURCE_NAMES

USAGE_SOURCES = {
    "gnome": "GNOME usage history",
    "atime": "Last access to the program file (approximate)",
    "data-dir": "Last change in the app's data folder (approximate)",
}


def _row(title: str, value: str) -> Adw.ActionRow:
    return Adw.ActionRow(
        title=title, subtitle=value, use_markup=False, subtitle_selectable=True, css_classes=["property"]
    )


class AppPage(Adw.NavigationPage):
    def __init__(self, app: App, reasons: list[str], on_remove):
        super().__init__(title=app.name)
        icon = Gtk.Image(pixel_size=96)
        icons.set_app_icon(icon, app.icon)
        name = Gtk.Label(label=app.name, wrap=True, justify=Gtk.Justification.CENTER, css_classes=["title-1"])
        button = Gtk.Button(label="Remove", halign=Gtk.Align.CENTER, css_classes=["pill", "destructive-action"])
        button.set_sensitive(bool(remove.app_command(app)))
        button.connect("clicked", lambda _: on_remove(app))

        why = Adw.PreferencesGroup(title="Why It Is Suggested", visible=bool(reasons))
        for reason in reasons:
            why.add(Adw.ActionRow(title=reason, use_markup=False))

        package = Adw.PreferencesGroup()
        package.add(_row("Source", SOURCE_NAMES.get(app.source, app.source)))
        if app.source == "apt" and app.package:
            self._repo = _row("Repository", "Looking up…")
            package.add(self._repo)
            threading.Thread(target=self._find_repo, args=(app.package,), daemon=True).start()
        size = "Unknown" if app.size_bytes is None else GLib.format_size(app.size_bytes)
        for title, value in (
            ("Package", app.package),
            ("Version", app.version),
            ("Size", size),
            ("Installed", f"{app.install_date:%Y-%m-%d}" if app.install_date else "Unknown"),
            ("Location", app.location),
        ):
            if value:
                package.add(_row(title, value))

        use = Adw.PreferencesGroup(title="Usage")
        use.add(_row("Last used", usage.last_used_label(app)))
        if app.usage_source:
            use.add(_row("Based on", USAGE_SOURCES.get(app.usage_source, app.usage_source)))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24, margin_top=24, margin_bottom=24,
                      margin_start=12, margin_end=12)
        for widget in (icon, name, button, why, package, use):
            box.append(widget)
        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=Adw.Clamp(child=box)))
        view.add_top_bar(Adw.HeaderBar(show_title=False))
        self.set_child(view)

    def _find_repo(self, package: str) -> None:
        try:
            origin = repo.find(package)
        except Exception:  # the page must not stay on "Looking up…"
            origin = None
        GLib.idle_add(self._repo.set_subtitle, origin or "Unknown")
