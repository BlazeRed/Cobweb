"""Main window: sidebar on the left, app list on the right."""

import threading

from gi.repository import Adw, Gio, GLib, GObject, Gtk

from cobweb.core import gpk, inventory
from cobweb.ui.app_page import AppPage
from cobweb.ui.app_row import SOURCE_NAMES, AppRow

GPK_URL = "https://github.com/neur0map/glazepkg"
SORT_LABELS = {"name": "Name", "size": "Largest first", "last-used": "Least recently used"}
# (key, title). Keys that are sources filter the app list.
PAGES = [("suggestions", "Suggestions"), ("all", "All apps"), ("runtimes", "Runtimes")]
PAGES += [(source, SOURCE_NAMES[source]) for source in inventory.SOURCES]


class AppItem(GObject.Object):
    def __init__(self, app):
        super().__init__()
        self.app = app


class CobwebWindow(Adw.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="Cobweb", default_width=1100, default_height=700)
        self._source = None
        self._order = "name"
        self._counts = {}

        self._store = Gio.ListStore(item_type=AppItem)
        self._filter = Gtk.CustomFilter.new(
            lambda item: inventory.matches(item.app, self._search.get_text(), self._source)
        )
        self._sorter = Gtk.CustomSorter.new(self._compare)
        self._filtered = Gtk.FilterListModel(model=self._store, filter=self._filter)
        self._sorted = Gtk.SortListModel(model=self._filtered, sorter=self._sorter)

        split = Adw.NavigationSplitView(sidebar=self._build_sidebar(), content=self._build_content())
        self.set_content(split)
        self._sidebar_list.select_row(self._sidebar_list.get_row_at_index(1))
        self._load()

    def _build_sidebar(self):
        self._sidebar_list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        for key, title in PAGES:
            box = Gtk.Box(spacing=6)
            box.append(Gtk.Label(label=title, xalign=0, hexpand=True))
            if key == "all" or key in inventory.SOURCES:
                self._counts[key] = Gtk.Label(css_classes=["dim-label", "numeric"])
                box.append(self._counts[key])
            self._sidebar_list.append(Gtk.ListBoxRow(child=box, name=key))
        self._sidebar_list.connect("row-selected", self._on_page_selected)

        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self._sidebar_list))
        view.add_top_bar(Adw.HeaderBar())
        return Adw.NavigationPage(title="Cobweb", child=view)

    def _build_content(self):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _, list_item: list_item.set_child(AppRow()))
        factory.connect("bind", lambda _, list_item: list_item.get_child().bind(list_item.get_item().app))
        app_list = Gtk.ListView(
            model=Gtk.NoSelection(model=self._sorted), factory=factory, show_separators=True,
            single_click_activate=True,
        )
        app_list.connect("activate", self._on_app_activated)

        self._error = Adw.StatusPage(icon_name="dialog-error-symbolic")
        retry = Gtk.Button(label="Retry", halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])
        retry.connect("clicked", lambda _: self._load())
        self._error.set_child(retry)

        self._stack = Gtk.Stack()
        self._stack.add_named(Adw.Spinner(), "loading")
        self._stack.add_named(self._error, "error")
        self._stack.add_named(Gtk.ScrolledWindow(child=app_list), "list")
        self._stack.add_named(Adw.StatusPage(icon_name="edit-find-symbolic", title="No Apps Found"), "empty")
        self._stack.add_named(Adw.StatusPage(title="Not Available Yet"), "later")
        self._sorted.connect("items-changed", lambda *_: self._show_list())

        self._search = Gtk.SearchEntry(placeholder_text="Search apps", hexpand=True)
        self._search.connect("search-changed", lambda _: self._filter.changed(Gtk.FilterChange.DIFFERENT))
        self._search.set_key_capture_widget(self._stack)  # not while a details page is open

        sort_action = Gio.SimpleAction.new_stateful("sort", GLib.VariantType("s"), GLib.Variant("s", self._order))
        sort_action.connect("change-state", self._on_sort_changed)
        self.add_action(sort_action)
        menu = Gio.Menu()
        for order in inventory.SORT_ORDERS:
            menu.append(SORT_LABELS[order], f"win.sort::{order}")

        header = Adw.HeaderBar(title_widget=Adw.Clamp(child=self._search, maximum_size=400))
        header.pack_end(
            Gtk.MenuButton(icon_name="view-sort-descending-symbolic", tooltip_text="Sort", menu_model=menu)
        )
        view = Adw.ToolbarView(content=self._stack)
        view.add_top_bar(header)
        self._list_page = Adw.NavigationPage(title="All apps", child=view)
        # Details pages are pushed on top; the list keeps its search and scroll position.
        self._navigation = Adw.NavigationView()
        self._navigation.add(self._list_page)
        self._content_page = Adw.NavigationPage(title="All apps", child=self._navigation)
        self._state = "loading"
        return self._content_page

    def _on_app_activated(self, _, position):
        self._navigation.push(AppPage(self._sorted.get_item(position).app))

    def _compare(self, first, second, *_):
        a, b = (inventory.sort_key(item.app, self._order) for item in (first, second))
        return (a > b) - (a < b)

    def _on_page_selected(self, _, row):
        if row is None:
            return
        key = row.get_name()
        self._page = key
        self._source = key if key in inventory.SOURCES else None
        self._content_page.set_title(dict(PAGES)[key])
        self._list_page.set_title(dict(PAGES)[key])
        self._navigation.pop_to_page(self._list_page)
        self._filter.changed(Gtk.FilterChange.DIFFERENT)
        self._show_list()

    def _on_sort_changed(self, action, value):
        action.set_state(value)
        self._order = value.get_string()
        self._sorter.changed(Gtk.SorterChange.DIFFERENT)

    def _show_list(self):
        """Pick what the content area shows."""
        if not hasattr(self, "_page"):
            return
        if self._page in ("suggestions", "runtimes"):  # M9
            name = "later"
        elif self._state != "ready":
            name = self._state
        else:
            name = "list" if self._sorted.get_n_items() else "empty"
        self._stack.set_visible_child_name(name)

    def _load(self):
        self._state = "loading"
        self._show_list()
        threading.Thread(target=self._load_worker, daemon=True).start()

    def _load_worker(self):
        try:
            apps = inventory.load()
        except Exception as error:  # anything else would leave the spinner forever
            GLib.idle_add(self._on_load_failed, error)
        else:
            GLib.idle_add(self._on_loaded, apps)

    def _on_loaded(self, apps):
        self._state = "ready"
        self._store.splice(0, self._store.get_n_items(), [AppItem(app) for app in apps])
        for key, label in self._counts.items():
            label.set_label(str(sum(1 for app in apps if key in ("all", app.source))))
        self._show_list()

    def _on_load_failed(self, error):
        self._state = "error"
        if isinstance(error, gpk.GpkNotFound):
            self._error.set_title("gpk Not Found")
            self._error.set_description(f"Cobweb needs gpk to list your apps.\nInstall it from {GPK_URL}, then retry.")
        else:
            self._error.set_title("Could Not Load Apps")
            self._error.set_description(GLib.markup_escape_text(str(error)))
        self._show_list()
