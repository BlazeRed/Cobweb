"""Apply the source colours from the settings and let the user change them."""

from gi.repository import Adw, Gdk, Gio, Gtk

from cobweb.core import colors
from cobweb.core.inventory import SOURCES

# Same names as in the sidebar.
TITLES = {"apt": "apt", "snap": "Snap", "flatpak": "Flatpak", "appimage": "AppImage", "local": "Local"}


def _key(source: str) -> str:
    return f"color-{source}"


def follow(settings: Gio.Settings, display: Gdk.Display) -> None:
    """Style the pills and dots now and again on every settings change."""
    provider = Gtk.CssProvider()

    style = Adw.StyleManager.get_default()

    def load(*_):
        provider.load_from_string(colors.css({s: settings.get_string(_key(s)) for s in SOURCES}, style.get_dark()))

    style.connect("notify::dark", load)

    settings.connect("changed", load)
    load()
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def _rgba(text: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    rgba.parse(text)
    return rgba


def _hex(rgba: Gdk.RGBA) -> str:
    return "#" + "".join(f"{round(c * 255):02x}" for c in (rgba.red, rgba.green, rgba.blue))


def preferences_group(settings: Gio.Settings) -> Adw.PreferencesGroup:
    group = Adw.PreferencesGroup(title="Source Colors")
    buttons = {}

    def chosen(button, _, source):
        if _hex(button.get_rgba()) != settings.get_string(_key(source)):
            settings.set_string(_key(source), _hex(button.get_rgba()))

    for source in SOURCES:
        button = Gtk.ColorDialogButton(
            dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER,
            rgba=_rgba(settings.get_string(_key(source))),
        )
        button.connect("notify::rgba", chosen, source)
        row = Adw.ActionRow(title=TITLES[source], activatable_widget=button)
        row.add_suffix(button)
        group.add(row)
        buttons[source] = button

    def restore(_):
        for source, button in buttons.items():
            settings.reset(_key(source))
            button.set_rgba(_rgba(settings.get_string(_key(source))))

    reset = Gtk.Button(label="Restore Defaults", css_classes=["flat"])
    reset.connect("clicked", restore)
    group.set_header_suffix(reset)
    return group
