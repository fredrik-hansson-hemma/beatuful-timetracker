"""Window for managing tasks - view, add, edit, deactivate, and delete."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from typing import List, Optional, Tuple

from manage_window import ManageWindow
from timeutil import format_duration
from ui_helpers import add_labeled, form_dialog

# Store columns
COL_ID, COL_NAME, COL_CATEGORY, COL_TOTAL, COL_ACTIVE, COL_DESC, COL_CATEGORY_ID, COL_TOTAL_SECONDS = range(8)
NO_CATEGORY = "0"


class TasksWindow(ManageWindow):
    """Window for managing tasks."""

    WINDOW_TITLE = "Hantera uppgifter"
    ITEM_NAME = "uppgift"
    ITEM_NAME_DEFINITE = "uppgiften"
    SEARCH_PLACEHOLDER = "Filtrera på uppgiftens namn..."
    INACTIVE_LABEL = "Visa inaktiva uppgifter"
    LIST_LABEL = "Uppgifter"
    STORE_TYPES = (int, str, str, str, bool, str, int, int)
    ACTIVE_COLUMN = COL_ACTIVE

    def _add_columns(self, tree):
        tree.append_column(self.text_column("Uppgift", COL_NAME, expand=True))
        tree.append_column(self.text_column("Kategori", COL_CATEGORY))
        total = self.text_column("Total tid", COL_TOTAL)
        total.set_sort_column_id(COL_TOTAL_SECONDS)  # sort numerically
        tree.append_column(total)

    def _load_rows(self, search: str, include_inactive: bool) -> List[list]:
        totals = self.db.get_task_totals()
        categories = {c['id']: c['name'] for c in self.db.get_all_categories()}
        rows = []
        for task in self.db.get_all_tasks(search=search or None, active_only=not include_inactive):
            total_seconds = totals.get(task['id'], 0)
            rows.append([
                task['id'],
                task['name'],
                categories.get(task['category_id'], ""),
                format_duration(total_seconds),
                bool(task['active']),
                task['description'] or "",
                task['category_id'] or 0,
                total_seconds,
            ])
        return rows

    def _run_form(self, row) -> Optional[dict]:
        editing = row is not None
        dialog = form_dialog(self, "Editera uppgift" if editing else "Lägg till uppgift",
                             "Spara" if editing else "Lägg till")
        content = dialog.get_content_area()

        name_entry = add_labeled(content, "Namn:", Gtk.Entry())
        name_entry.set_activates_default(True)
        desc_entry = add_labeled(content, "Beskrivning (valfritt):", Gtk.Entry())

        category_combo = add_labeled(content, "Kategori:", Gtk.ComboBoxText())
        category_combo.append(NO_CATEGORY, "(Ingen kategori)")
        # When editing, also list inactive categories so the current one shows
        for category in self.db.get_all_categories(active_only=not editing):
            category_combo.append(str(category['id']), category['name'])
        category_combo.set_active_id(NO_CATEGORY)

        if editing:
            name_entry.set_text(row[COL_NAME])
            desc_entry.set_text(row[COL_DESC])
            if row[COL_CATEGORY_ID]:
                category_combo.set_active_id(str(row[COL_CATEGORY_ID]))

        dialog.show_all()
        response = dialog.run()
        name = name_entry.get_text().strip()
        description = desc_entry.get_text().strip()
        category_id_str = category_combo.get_active_id()
        dialog.destroy()

        if response != Gtk.ResponseType.OK or not name:
            return None
        return {
            'name': name,
            'description': description,
            'category_id': int(category_id_str) if category_id_str not in (None, NO_CATEGORY) else None,
        }

    def _create(self, values: dict) -> None:
        self.db.add_task(values['name'], values['description'], values['category_id'])

    def _update(self, item_id: int, values: dict) -> None:
        self.db.update_task(item_id, values['name'], values['description'], values['category_id'])

    def _set_active(self, item_id: int, active: bool) -> bool:
        return self.db.activate_task(item_id) if active else self.db.deactivate_task(item_id)

    def _delete(self, item_id: int) -> Tuple[bool, str]:
        return self.db.delete_task(item_id)

    def _delete_details(self, row) -> str:
        return (f"Uppgift: {row[COL_NAME]}\n"
                f"Total loggad tid: {row[COL_TOTAL]}\n\n"
                f"OBS: Uppgifter med loggad tid kan inte raderas, "
                f"men kan inaktiveras istället.")
