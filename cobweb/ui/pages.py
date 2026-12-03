"""The Suggestions and Runtimes pages. Both are rebuilt after every load."""

from gi.repository import Adw, GLib, Gtk

from cobweb.core import rules
from cobweb.core.facts import Runtime

APP_ID = "io.github.BlazeRed.Cobweb"
# Group titles in display order; "no-recent-use" is the separate, uncertain group.
KINDS = {
    "orphan-runtime": "Unused Runtimes",
    "old-revision": "Old Snap Versions",
    "unused": "Unused Apps",
    "duplicate": "Duplicates",
    "no-recent-use": "Check These",
}
CHECK_NOTE = "No recent use is recorded, but you may still use them. Not counted in the total."


def _row(title: str, subtitle: str, size: int) -> Adw.ActionRow:
    row = Adw.ActionRow(title=title, subtitle=subtitle, use_markup=False)
    row.add_suffix(Gtk.Label(label=GLib.format_size(size), css_classes=["numeric"]))
    return row


def _summary(suggestions: list[rules.Suggestion]) -> Adw.PreferencesGroup:
    """Large icon on the left, reclaimable size and counts beside it."""
    uncertain = sum(1 for s in suggestions if s.uncertain)
    certain = len(suggestions) - uncertain
    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER, hexpand=True)
    lines = [
        (GLib.format_size(rules.total_bytes(suggestions)), ["title-1"]),
        (f"can be freed · {certain} suggestion{'' if certain == 1 else 's'}", ["dim-label"]),
    ]
    if uncertain:
        lines.append((f"{uncertain} more to check, not counted", ["caption", "dim-label"]))
    for label, classes in lines:
        text.append(Gtk.Label(label=label, xalign=0, wrap=True, css_classes=classes))
    card = Gtk.Box(spacing=20, css_classes=["card", "summary"])
    card.append(Gtk.Image(icon_name=APP_ID, pixel_size=96))
    card.append(text)
    group = Adw.PreferencesGroup()
    group.add(card)
    return group


def suggestions_page(suggestions: list[rules.Suggestion], on_remove) -> Gtk.Widget:
    if not suggestions:
        return Adw.StatusPage(icon_name=APP_ID, title="Nothing to Suggest")
    page = Adw.PreferencesPage()
    page.add(_summary(suggestions))
    for kind, title in KINDS.items():
        found = [s for s in suggestions if s.kind == kind]
        if not found:
            continue
        group = Adw.PreferencesGroup(title=title, description=CHECK_NOTE if found[0].uncertain else "")
        for suggestion in found:
            row = _row(suggestion.target, suggestion.reason, suggestion.bytes_freed)
            button = Gtk.Button(label="Remove", valign=Gtk.Align.CENTER, sensitive=bool(suggestion.command))
            button.connect("clicked", lambda _, s=suggestion: on_remove(s))
            row.add_suffix(button)
            group.add(row)
        page.add(group)
    return page


def runtimes_page(runtimes: list[Runtime], names: dict[str, str]) -> Gtk.Widget:
    """names maps package to app name; other users keep their package name."""
    if not runtimes:
        return Adw.StatusPage(icon_name=APP_ID, title="No Runtimes Found")
    page = Adw.PreferencesPage()
    for source, title in (("flatpak", "Flatpak"), ("snap", "Snap")):
        found = sorted((r for r in runtimes if r.source == source), key=lambda r: (bool(r.users), r.name))
        if not found:
            continue
        group = Adw.PreferencesGroup(title=title)
        for runtime in found:
            users = ", ".join(sorted((names.get(user, user) for user in runtime.users), key=str.casefold))
            row = _row(runtime.name, f"Used by: {users}" if users else "Not used by any app", runtime.size_bytes)
            if not users:
                row.add_prefix(Gtk.Label(label="unused", valign=Gtk.Align.CENTER, css_classes=["source-pill", "snap"]))
            group.add(row)
        page.add(group)
    return page
