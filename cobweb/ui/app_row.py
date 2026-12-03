"""One app in the list. The ListView reuses rows, so bind() sets every value."""

from gi.repository import GLib, Gtk, Pango

from cobweb.core import remove, usage
from cobweb.core.inventory import SOURCES
from cobweb.core.models import App
from cobweb.ui import icons

SOURCE_NAMES = {"apt": "apt", "snap": "snap", "flatpak": "flatpak", "appimage": "AppImage", "local": "local"}


def set_pill(label: Gtk.Label, source: str) -> None:
    label.set_label(SOURCE_NAMES.get(source, source))
    label.set_css_classes(["source-pill", *([source] if source in SOURCES else [])])


class ItemRow(Gtk.Box):
    """Icon, name and reason, source, size, Remove and an optional details arrow."""

    def __init__(self, icon, name, detail, source, size, on_remove=None, on_details=None):
        super().__init__(spacing=12, css_classes=["app-row", "item-row"])
        image = Gtk.Image(pixel_size=32)
        icons.set_app_icon(image, icon)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        for text, classes in ((name, []), (detail, ["caption", "dim-label"])):
            titles.append(Gtk.Label(
                label=text, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=classes
            ))
        pill = Gtk.Label(valign=Gtk.Align.CENTER, width_chars=8)
        set_pill(pill, source)
        remove_button = Gtk.Button(
            label="Remove", valign=Gtk.Align.CENTER, sensitive=bool(on_remove), css_classes=["remove-button"]
        )
        # Kept in the row even without details, so the columns stay aligned.
        arrow = Gtk.Button(
            icon_name="go-next-symbolic", tooltip_text=f"Details for {name}", valign=Gtk.Align.CENTER,
            css_classes=["flat"], opacity=1 if on_details else 0, sensitive=bool(on_details),
        )
        for button, action in ((remove_button, on_remove), (arrow, on_details)):
            if action:
                button.connect("clicked", lambda _, action=action: action())
        for widget in (
            image, titles, pill, Gtk.Label(label=size, xalign=1, width_chars=9, css_classes=["numeric"]),
            remove_button, arrow,
        ):
            self.append(widget)


class AppRow(Gtk.Box):
    # Not an Adw.ActionRow: libadwaita allows those only inside a Gtk.ListBox.
    def __init__(self, on_remove):
        super().__init__(spacing=12, css_classes=["app-row"])
        self._icon = Gtk.Image(pixel_size=32)
        self._name = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self._version = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["caption", "dim-label"])
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        titles.append(self._name)
        titles.append(self._version)
        self._pill = Gtk.Label(valign=Gtk.Align.CENTER, width_chars=8, css_classes=["source-pill"])
        self._size = Gtk.Label(xalign=1, width_chars=9, css_classes=["numeric"])
        self._last_used = Gtk.Label(xalign=1, width_chars=22, css_classes=["dim-label", "numeric"])
        self._app = None
        self._remove = Gtk.Button(label="Remove", valign=Gtk.Align.CENTER)
        self._remove.connect("clicked", lambda _: on_remove(self._app))
        for widget in (self._icon, titles, self._pill, self._size, self._last_used, self._remove):
            self.append(widget)

    def bind(self, app: App) -> None:
        self._app = app
        self._remove.set_sensitive(bool(remove.app_command(app)))
        self._name.set_label(app.name)
        self._version.set_label(app.version)
        self._version.set_visible(bool(app.version))
        icons.set_app_icon(self._icon, app.icon)
        set_pill(self._pill, app.source)
        self._size.set_label("?" if app.size_bytes is None else GLib.format_size(app.size_bytes))
        self._last_used.set_label(usage.last_used_label(app))
