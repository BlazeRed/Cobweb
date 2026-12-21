"""Everything Cobweb knows about one app."""

import threading

from gi.repository import Adw, GLib, Gtk

from cobweb.core import describe, remove, repo, rules, usage
from cobweb.core.models import App
from cobweb.ui import icons, layout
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
    def __init__(self, app: App, reasons: list[str], on_remove, ignored: bool, on_ignore):
        super().__init__(title=app.name)
        icon = Gtk.Image(pixel_size=96)
        icons.set_app_icon(icon, app.icon)
        name = Gtk.Label(label=app.name, wrap=True, justify=Gtk.Justification.CENTER, css_classes=["title-1"])
        button = Gtk.Button(label="Remove", halign=Gtk.Align.CENTER, css_classes=["pill", "remove-button"])
        button.set_sensitive(bool(remove.app_command(app)))
        button.connect("clicked", lambda _: on_remove(app))

        reason = remove.why_not(app)
        blocked = Adw.PreferencesGroup(title="Why It Cannot Be Removed", visible=bool(reason))
        blocked.add(Adw.ActionRow(title=reason, use_markup=False))
        if remove.can_force(app):
            force = Gtk.Button(label="Force Remove…", valign=Gtk.Align.CENTER, css_classes=["destructive-action"])
            force.connect("clicked", lambda _: on_remove(app, force=True))
            blocked.set_header_suffix(force)

        why = Adw.PreferencesGroup(title="Why It Is Suggested", visible=bool(reasons))
        for reason in reasons:
            why.add(Adw.ActionRow(title=reason, use_markup=False))

        # Hidden until a description is found.
        self._text = Gtk.Label(wrap=True, xalign=0, selectable=True, css_classes=["card", "command"])
        self._about = Adw.PreferencesGroup(title="About", visible=False)
        self._about.add(self._text)
        threading.Thread(target=self._find_description, args=(app,), daemon=True).start()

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
        ):
            if value:
                package.add(_row(title, value))
        self._path = _row("Location", "Looking up…")
        package.add(self._path)
        threading.Thread(target=self._find_path, args=(app,), daemon=True).start()

        use = Adw.PreferencesGroup(title="Usage")
        use.add(_row("Last used", usage.last_used_label(app)))
        if app.usage_source:
            use.add(_row("Based on", USAGE_SOURCES.get(app.usage_source, app.usage_source)))

        keep = Adw.SwitchRow(title="Never suggest removing", active=ignored)
        keep.connect("notify::active", lambda *_: on_ignore(keep.get_active()))
        # Only what Cobweb can remove is ever suggested.
        keeping = Adw.PreferencesGroup(visible=bool(rules.removal_command(app.source, app.package)))
        keeping.add(keep)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        for widget in (icon, name, button, blocked, why, self._about, keeping, package, use):
            box.append(widget)
        view = Adw.ToolbarView(content=layout.scrolled(box))
        view.add_top_bar(Adw.HeaderBar(show_title=False))
        self.set_child(view)

    def _find_description(self, app: App) -> None:
        try:
            text = describe.find(app)
        except Exception:  # the page works without a description
            return
        if text:
            GLib.idle_add(self._show_description, text)

    def _show_description(self, text: str) -> None:
        self._text.set_label(text)
        self._about.set_visible(True)

    def _find_path(self, app: App) -> None:
        try:
            path = describe.find_path(app)
        except Exception:  # the page must not stay on "Looking up…"
            path = ""
        GLib.idle_add(self._path.set_subtitle, path or "Unknown")

    def _find_repo(self, package: str) -> None:
        try:
            origin = repo.find(package)
        except Exception:  # the page must not stay on "Looking up…"
            origin = None
        GLib.idle_add(self._repo.set_subtitle, origin or "Unknown")
