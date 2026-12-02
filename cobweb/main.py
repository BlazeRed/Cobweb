import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gtk  # noqa: E402

from cobweb.ui import icons  # noqa: E402
from cobweb.ui.window import CobwebWindow  # noqa: E402

APP_ID = "io.github.BlazeRed.Cobweb"


class CobwebApplication(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_startup(self):
        Adw.Application.do_startup(self)
        # Dark only for now.
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        css = Gtk.CssProvider()
        css.load_from_path(str(Path(__file__).parent / "ui" / "style.css"))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        icons.add_host_search_paths()

    def do_activate(self):
        window = self.props.active_window or CobwebWindow(self)
        window.present()


def main():
    return CobwebApplication().run(sys.argv)
