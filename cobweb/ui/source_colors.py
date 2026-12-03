"""Apply the source colours from the settings and let the user change them."""

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from cobweb.core import colors
from cobweb.core.inventory import SOURCES

# Same names as in the sidebar.
TITLES = {"apt": "apt", "snap": "Snap", "flatpak": "Flatpak", "appimage": "AppImage", "local": "Local"}


def _key(source: str) -> str:
    return f"color-{source}"


def color_of(settings: Gio.Settings, source: str) -> str:
    """The five known sources have a key each; any other one shares "extra-colors"."""
    if source in SOURCES:
        return settings.get_string(_key(source))
    return settings.get_value("extra-colors").unpack().get(source) or colors.default_color(source)


def _set_color(settings: Gio.Settings, source: str, color: str) -> None:
    if source in SOURCES:
        settings.set_string(_key(source), color)
    else:
        chosen = {**settings.get_value("extra-colors").unpack(), source: color}
        settings.set_value("extra-colors", GLib.Variant("a{ss}", chosen))


def follow(settings: Gio.Settings, display: Gdk.Display):
    """Style the pills and dots now and again on every settings change.

    Returns a function to call with the unknown sources a scan found.
    """
    provider = Gtk.CssProvider()
    style = Adw.StyleManager.get_default()
    extra = []

    def load(*_):
        found = {source: color_of(settings, source) for source in (*SOURCES, *extra)}
        provider.load_from_string(colors.css(found, style.get_dark()))

    def show(sources):
        extra[:] = sources
        load()

    style.connect("notify::dark", load)
    settings.connect("changed", load)
    load()
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    return show


def _rgba(text: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    rgba.parse(text)
    return rgba


def _hex(rgba: Gdk.RGBA) -> str:
    return "#" + "".join(f"{round(c * 255):02x}" for c in (rgba.red, rgba.green, rgba.blue))


def preferences_group(settings: Gio.Settings, extra: list[str]) -> Adw.PreferencesGroup:
    group = Adw.PreferencesGroup(title="Source Colors")
    buttons = {}

    def chosen(button, _, source):
        if _hex(button.get_rgba()) != color_of(settings, source):
            _set_color(settings, source, _hex(button.get_rgba()))

    for source in (*SOURCES, *extra):
        button = Gtk.ColorDialogButton(
            dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER,
            rgba=_rgba(color_of(settings, source)),
        )
        button.connect("notify::rgba", chosen, source)
        row = Adw.ActionRow(title=TITLES.get(source, source), use_markup=False, activatable_widget=button)
        row.add_suffix(button)
        group.add(row)
        buttons[source] = button

    def restore(_):
        settings.reset("extra-colors")
        for source, button in buttons.items():
            if source in SOURCES:
                settings.reset(_key(source))
            button.set_rgba(_rgba(color_of(settings, source)))

    reset = Gtk.Button(label="Restore Defaults", css_classes=["flat"])
    reset.connect("clicked", restore)
    group.set_header_suffix(reset)
    return group
