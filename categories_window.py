"""Window for managing categories - view, add, edit, deactivate, and delete."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk
from typing import List, Optional, Tuple

from manage_window import ManageWindow
from ui_helpers import add_labeled, form_dialog

# Store columns
COL_ID, COL_NAME, COL_DESC, COL_COLOR, COL_ACTIVE = range(5)
DEFAULT_COLOR = "#757575"


def rgba_to_hex(rgba: Gdk.RGBA) -> str:
    return "#{:02x}{:02x}{:02x}".format(
        int(rgba.red * 255), int(rgba.green * 255), int(rgba.blue * 255))


class CategoriesWindow(ManageWindow):
    """Window for managing categories."""

    WINDOW_TITLE = "Hantera kategorier"
    ITEM_NAME = "kategori"
    ITEM_NAME_DEFINITE = "kategorin"
    SEARCH_PLACEHOLDER = "Filtrera på kategorinamn..."
    INACTIVE_LABEL = "Visa inaktiva kategorier"
    LIST_LABEL = "Kategorier"
    STORE_TYPES = (int, str, str, str, bool)
    ACTIVE_COLUMN = COL_ACTIVE

    def _add_columns(self, tree):
        renderer = Gtk.CellRendererText()
        color_column = Gtk.TreeViewColumn("Färg", renderer)
        color_column.set_cell_data_func(renderer, self._color_cell_data_func)
        tree.append_column(color_column)
        tree.append_column(self.text_column("Kategori", COL_NAME, expand=True))
        tree.append_column(self.text_column("Beskrivning", COL_DESC, expand=True))

    def _color_cell_data_func(self, column, cell, model, tree_iter, data):
        cell.set_property("text", "  ██  ")
        cell.set_property("foreground", model[tree_iter][COL_COLOR])

    def _load_rows(self, search: str, include_inactive: bool) -> List[list]:
        return [
            [c['id'], c['name'], c['description'] or "", c['color'] or DEFAULT_COLOR, bool(c['active'])]
            for c in self.db.get_all_categories(search=search or None, active_only=not include_inactive)
        ]

    def _run_form(self, row) -> Optional[dict]:
        editing = row is not None
        dialog = form_dialog(self, "Editera kategori" if editing else "Lägg till kategori",
                             "Spara" if editing else "Lägg till")
        content = dialog.get_content_area()

        name_entry = add_labeled(content, "Namn:", Gtk.Entry())
        name_entry.set_activates_default(True)
        desc_entry = add_labeled(content, "Beskrivning (valfritt):", Gtk.Entry())
        color_button = add_labeled(content, "Färg:", Gtk.ColorButton())

        rgba = Gdk.RGBA()
        rgba.parse(row[COL_COLOR] if editing else DEFAULT_COLOR)
        color_button.set_rgba(rgba)
        if editing:
            name_entry.set_text(row[COL_NAME])
            desc_entry.set_text(row[COL_DESC])

        dialog.show_all()
        response = dialog.run()
        name = name_entry.get_text().strip()
        description = desc_entry.get_text().strip()
        color = rgba_to_hex(color_button.get_rgba())
        dialog.destroy()

        if response != Gtk.ResponseType.OK or not name:
            return None
        return {'name': name, 'description': description, 'color': color}

    def _create(self, values: dict) -> None:
        self.db.add_category(values['name'], values['description'], values['color'])

    def _update(self, item_id: int, values: dict) -> None:
        self.db.update_category(item_id, values['name'], values['description'], values['color'])

    def _set_active(self, item_id: int, active: bool) -> bool:
        return self.db.activate_category(item_id) if active else self.db.deactivate_category(item_id)

    def _delete(self, item_id: int) -> Tuple[bool, str]:
        return self.db.delete_category(item_id)

    def _delete_details(self, row) -> str:
        return (f"Kategori: {row[COL_NAME]}\n\n"
                f"OBS: Kategorier med kopplade uppgifter kan inte raderas, "
                f"men kan inaktiveras istället.")
