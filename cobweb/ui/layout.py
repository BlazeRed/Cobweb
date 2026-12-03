"""Page layout shared by the list, Suggestions, Runtimes and app details."""

from gi.repository import Adw, Gtk

# The content grows with the window up to this width.
MAX_WIDTH = 1100
SIDE_MARGIN = 48


def scrolled(child: Gtk.Widget) -> Gtk.ScrolledWindow:
    for side, margin in (("top", 24), ("bottom", 24), ("start", SIDE_MARGIN), ("end", SIDE_MARGIN)):
        child.set_property(f"margin-{side}", margin)
    clamp = Adw.Clamp(child=child, maximum_size=MAX_WIDTH, tightening_threshold=MAX_WIDTH)
    return Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER)


def groups_page(groups: list[Gtk.Widget]) -> Gtk.ScrolledWindow:
    """Like Adw.PreferencesPage, which cannot be wider than its fixed clamp."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
    for group in groups:
        box.append(group)
    return scrolled(box)
