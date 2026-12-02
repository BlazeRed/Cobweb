import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw  # noqa: E402

APP_ID = "io.github.BlazeRed.Cobweb"


class CobwebApplication(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_activate(self):
        window = self.props.active_window or self._create_window()
        window.present()

    def _create_window(self):
        placeholder = Adw.StatusPage(
            icon_name=APP_ID,
            title="Cobweb",
            description="Nothing here yet.",
        )
        toolbar_view = Adw.ToolbarView(content=placeholder)
        toolbar_view.add_top_bar(Adw.HeaderBar())
        return Adw.ApplicationWindow(
            application=self,
            title="Cobweb",
            default_width=960,
            default_height=640,
            content=toolbar_view,
        )


def main():
    return CobwebApplication().run(sys.argv)
