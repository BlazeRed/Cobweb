"""The row used for apps and suggestions."""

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
        super().__init__(spacing=12, css_classes=["item-row"])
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


def app_row(app: App, on_remove, on_details) -> Gtk.ListBoxRow:
    used = usage.last_used_label(app)
    if app.last_used:
        used = f"Last used {used}"
    item = ItemRow(
        app.icon, app.name, " · ".join(filter(None, (app.version, used))), app.source,
        "?" if app.size_bytes is None else GLib.format_size(app.size_bytes),
        on_remove=(lambda: on_remove(app)) if remove.app_command(app) else None,
        on_details=lambda: on_details(app),
    )
    return Gtk.ListBoxRow(child=item)
