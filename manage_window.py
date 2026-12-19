"""Shared base for the "manage tasks" and "manage categories" windows.

Both windows list items with search, a "show inactive" filter and
add/edit/activate/delete buttons. Subclasses describe the columns, how to
load rows, and the add/edit form.
"""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib
from typing import Callable, List, Optional, Tuple

from database import TimeTrackerDB
from ui_helpers import confirm, show_error

ACTIVE_COLOR = "#2e7d32"
INACTIVE_COLOR = "#757575"


class ManageWindow(Gtk.Window):
    """Base window for listing and managing items."""

    # Set by subclasses
    WINDOW_TITLE = ""
    ITEM_NAME = ""            # e.g. "uppgift"
    ITEM_NAME_DEFINITE = ""   # e.g. "uppgiften"
    SEARCH_PLACEHOLDER = ""
    INACTIVE_LABEL = ""
    LIST_LABEL = ""
    STORE_TYPES: Tuple = ()   # Column 0 must be id, column 1 name
    ACTIVE_COLUMN = 0         # Index of the bool "active" column

    def __init__(self, db: TimeTrackerDB, parent=None,
                 on_changed: Optional[Callable[[], None]] = None):
        """Create the window.

        Args:
            db: Database instance
            parent: Parent window (optional)
            on_changed: Called after any change, so other views can refresh
        """
        super().__init__(title=self.WINDOW_TITLE)
        self.db = db
        self.on_changed = on_changed
        self._search_timeout = None

        self.set_default_size(800, 500)
        self.set_border_width(10)
        if parent:
            self.set_transient_for(parent)

        self._build_ui()
        self.refresh()

    # --- To implement in subclasses -------------------------------------

    def _add_columns(self, tree: Gtk.TreeView) -> None:
        raise NotImplementedError

    def _load_rows(self, search: str, include_inactive: bool) -> List[list]:
        raise NotImplementedError

    def _run_form(self, row: Optional[Gtk.TreeModelRow]) -> Optional[dict]:
        """Show the add (row is None) or edit form. Returns values or None."""
        raise NotImplementedError

    def _create(self, values: dict) -> None:
        raise NotImplementedError

    def _update(self, item_id: int, values: dict) -> None:
        raise NotImplementedError

    def _set_active(self, item_id: int, active: bool) -> bool:
        raise NotImplementedError

    def _delete(self, item_id: int) -> Tuple[bool, str]:
        raise NotImplementedError

    def _delete_details(self, row: Gtk.TreeModelRow) -> str:
        raise NotImplementedError

    # --- UI ---------------------------------------------------------------

    def _build_ui(self):
        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(main_box)

        search_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        main_box.pack_start(search_box, False, False, 0)
        search_box.pack_start(Gtk.Label(label="Sök:"), False, False, 0)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self.SEARCH_PLACEHOLDER)
        self.search_entry.connect("changed", self._on_search_changed)
        search_box.pack_start(self.search_entry, True, True, 0)

        self.show_inactive_check = Gtk.CheckButton(label=self.INACTIVE_LABEL)
        self.show_inactive_check.connect("toggled", lambda _w: self.refresh())
        search_box.pack_start(self.show_inactive_check, False, False, 0)

        list_frame = Gtk.Frame(label=self.LIST_LABEL)
        main_box.pack_start(list_frame, True, True, 0)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        list_frame.add(scrolled)

        self.store = Gtk.ListStore(*self.STORE_TYPES)
        self.tree = Gtk.TreeView(model=self.store)
        self._add_columns(self.tree)
        self._add_status_column(self.tree)
        self.tree.connect("row-activated", lambda *_a: self._on_edit(None))
        self.tree.connect("key-press-event", self._on_tree_key_press)
        scrolled.add(self.tree)

        button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        button_box.set_margin_top(10)
        main_box.pack_start(button_box, False, False, 0)

        btn_add = Gtk.Button(label="Lägg till")
        btn_add.connect("clicked", self._on_add)
        button_box.pack_start(btn_add, False, False, 0)

        self.btn_edit = Gtk.Button(label="Editera")
        self.btn_edit.connect("clicked", self._on_edit)
        button_box.pack_start(self.btn_edit, False, False, 0)

        self.btn_toggle_active = Gtk.Button(label="Inaktivera")
        self.btn_toggle_active.connect("clicked", self._on_toggle_active)
        button_box.pack_start(self.btn_toggle_active, False, False, 0)

        self.btn_delete = Gtk.Button(label="Ta bort")
        self.btn_delete.connect("clicked", self._on_delete)
        button_box.pack_start(self.btn_delete, False, False, 0)

        btn_close = Gtk.Button(label="Stäng")
        btn_close.connect("clicked", lambda _w: self.close())
        button_box.pack_end(btn_close, False, False, 0)

        self.tree.get_selection().connect("changed", self._on_selection_changed)
        self._on_selection_changed(self.tree.get_selection())

    def _add_status_column(self, tree: Gtk.TreeView):
        renderer = Gtk.CellRendererText()
        column = Gtk.TreeViewColumn("Status", renderer)
        column.set_cell_data_func(renderer, self._status_cell_data_func)
        column.set_resizable(True)
        tree.append_column(column)

    def _status_cell_data_func(self, column, cell, model, tree_iter, data):
        is_active = model[tree_iter][self.ACTIVE_COLUMN]
        cell.set_property("text", "Aktiv" if is_active else "Inaktiv")
        cell.set_property("foreground", ACTIVE_COLOR if is_active else INACTIVE_COLOR)

    @staticmethod
    def text_column(title: str, index: int, expand: bool = False) -> Gtk.TreeViewColumn:
        column = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=index)
        column.set_resizable(True)
        column.set_expand(expand)
        column.set_sort_column_id(index)
        return column

    # --- Behaviour ----------------------------------------------------------

    def refresh(self):
        """Reload the list with the current filters."""
        self._search_timeout = None
        self.store.clear()
        search = self.search_entry.get_text().strip()
        for row in self._load_rows(search, self.show_inactive_check.get_active()):
            self.store.append(row)
        return False  # Also used as a one-shot GLib timeout

    def _notify_changed(self):
        self.refresh()
        if self.on_changed:
            self.on_changed()

    def _selected_row(self) -> Optional[Gtk.TreeModelRow]:
        model, tree_iter = self.tree.get_selection().get_selected()
        return model[tree_iter] if tree_iter else None

    def _on_selection_changed(self, selection):
        row = self._selected_row()
        for button in (self.btn_edit, self.btn_toggle_active, self.btn_delete):
            button.set_sensitive(row is not None)
        if row is not None:
            self.btn_toggle_active.set_label(
                "Inaktivera" if row[self.ACTIVE_COLUMN] else "Aktivera")

    def _on_search_changed(self, entry):
        # Debounce, to avoid refreshing on every keystroke
        if self._search_timeout:
            GLib.source_remove(self._search_timeout)
        self._search_timeout = GLib.timeout_add(300, self.refresh)

    def _on_tree_key_press(self, widget, event):
        if event.keyval == Gdk.KEY_Delete and self._selected_row() is not None:
            self._on_delete(None)
            return True
        return False

    def _on_add(self, button):
        values = self._run_form(None)
        if values is None:
            return
        try:
            self._create(values)
        except Exception as e:
            show_error(self, f"Kunde inte skapa {self.ITEM_NAME}", str(e))
            return
        self._notify_changed()

    def _on_edit(self, button):
        row = self._selected_row()
        if row is None:
            return
        item_id = row[0]
        values = self._run_form(row)
        if values is None:
            return
        try:
            self._update(item_id, values)
        except Exception as e:
            show_error(self, f"Kunde inte uppdatera {self.ITEM_NAME}", str(e))
            return
        self._notify_changed()

    def _on_toggle_active(self, button):
        row = self._selected_row()
        if row is None:
            return
        activate = not row[self.ACTIVE_COLUMN]
        if self._set_active(row[0], activate):
            self._notify_changed()
        else:
            action = "aktivera" if activate else "inaktivera"
            show_error(self, f"Kunde inte {action} {self.ITEM_NAME_DEFINITE}")

    def _on_delete(self, button):
        row = self._selected_row()
        if row is None:
            return
        if not confirm(self, "Bekräfta borttagning",
                       f"Är du säker på att du vill ta bort {self.ITEM_NAME_DEFINITE}?\n\n"
                       + self._delete_details(row)):
            return
        success, error_msg = self._delete(row[0])
        if success:
            self._notify_changed()
        else:
            show_error(self, f"Kunde inte radera {self.ITEM_NAME_DEFINITE}", error_msg)
