"""Main window: sidebar on the left, app list on the right."""

import threading
from pathlib import Path

from gi.repository import Adw, Gio, GLib, GObject, Gtk

import cobweb
from cobweb.core import colors, facts, gpk, install, inventory, remove, rules, update
from cobweb.ui import layout, pages, pointer, preferences, remove_dialog, source_colors
from cobweb.ui.app_page import AppPage
from cobweb.ui.app_row import app_row

GPK_URL = "https://github.com/neur0map/glazepkg"
REPO_URL = "https://github.com/BlazeRed/Cobweb"
SORT_LABELS = {"name": "Name", "size": "Largest first", "last-used": "Least recently used"}
# (key, title, icon). Keys that are sources filter the app list and show a colour dot.
PAGES = [
    ("suggestions", "Suggestions", "edit-clear-all-symbolic"),
    ("all", "All Apps", "view-app-grid-symbolic"),
    ("runtimes", "Runtimes", "application-x-addon-symbolic"),
    ("apt", "apt", None),
    ("snap", "Snap", None),
    ("flatpak", "Flatpak", None),
    ("appimage", "AppImage", None),
    ("local", "Local", None),
]
TITLES = {key: title for key, title, _ in PAGES}
# Pages that are not a source filter.
VIEWS = ("suggestions", "all", "runtimes")


class AppItem(GObject.Object):
    def __init__(self, app):
        super().__init__()
        self.app = app


class CobwebWindow(Adw.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="Cobweb", default_width=1100, default_height=700)
        self._source = None
        self._counts = {}
        self._extra_sources = []  # sources found that are not in PAGES
        self._suggestions = []
        self._apps = []
        self._removing = False
        self._found = None
        self._settings = Gio.Settings(schema_id=application.get_application_id())
        self._order = self._settings.get_string("sort-order")
        for key in ("unused-days", "never-suggest"):
            self._settings.connect(f"changed::{key}", lambda _, key: self._on_rules_changed(key))
        self._settings.connect("changed::sort-order", lambda *_: self._on_sort_changed())
        self._settings.connect("changed::check-updates", lambda *_: self._check_updates())
        self._settings.connect(
            "changed::show-unremovable", lambda *_: self._filter.changed(Gtk.FilterChange.DIFFERENT)
        )
        self.add_action(self._settings.create_action("sort-order"))
        self.add_action(self._settings.create_action("show-unremovable"))
        preferences.follow_style(self._settings)
        self._color_sources = source_colors.follow(self._settings, self.get_display())
        for name, handler in (("save-list", self._save_list), ("preferences", self._show_preferences),
                              ("about", self._show_about)):
            action = Gio.SimpleAction(name=name)
            action.connect("activate", lambda *_, handler=handler: handler())
            self.add_action(action)

        self._store = Gio.ListStore(item_type=AppItem)
        self._filter = Gtk.CustomFilter.new(
            lambda item: inventory.matches(item.app, self._search.get_text(), self._source)
            and (self._settings.get_boolean("show-unremovable") or bool(remove.app_command(item.app)))
        )
        self._sorter = Gtk.CustomSorter.new(self._compare)
        self._filtered = Gtk.FilterListModel(model=self._store, filter=self._filter)
        self._sorted = Gtk.SortListModel(model=self._filtered, sorter=self._sorter)

        split = Adw.NavigationSplitView(sidebar=self._build_sidebar(), content=self._build_content())
        self.set_content(split)
        pointer.show_hand(self)
        self._sidebar_list.select_row(self._sidebar_list.get_row_at_index(0))
        self._load()
        self._check_updates()

    def _check_updates(self):
        self._update_banner.set_revealed(False)
        if self._settings.get_boolean("check-updates"):
            # Daemon: closing the window must not wait for the network.
            threading.Thread(target=self._update_worker, daemon=True).start()

    def _update_worker(self):
        if version := update.check(cobweb.VERSION):
            GLib.idle_add(self._show_update, version)

    def _show_update(self, version):
        if self._settings.get_boolean("check-updates"):  # may be off by now
            self._update_banner.set_title(f"Cobweb {version} is available")
            self._update_banner.set_revealed(True)

    def _open_release(self):
        # A fixed address: nothing from the network answer is opened.
        Gtk.UriLauncher(uri=f"{REPO_URL}/releases/latest").launch(self, None, None)

    def _build_sidebar(self):
        self._sidebar_list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        for key, title, icon in PAGES:
            self._add_sidebar_row(key, title, icon)
        self._sidebar_list.set_header_func(self._add_sources_heading)
        self._sidebar_list.connect("row-selected", self._on_page_selected)

        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self._sidebar_list))
        menu = Gio.Menu()
        menu.append("Preferences", "win.preferences")
        menu.append("About Cobweb", "win.about")
        title = Gtk.Box(spacing=8, margin_start=6)
        title.append(Gtk.Image(icon_name=self.get_application().get_application_id(), pixel_size=24))
        title.append(Gtk.Label(label="Cobweb", css_classes=["heading"]))
        header = Adw.HeaderBar(show_title=False)
        header.pack_start(title)
        header.pack_end(Gtk.MenuButton(
            icon_name="open-menu-symbolic", tooltip_text="Main Menu", menu_model=menu, primary=True
        ))
        view.add_top_bar(header)
        view.add_bottom_bar(Gtk.Button(
            child=Adw.ButtonContent(
                icon_name="document-save-symbolic", label="Export App List…", halign=Gtk.Align.START
            ),
            action_name="win.save-list", css_classes=["flat"],
            margin_top=6, margin_bottom=6, margin_start=6, margin_end=6,
        ))
        return Adw.NavigationPage(title="Cobweb", child=view)

    def _add_sidebar_row(self, key, title, icon=None):
        box = Gtk.Box(spacing=12, css_classes=["sidebar-row"])
        if icon:
            box.append(Gtk.Image(icon_name=icon))
        else:
            box.append(Gtk.Box(css_classes=["source-dot", colors.css_class(key)], valign=Gtk.Align.CENTER))
        box.append(Gtk.Label(label=title, xalign=0, hexpand=True))
        self._counts[key] = Gtk.Label(css_classes=["dim-label", "numeric"])
        box.append(self._counts[key])
        # A source shows up only once the scan finds apps from it.
        self._sidebar_list.append(Gtk.ListBoxRow(child=box, name=key, visible=key in VIEWS))

    def _add_sources_heading(self, row, before):
        """Heading above the first visible source, whichever it is."""
        if row.get_name() in VIEWS or before.get_name() not in VIEWS:
            row.set_header(None)
        elif not row.get_header():
            row.set_header(Gtk.Label(
                label="Sources", xalign=0, margin_top=12, margin_bottom=6, margin_start=10,
                css_classes=["heading", "dim-label"],
            ))

    def _build_content(self):
        # ponytail: ListBox builds every row; go back to ListView if there are thousands of apps.
        app_list = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START, css_classes=["boxed-list"]
        )
        app_list.bind_model(self._sorted, lambda item: app_row(item.app, self._remove_app, self._show_details))
        app_list.connect("row-activated", lambda _, row: self._on_app_activated(row.get_index()))

        self._error = Adw.StatusPage(icon_name="dialog-error-symbolic")
        self._install_button = Gtk.Button(css_classes=["pill", "suggested-action"])
        self._install_button.connect("clicked", lambda _: self._install_gpk())
        retry = Gtk.Button(label="Retry", css_classes=["pill"])
        retry.connect("clicked", lambda _: self._load())
        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        buttons.append(self._install_button)
        buttons.append(retry)
        self._error.set_child(buttons)

        self._stack = Gtk.Stack()
        loading = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=18, valign=Gtk.Align.CENTER,
            margin_start=24, margin_end=24,
        )
        loading.append(Adw.Spinner(width_request=48, height_request=48, halign=Gtk.Align.CENTER))
        self._loading_title = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["title-2"])
        self._loading_step = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"])
        loading.append(self._loading_title)
        loading.append(self._loading_step)
        self._stack.add_named(loading, "loading")
        self._stack.add_named(self._error, "error")
        self._stack.add_named(layout.scrolled(app_list), "list")
        self._stack.add_named(Adw.StatusPage(icon_name="edit-find-symbolic", title="No Apps Found"), "empty")
        self._sorted.connect("items-changed", lambda *_: self._show_list())

        self._search = Gtk.SearchEntry(placeholder_text="Search apps", hexpand=True)
        self._search.connect("search-changed", lambda _: self._filter.changed(Gtk.FilterChange.DIFFERENT))
        self._search.set_key_capture_widget(self._stack)  # not while a details page is open

        menu = Gio.Menu()
        for order in inventory.SORT_ORDERS:
            menu.append(SORT_LABELS[order], f"win.sort-order::{order}")

        shown = Gio.Menu()
        shown.append("Show Apps That Cannot Be Removed", "win.show-unremovable")
        menu.append_section(None, shown)

        self._search_box = Adw.Clamp(child=self._search, maximum_size=400)
        self._sort_button = Gtk.MenuButton(
            icon_name="view-sort-descending-symbolic", tooltip_text="Sort and Filter", menu_model=menu
        )
        self._header = header = Adw.HeaderBar(title_widget=self._search_box)
        header.pack_end(self._sort_button)
        self._scan_button = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Scan Again")
        self._scan_button.connect("clicked", lambda _: self._load(fresh=True))
        header.pack_start(self._scan_button)
        view = Adw.ToolbarView(content=self._stack)
        view.add_top_bar(header)
        self._update_banner = Adw.Banner(button_label="Download")
        self._update_banner.connect("button-clicked", lambda _: self._open_release())
        view.add_top_bar(self._update_banner)
        self._list_page = Adw.NavigationPage(title="All Apps", child=view)
        # Details pages are pushed on top; the list keeps its search and scroll position.
        self._navigation = Adw.NavigationView()
        self._navigation.add(self._list_page)
        # Around the content only, so toasts are centred on it and not on the sidebar too.
        self.toasts = Adw.ToastOverlay(child=self._navigation)
        self._content_page = Adw.NavigationPage(title="All Apps", child=self.toasts)
        self._state = "loading"
        return self._content_page

    def _on_app_activated(self, position):
        self._show_details(self._sorted.get_item(position).app)

    def _show_details(self, app):
        key = preferences.ignore_key(app.source, app.package)
        self._navigation.push(AppPage(
            app, rules.reasons_for(app, self._suggestions), self._remove_app,
            ignored=key in self._settings.get_strv("never-suggest"),
            on_ignore=lambda ignored: preferences.set_ignored(self._settings, key, ignored),
        ))

    def _remove_app(self, app, force=False):
        command = remove.app_command(app, force)

        def make_plan(forced=force):
            return remove.plan(remove.with_launcher(command, app.desktop_id), force=forced)

        self._remove(app.name, app.size_bytes, make_plan, lambda: make_plan(forced=True))

    def _remove_suggestion(self, suggestion):
        apps = self._apps if suggestion.kind == "orphan-runtime" else None
        self._remove(suggestion.target, suggestion.bytes_freed, lambda: remove.plan(suggestion.command, apps))

    def _remove(self, title, size, make_plan, make_forced_plan=None):
        if self._removing:  # one removal, one dialog at a time
            return
        self._removing = True
        remove_dialog.start(
            self, title, size, make_plan, self._on_removal_finished,
            snapshot_default=self._settings.get_boolean("snapshot-before-remove"),
            make_forced_plan=make_forced_plan,
        )

    def _on_removal_finished(self, changed):
        self._removing = False
        if changed:
            self._navigation.pop_to_page(self._list_page)
            self._load(fresh=True)

    def _save_list(self):
        chooser = Gtk.FileDialog(title="Save List", initial_name="cobweb-apps.json")
        chooser.save(self, None, self._on_save_chosen)

    def _on_save_chosen(self, chooser, result):
        try:
            target = Path(chooser.save_finish(result).get_path())
        except GLib.Error:  # dismissed
            return

        def saved(_, error):
            if error:
                remove_dialog.show_error(self, "Could Not Save the List", str(error))
            else:
                self.toasts.add_toast(Adw.Toast(title="List saved"))

        remove_dialog.in_thread(lambda: inventory.export(target), saved)

    def _show_preferences(self):
        names = {preferences.ignore_key(app.source, app.package): app.name for app in self._apps}
        preferences.dialog(self._settings, names, self._extra_sources).present(self)

    def _show_about(self):
        about = Adw.AboutDialog(
            application_name="Cobweb", application_icon=self.get_application().get_application_id(),
            developer_name="BlazeRed", version=cobweb.VERSION, license_type=Gtk.License.GPL_3_0,
            website=REPO_URL, issue_url=f"{REPO_URL}/issues",
        )
        about.add_link("gpk Source Code", GPK_URL)
        about.add_legal_section(
            "gpk (glazepkg)", "Made by neur0map. Cobweb runs it as a separate program.",
            Gtk.License.CUSTOM, "Licensed under the GNU General Public License version 3.",
        )
        about.present(self)
        self._add_update_button(about)  # its widgets exist only once presented

    def _add_update_button(self, about):
        # AboutDialog has no API for this: put the button under the version.
        # If a future libadwaita changes its layout, the button is just not shown.
        def find(widget):
            if widget.has_css_class("app-version"):
                return widget
            child = widget.get_first_child()
            while child:
                if found := find(child):
                    return found
                child = child.get_next_sibling()

        version = find(about)
        if not version or not isinstance(version.get_parent(), Gtk.Box):
            return
        button = Gtk.Button(label="Check for Updates", halign=Gtk.Align.CENTER, margin_top=12, css_classes=["pill"])
        newer = []

        def checked(found):
            newer[:] = [found] if found else []
            if found:
                button.set_label(f"Download {found}")
            else:
                button.set_label("You Have the Latest Version" if found == "" else "Could Not Check, Try Again")
            button.set_sensitive(found != "")

        def clicked(_):
            if newer:
                self._open_release()
                return
            button.set_label("Checking…")
            button.set_sensitive(False)
            threading.Thread(
                target=lambda: GLib.idle_add(checked, update.check(cobweb.VERSION)), daemon=True
            ).start()

        button.connect("clicked", clicked)
        version.get_parent().insert_child_after(button, version)

    def _on_rules_changed(self, key):
        if self._state == "ready":
            # The never-suggest switch is on the details page: stay there.
            if key == "unused-days":
                self._navigation.pop_to_page(self._list_page)
            self._show_suggestions()

    def _compare(self, first, second, *_):
        a, b = (inventory.sort_key(item.app, self._order) for item in (first, second))
        return (a > b) - (a < b)

    def _on_page_selected(self, _, row):
        if row is None:
            return
        key = row.get_name()
        self._page = key
        self._source = None if key in VIEWS else key
        title = TITLES.get(key, key)
        self._content_page.set_title(title)
        self._list_page.set_title(title)
        self._navigation.pop_to_page(self._list_page)
        self._filter.changed(Gtk.FilterChange.DIFFERENT)
        self._show_list()

    def _on_sort_changed(self):
        self._order = self._settings.get_string("sort-order")
        self._sorter.changed(Gtk.SorterChange.DIFFERENT)

    def _show_list(self):
        """Pick what the content area shows."""
        if not hasattr(self, "_page"):
            return
        is_list = self._page not in ("suggestions", "runtimes")
        # Search and sort only apply to the app list.
        self._header.set_title_widget(self._search_box if is_list else None)
        self._sort_button.set_visible(is_list)
        self._scan_button.set_sensitive(self._state != "loading")
        if self._state != "ready":
            name = self._state
        elif not is_list:
            name = self._page
        else:
            name = "list" if self._sorted.get_n_items() else "empty"
        self._stack.set_visible_child_name(name)

    def _show_loading(self, title, step):
        self._loading_title.set_label(title)
        self._loading_step.set_label(step)
        self._state = "loading"
        self._show_list()

    def _load(self, fresh=False):
        title = "Scanning Again…" if fresh else "Looking for Your Apps…"
        self._show_loading(title, "Reading installed apps, their size and last use.")
        threading.Thread(target=self._load_worker, args=(fresh,), daemon=True).start()

    def _load_worker(self, fresh):
        try:
            apps = inventory.load(fresh)
            GLib.idle_add(self._loading_step.set_label, "Checking runtimes and old versions.")
            found = facts.collect(apps)
        except Exception as error:  # anything else would leave the spinner forever
            GLib.idle_add(self._on_load_failed, error)
        else:
            GLib.idle_add(self._on_loaded, apps, found)

    def _replace_page(self, name, page):
        if old := self._stack.get_child_by_name(name):
            self._stack.remove(old)
        self._stack.add_named(page, name)

    def _show_suggestions(self):
        """Also runs when the threshold changes: the rules are pure and fast."""
        self._suggestions = rules.suggest(
            self._apps, self._found, days=self._settings.get_int("unused-days"),
            ignored=tuple(self._settings.get_strv("never-suggest")),
        )
        self._replace_page("suggestions", pages.suggestions_page(
            self._suggestions, self._apps, self._remove_suggestion, self._show_details
        ))
        names = {app.package: app.name for app in self._apps}
        self._replace_page("runtimes", pages.runtimes_page(
            self._found.runtimes, names, self._suggestions, self._remove_suggestion
        ))
        self._counts["suggestions"].set_label(str(len(self._suggestions)))
        self._show_list()

    def _on_loaded(self, apps, found):
        self._state = "ready"
        self._apps = apps
        self._found = found
        self._show_suggestions()
        self._store.splice(0, self._store.get_n_items(), [AppItem(app) for app in apps])
        self._extra_sources = sorted({app.source for app in apps} - set(inventory.SOURCES) - set(VIEWS))
        for source in self._extra_sources:
            if source not in self._counts:
                self._add_sidebar_row(source, source)
        self._color_sources(self._extra_sources)
        for key, label in self._counts.items():
            if key == "runtimes":
                label.set_label(str(len(found.runtimes)))
            elif key != "suggestions":
                count = sum(1 for app in apps if key in ("all", app.source))
                label.set_label(str(count))
                if key not in VIEWS:
                    label.get_ancestor(Gtk.ListBoxRow).set_visible(count > 0)
        selected = self._sidebar_list.get_selected_row()
        if selected and not selected.get_visible():  # its last app was just removed
            self._sidebar_list.select_row(self._counts["all"].get_ancestor(Gtk.ListBoxRow))
        self._show_list()

    def _install_gpk(self):
        self._show_loading("Downloading gpk…", "From its releases page on GitHub.")
        threading.Thread(target=self._install_worker, daemon=True).start()

    def _install_worker(self):
        try:
            install.install()
        except Exception as error:  # anything else would leave the spinner forever
            GLib.idle_add(self._on_load_failed, error)
        else:
            GLib.idle_add(self._load)

    def _on_load_failed(self, error):
        self._state = "error"
        # Cobweb installs or updates only its own copy, never the user's gpk.
        action = None
        if isinstance(error, gpk.GpkNotFound):
            action = "Install gpk"
            self._error.set_title("gpk Not Found")
            self._error.set_description(
                "Cobweb needs gpk (GPL-3.0) to list your apps. It can download it from\n"
                f"{GPK_URL} into its own data folder."
            )
        elif isinstance(error, gpk.GpkUnsupported) and error.path == str(gpk.private_copy_path()):
            action = "Update gpk"
            self._error.set_title("gpk Needs an Update")
            self._error.set_description(GLib.markup_escape_text(str(error)))
        else:
            if isinstance(error, install.InstallError):
                action = "Try Download Again"
                self._error.set_title("Could Not Install gpk")
            else:
                self._error.set_title("Could Not Load Apps")
            self._error.set_description(GLib.markup_escape_text(str(error)))
        self._install_button.set_label(action or "")
        self._install_button.set_visible(bool(action))
        self._show_list()
