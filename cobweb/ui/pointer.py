"""Show the hand pointer over everything that reacts to a click."""

from gi.repository import Gtk

CLICKABLE = (Gtk.Button, Gtk.MenuButton, Gtk.CheckButton, Gtk.Switch)


def _clickable(widget: Gtk.Widget | None) -> Gtk.Widget | None:
    while widget:
        if isinstance(widget, CLICKABLE) or (isinstance(widget, Gtk.ListBoxRow) and widget.get_activatable()):
            return widget
        widget = widget.get_parent()
    return None


def show_hand(window: Gtk.Window) -> None:
    """GTK CSS has no cursor property: set it on whatever the pointer reaches.

    One window controller also covers dialogs and widgets built later.
    ponytail: popover menus are separate surfaces and keep the arrow.
    """

    def moved(_, x, y):
        widget = _clickable(window.pick(x, y, Gtk.PickFlags.DEFAULT))
        if widget:
            widget.set_cursor_from_name("pointer")

    motion = Gtk.EventControllerMotion(propagation_phase=Gtk.PropagationPhase.CAPTURE)
    motion.connect("motion", moved)
    window.add_controller(motion)
