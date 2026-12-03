"""The Preferences dialog, and the settings that act on the whole application."""

from gi.repository import Adw, Gio, Gtk

from cobweb.ui import source_colors

# Values of the "color-scheme" key, in the order of the Style list.
STYLES = (
    ("system", "Follow System", Adw.ColorScheme.DEFAULT),
    ("light", "Light", Adw.ColorScheme.FORCE_LIGHT),
    ("dark", "Dark", Adw.ColorScheme.FORCE_DARK),
)


def follow_style(settings: Gio.Settings) -> None:
    def apply(*_):
        schemes = {key: scheme for key, _, scheme in STYLES}
        Adw.StyleManager.get_default().set_color_scheme(schemes[settings.get_string("color-scheme")])

    settings.connect("changed::color-scheme", apply)
    apply()


def ignore_key(source: str, package: str) -> str:
    return f"{source}:{package}"


def set_ignored(settings: Gio.Settings, key: str, ignored: bool) -> None:
    keys = [k for k in settings.get_strv("never-suggest") if k != key]
    settings.set_strv("never-suggest", [*keys, key] if ignored else keys)


def _ignored_group(settings: Gio.Settings, names: dict[str, str]) -> Adw.PreferencesGroup:
    """names maps an ignore key to an app name; unknown keys show as they are."""
    keys = settings.get_strv("never-suggest")
    group = Adw.PreferencesGroup(
        title="Never Suggested",
        description="" if keys else "Turn on “Never suggest removing” on an app's page to list it here.",
    )

    def forget(_, key, row):
        set_ignored(settings, key, False)
        group.remove(row)

    for key in keys:
        row = Adw.ActionRow(title=names.get(key, key), subtitle=key.partition(":")[0], use_markup=False)
        button = Gtk.Button(
            icon_name="edit-delete-symbolic", tooltip_text="Suggest again", valign=Gtk.Align.CENTER,
            css_classes=["flat"],
        )
        button.connect("clicked", forget, key, row)
        row.add_suffix(button)
        group.add(row)
    return group


def _style_row(settings: Gio.Settings) -> Adw.ComboRow:
    keys = [key for key, _, _ in STYLES]
    row = Adw.ComboRow(title="Style", model=Gtk.StringList.new([title for _, title, _ in STYLES]))
    row.set_selected(keys.index(settings.get_string("color-scheme")))
    row.connect("notify::selected", lambda *_: settings.set_string("color-scheme", keys[row.get_selected()]))
    return row


def dialog(settings: Gio.Settings, names: dict[str, str], extra: list[str]) -> Adw.PreferencesDialog:
    days = Adw.SpinRow.new_with_range(1, 3650, 1)
    days.set_title("Unused after")
    days.set_subtitle("Days without use")
    settings.bind("unused-days", days, "value", Gio.SettingsBindFlags.DEFAULT)
    suggestions = Adw.PreferencesGroup(title="Suggestions")
    suggestions.add(days)

    snapshot = Adw.SwitchRow(
        title="Save a package list before removing", subtitle="Ticks the gpk snapshot box in the Remove dialog"
    )
    settings.bind("snapshot-before-remove", snapshot, "active", Gio.SettingsBindFlags.DEFAULT)
    removing = Adw.PreferencesGroup(title="Removing")
    removing.add(snapshot)

    appearance = Adw.PreferencesGroup(title="Appearance")
    appearance.add(_style_row(settings))

    check = Adw.SwitchRow(title="Check for new versions", subtitle="Asks GitHub when Cobweb starts")
    settings.bind("check-updates", check, "active", Gio.SettingsBindFlags.DEFAULT)
    updates = Adw.PreferencesGroup(title="Updates")
    updates.add(check)

    page = Adw.PreferencesPage()
    for group in (
        suggestions, _ignored_group(settings, names), removing, appearance, source_colors.preferences_group(settings, extra),
        updates,
    ):
        page.add(group)
    result = Adw.PreferencesDialog()
    result.add(page)
    return result
