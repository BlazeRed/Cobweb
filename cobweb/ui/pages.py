"""The Suggestions and Runtimes pages. Both are rebuilt after every load."""

from gi.repository import Adw, GLib, Gtk

from cobweb.core import rules
from cobweb.core.facts import Runtime
from cobweb.core.models import App
from cobweb.ui.app_row import ItemRow
from cobweb.ui.layout import groups_page

APP_ID = "io.github.BlazeRed.Cobweb"
# Group titles in display order; "no-recent-use" is the separate, uncertain group.
KINDS = {
    "orphan-runtime": "Unused Runtimes",
    "old-revision": "Old Snap Versions",
    "unused": "Unused Apps",
    "duplicate": "Duplicates",
    "no-recent-use": "Check These",
}
HINTS = {
    "orphan-runtime": "No installed app needs them.",
    "old-revision": "Snap keeps them to go back after an update.",
    "unused": "Largest and oldest first.",
    "duplicate": "The same app is installed from two sources.",
    "no-recent-use": "No recent use is recorded, but you may still use them. Not counted in the total.",
}


def _boxed_list() -> Gtk.ListBox:
    return Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])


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


def _suggestion_row(suggestion: rules.Suggestion, apps: list[App], on_remove, on_details) -> Gtk.ListBoxRow:
    """The row's `open` shows the app details; None when there are none."""
    command = suggestion.command
    app, is_app = rules.app_for(suggestion, apps)
    item = ItemRow(
        app.icon if app else "application-x-addon", suggestion.target, suggestion.reason, suggestion.source,
        GLib.format_size(suggestion.bytes_freed),
        on_remove=(lambda: on_remove(suggestion)) if command else None,
        on_details=(lambda: on_details(app)) if is_app else None,
    )
    row = Gtk.ListBoxRow(child=item, activatable=is_app)
    row.open = (lambda: on_details(app)) if is_app else None
    return row


def suggestions_page(suggestions: list[rules.Suggestion], apps: list[App], on_remove, on_details) -> Gtk.Widget:
    if not suggestions:
        return Adw.StatusPage(icon_name=APP_ID, title="Nothing to Suggest")
    groups = [_summary(suggestions)]
    for kind, title in KINDS.items():
        found = [s for s in suggestions if s.kind == kind]
        if not found:
            continue
        group = Adw.PreferencesGroup(title=title, description=HINTS[kind])
        # Our own list: a PreferencesGroup does not report clicks on plain rows.
        rows = _boxed_list()
        rows.connect("row-activated", lambda _, row: row.open())
        for suggestion in found:
            rows.append(_suggestion_row(suggestion, apps, on_remove, on_details))
        group.add(rows)
        groups.append(group)
    return groups_page(groups)


def runtimes_page(runtimes: list[Runtime], names: dict[str, str], suggestions: list[rules.Suggestion],
                  on_remove) -> Gtk.Widget:
    """names maps package to app name; other users keep their package name.

    Remove works only for runtimes that are also suggested, with the same command.
    """
    if not runtimes:
        return Adw.StatusPage(icon_name=APP_ID, title="No Runtimes Found")
    orphans = {(s.source, s.command[-1]): s for s in suggestions if s.kind == "orphan-runtime"}
    groups = []
    for source, title in (("flatpak", "Flatpak"), ("snap", "Snap")):
        found = sorted((r for r in runtimes if r.source == source), key=lambda r: (bool(r.users), r.name))
        if not found:
            continue
        group = Adw.PreferencesGroup(title=title)
        rows = _boxed_list()
        for runtime in found:
            users = ", ".join(sorted((names.get(user, user) for user in runtime.users), key=str.casefold))
            orphan = orphans.get((runtime.source, runtime.name))
            item = ItemRow(
                "application-x-addon", runtime.name,
                " · ".join(filter(None, (
                    f"Version {runtime.version}" if runtime.version else "",
                    f"Used by: {users}" if users else "Not used by any app",
                ))),
                runtime.source, GLib.format_size(runtime.size_bytes),
                on_remove=(lambda orphan=orphan: on_remove(orphan)) if orphan else None,
            )
            rows.append(Gtk.ListBoxRow(child=item, activatable=False))
        group.add(rows)
        groups.append(group)
    return groups_page(groups)
