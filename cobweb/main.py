import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw  # noqa: E402

from cobweb.core import gpk  # noqa: E402

APP_ID = "io.github.BlazeRed.Cobweb"
GPK_URL = "https://github.com/neur0map/glazepkg"


def gpk_status_page() -> Adw.StatusPage:
    # ponytail: detect() runs on the main thread (~50 ms); move to the worker in M6.
    try:
        found = gpk.detect()
    except gpk.GpkNotFound:
        return Adw.StatusPage(
            icon_name="dialog-warning-symbolic",
            title="gpk Not Found",
            description=f"Cobweb needs gpk to list your apps.\nInstall it from {GPK_URL}, then restart Cobweb.",
        )
    except gpk.GpkError as error:
        return Adw.StatusPage(
            icon_name="dialog-error-symbolic",
            title="gpk Cannot Be Used",
            description=str(error),
        )
    return Adw.StatusPage(
        icon_name=APP_ID,
        title="gpk Found",
        description=f"{found.path}\nversion {found.version}, schema {found.schema}",
    )


class CobwebApplication(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_activate(self):
        window = self.props.active_window or self._create_window()
        window.present()

    def _create_window(self):
        toolbar_view = Adw.ToolbarView(content=gpk_status_page())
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
