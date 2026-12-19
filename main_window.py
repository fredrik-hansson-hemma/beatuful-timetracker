"""Main window for the time tracker application."""
import sqlite3
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib
from datetime import date
from typing import Optional

from categories_window import CategoriesWindow
from database import TimeTrackerDB
from edit_entry_dialog import EditEntryDialog
from report import entry_seconds, summarize, write_csv
from report_dialog import ReportDialog
from tasks_window import TasksWindow
from timeutil import format_duration, format_timestamp, period_range
from ui_helpers import confirm, show_error

RECENT_TASK_COUNT = 5

# Period filters: id -> label
PERIODS = [("today", "Idag"), ("week", "Denna vecka"), ("month", "Denna månad"), ("all", "Allt")]

# Entries store columns
COL_ID, COL_TASK, COL_START, COL_END, COL_DURATION, COL_NOTE = range(6)


class MainWindow(Gtk.Window):
    """Main application window for managing tasks and time tracking."""

    def __init__(self, db: TimeTrackerDB):
        super().__init__(title="Beautiful Time Tracker")

        self.db = db
        self.current_task_id = None
        self.current_entry_id = None
        self.timer_label_update_id = None
        self.tray = None  # Set by TimeTrackerApp

        # Entries filter
        self.period = "today"
        self.filter_task_id = None
        self._today = date.today()

        # Totals of the entries shown, for the live summary
        self._summary_stored_seconds = 0
        self._summary_running_entry = None
        self._running_row_ref = None

        self.user_is_typing = False

        self.set_default_size(800, 650)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.connect("delete-event", self._on_delete_event)

        self._build_ui()
        self.refresh()
        self._start_timer_update()

    def set_tray(self, tray):
        """Set the tray indicator reference."""
        self.tray = tray

    # --- UI construction ------------------------------------------------------

    def _build_ui(self):
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for side in ("top", "bottom", "start", "end"):
            getattr(vbox, f"set_margin_{side}")(10)
        self.add(vbox)

        header = Gtk.Label()
        header.set_markup("<span size='x-large' weight='bold'>Time Tracker</span>")
        vbox.pack_start(header, False, False, 0)

        vbox.pack_start(self._build_tracking_section(), False, False, 0)

        self.summary_label = Gtk.Label()
        self.summary_label.set_margin_top(5)
        vbox.pack_start(self.summary_label, False, False, 0)

        expander = Gtk.Expander(label="Tidsinmatningar")
        expander.set_expanded(True)
        expander.add(self._build_entries_section())
        vbox.pack_start(expander, True, True, 0)

        button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        button_box.set_margin_top(5)
        vbox.pack_start(button_box, False, False, 0)
        for label, handler in (("Hantera uppgifter", self._on_manage_tasks_clicked),
                               ("Hantera kategorier", self._on_manage_categories_clicked)):
            button = Gtk.Button(label=label)
            button.connect("clicked", handler)
            button_box.pack_start(button, True, True, 0)

    def _build_tracking_section(self) -> Gtk.Widget:
        frame = Gtk.Frame(label="Aktiv tidsinmatning")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(10)
        frame.add(box)

        search_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        box.pack_start(search_box, False, False, 0)
        search_box.pack_start(Gtk.Label(label="Loggar tid på:"), False, False, 0)

        self.task_search_entry = Gtk.Entry()
        self.task_search_entry.set_placeholder_text("Skriv en uppgift och tryck Enter")
        self.task_search_entry.set_hexpand(True)
        search_box.pack_start(self.task_search_entry, True, True, 0)

        self.task_completion = Gtk.EntryCompletion()
        self.task_completion_store = Gtk.ListStore(int, str)  # task_id, task_name
        self.task_completion.set_model(self.task_completion_store)
        self.task_completion.set_text_column(1)
        self.task_completion.set_minimum_key_length(1)
        self.task_completion.set_inline_completion(True)
        self.task_search_entry.set_completion(self.task_completion)

        self.task_search_entry.connect("activate", self._on_task_search_activate)
        self.task_search_entry.connect("focus-in-event", self._on_task_search_focus_in)
        self.task_search_entry.connect("focus-out-event", self._on_task_search_focus_out)
        self.task_completion.connect("match-selected", self._on_task_completion_match)

        # Quick-start buttons for recently used tasks
        recent_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        box.pack_start(recent_box, False, False, 0)
        recent_label = Gtk.Label(label="Senaste:")
        recent_label.get_style_context().add_class("dim-label")
        recent_box.pack_start(recent_label, False, False, 0)
        self.recent_flow = Gtk.FlowBox()
        self.recent_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.recent_flow.set_max_children_per_line(RECENT_TASK_COUNT)
        self.recent_flow.set_homogeneous(False)
        recent_box.pack_start(self.recent_flow, True, True, 0)

        self.timer_label = Gtk.Label()
        self._set_timer_text(format_duration(0, pad_hours=True))
        box.pack_start(self.timer_label, False, False, 5)

        self.stop_button = Gtk.Button(label="Stoppa tidsinmatning")
        self.stop_button.set_sensitive(False)
        self.stop_button.connect("clicked", lambda _b: self.stop_tracking())
        box.pack_start(self.stop_button, False, False, 5)

        return frame

    def _build_entries_section(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(10)

        filter_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        box.pack_start(filter_box, False, False, 0)
        filter_box.pack_start(Gtk.Label(label="Period:"), False, False, 0)

        # Toggle-style radio buttons, so the chosen period is visible
        group = None
        self.period_buttons = {}
        for period_id, label in PERIODS:
            button = Gtk.RadioButton.new_with_label_from_widget(group, label)
            button.set_mode(False)
            button.connect("toggled", self._on_period_toggled, period_id)
            filter_box.pack_start(button, False, False, 0)
            self.period_buttons[period_id] = button
            group = group or button

        task_filter_label = Gtk.Label(label="Uppgift:")
        task_filter_label.set_margin_start(20)
        filter_box.pack_start(task_filter_label, False, False, 0)

        self.task_filter_entry = Gtk.SearchEntry()
        self.task_filter_entry.set_placeholder_text("Alla uppgifter")
        self.task_filter_entry.set_hexpand(True)
        filter_box.pack_start(self.task_filter_entry, True, True, 0)

        self.task_filter_completion = Gtk.EntryCompletion()
        self.task_filter_completion_store = Gtk.ListStore(int, str)
        self.task_filter_completion.set_model(self.task_filter_completion_store)
        self.task_filter_completion.set_text_column(1)
        self.task_filter_completion.set_minimum_key_length(0)
        self.task_filter_completion.set_inline_completion(True)
        self.task_filter_entry.set_completion(self.task_filter_completion)

        self.task_filter_entry.connect("activate", self._on_task_filter_activate)
        self.task_filter_entry.connect("changed", self._on_task_filter_entry_changed)
        self.task_filter_completion.connect("match-selected", self._on_task_filter_completion_match)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(250)
        box.pack_start(scrolled, True, True, 0)

        self.entries_store = Gtk.ListStore(int, str, str, str, str, str)
        self.entries_tree = Gtk.TreeView(model=self.entries_store)
        scrolled.add(self.entries_tree)
        for title, col_id in (("Uppgift", COL_TASK), ("Starttid", COL_START), ("Sluttid", COL_END),
                              ("Varaktighet", COL_DURATION), ("Anteckning", COL_NOTE)):
            column = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=col_id)
            column.set_resizable(True)
            column.set_sort_column_id(col_id)
            self.entries_tree.append_column(column)

        self.entries_tree.connect("button-press-event", self._on_entries_button_press)
        self.entries_tree.connect("row-activated", lambda *_a: self._edit_selected_entry())
        self.entries_tree.connect("key-press-event", self._on_entries_key_press)
        self.entries_tree.get_selection().connect("changed", self._on_entry_selection_changed)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        box.pack_start(actions, False, False, 0)

        add_button = Gtk.Button(label="Lägg till tid…")
        add_button.set_tooltip_text("Logga tid i efterhand, t.ex. ett möte du glömde starta timern för")
        add_button.connect("clicked", lambda _b: self._add_entry())
        actions.pack_start(add_button, False, False, 0)

        self.edit_entry_button = Gtk.Button(label="Editera")
        self.edit_entry_button.connect("clicked", lambda _b: self._edit_selected_entry())
        actions.pack_start(self.edit_entry_button, False, False, 0)

        self.delete_entry_button = Gtk.Button(label="Ta bort")
        self.delete_entry_button.connect("clicked", lambda _b: self._delete_selected_entry())
        actions.pack_start(self.delete_entry_button, False, False, 0)

        export_button = Gtk.Button(label="Exportera CSV…")
        export_button.set_tooltip_text("Spara tidsinmatningarna i filtret som CSV (Excel/LibreOffice)")
        export_button.connect("clicked", lambda _b: self._export_csv())
        actions.pack_end(export_button, False, False, 0)

        report_button = Gtk.Button(label="Sammanställning…")
        report_button.set_tooltip_text("Total tid per kategori och uppgift för filtret")
        report_button.connect("clicked", lambda _b: self._show_report())
        actions.pack_end(report_button, False, False, 0)

        self._on_entry_selection_changed(self.entries_tree.get_selection())
        return box

    # --- Refreshing -------------------------------------------------------------

    def refresh(self):
        """Reload all state from the database and update the UI."""
        self._today = date.today()
        self._check_active_entry()
        self._load_tasks()
        self._refresh_recent_tasks()
        self._refresh_entries()

    def _notify_changed(self):
        """Data changed in this window: refresh everything, including the tray."""
        self.refresh()
        if self.tray:
            self.tray.update_state()

    def _load_tasks(self):
        """Load tasks into the completion stores."""
        self.task_completion_store.clear()
        self.task_filter_completion_store.clear()
        for task in self.db.get_tasks(active_only=False):
            if task['active']:
                self.task_completion_store.append([task['id'], task['name']])
            # Inactive tasks can still be filtered on
            self.task_filter_completion_store.append([task['id'], task['name']])

    def _refresh_recent_tasks(self):
        for child in self.recent_flow.get_children():
            self.recent_flow.remove(child)
        for task in self.db.get_recent_tasks(RECENT_TASK_COUNT):
            button = Gtk.Button(label=task['name'])
            button.set_relief(Gtk.ReliefStyle.NONE if task['id'] != self.current_task_id
                              else Gtk.ReliefStyle.NORMAL)
            button.set_sensitive(task['id'] != self.current_task_id)
            button.set_tooltip_text(f"Börja logga tid på {task['name']}")
            button.connect("clicked", lambda _b, task_id=task['id']: self.start_tracking(task_id))
            self.recent_flow.add(button)
        self.recent_flow.show_all()

    def _check_active_entry(self):
        """Update the tracking section from the active entry in the database."""
        active_entry = self.db.get_active_entry()
        self.current_task_id = active_entry['task_id'] if active_entry else None
        self.current_entry_id = active_entry['id'] if active_entry else None
        if not self.user_is_typing:
            self.task_search_entry.set_text(active_entry['task_name'] if active_entry else "")
        self.stop_button.set_sensitive(active_entry is not None)

    def _refresh_entries(self):
        """Reload the entries list and the summary for the current filter."""
        self.entries_store.clear()
        self._running_row_ref = None
        start_date, end_date = period_range(self.period, self._today)
        entries = self.db.get_entries(start_date=start_date, end_date=end_date,
                                      task_id=self.filter_task_id)

        self._summary_stored_seconds = 0
        self._summary_running_entry = None
        for entry in entries:
            running = entry['end_time'] is None
            if running:
                self._summary_running_entry = entry
            else:
                self._summary_stored_seconds += entry['duration_seconds'] or 0

            tree_iter = self.entries_store.append([
                entry['id'],
                entry['task_name'],
                format_timestamp(entry['start_time']),
                "Pågående" if running else format_timestamp(entry['end_time']),
                format_duration(entry_seconds(entry)) if running else format_duration(entry['duration_seconds']),
                entry['note'] or "",
            ])
            if running:
                self._running_row_ref = Gtk.TreeRowReference.new(
                    self.entries_store, self.entries_store.get_path(tree_iter))

        self._update_summary()

    def _summary_label_text(self) -> str:
        start_date, end_date = period_range(self.period, self._today)
        if self.period == "today":
            return "Totalt idag"
        if start_date is None:
            return "Totalt (allt)"
        return f"Totalt {start_date:%Y-%m-%d} – {end_date:%Y-%m-%d}"

    def _update_summary(self):
        """Update the total, including the running entry up to now."""
        total = self._summary_stored_seconds
        if self._summary_running_entry is not None:
            running_seconds = entry_seconds(self._summary_running_entry)
            total += running_seconds
            if self._running_row_ref and self._running_row_ref.valid():
                path = self._running_row_ref.get_path()
                self.entries_store[path][COL_DURATION] = format_duration(running_seconds)

        text = f"{self._summary_label_text()}: {format_duration(total)}"
        if self.filter_task_id is not None:
            text += f"  (filtrerat på {GLib.markup_escape_text(self.task_filter_entry.get_text())})"
        self.summary_label.set_markup(f"<b>{text}</b>")

    # --- Timer ---------------------------------------------------------------------

    def _start_timer_update(self):
        if self.timer_label_update_id:
            GLib.source_remove(self.timer_label_update_id)
        self.timer_label_update_id = GLib.timeout_add(1000, self._update_timer)

    def _set_timer_text(self, text: str):
        self.timer_label.set_markup(f"<span size='xx-large' font_family='monospace'>{text}</span>")

    def _update_timer(self):
        """Tick every second: timer, live summary, and resync if needed."""
        active_entry = self.db.get_active_entry()

        # Resync when the active entry changed elsewhere (tray, dialogs,
        # edits), or when the day changed (the "today" filter moves along).
        active_id = active_entry['id'] if active_entry else None
        if active_id != self.current_entry_id or date.today() != self._today:
            self._notify_changed()

        self._set_timer_text(format_duration(entry_seconds(active_entry) if active_entry else 0,
                                             pad_hours=True))
        self._update_summary()
        return True

    # --- Starting and stopping --------------------------------------------------

    def _stop_active_entry(self):
        """Stop the running entry, as recorded in the database (not a cached id)."""
        active_entry = self.db.get_active_entry()
        if active_entry:
            self.db.stop_time_entry(active_entry['id'])

    def start_tracking(self, task_id: int):
        """Start tracking time for a task, stopping any running entry first."""
        self._stop_active_entry()
        self.db.start_time_entry(task_id)
        self.user_is_typing = False
        self._notify_changed()

    def stop_tracking(self):
        """Stop tracking the current task."""
        self._stop_active_entry()
        self._notify_changed()

    # --- Task entry field ------------------------------------------------------------

    def _on_task_search_focus_in(self, widget, event):
        self.user_is_typing = True
        return False

    def _on_task_search_focus_out(self, widget, event):
        self.user_is_typing = False
        self._check_active_entry()  # Restore the current task name
        return False

    def _on_task_completion_match(self, completion, model, tree_iter):
        self.start_tracking(model[tree_iter][0])
        return True

    def _on_task_search_activate(self, entry):
        """Enter in the task field: start that task, or offer to create/activate it."""
        text = entry.get_text().strip()
        if not text:
            return

        matching_task = next((t for t in self.db.get_tasks(active_only=False)
                              if t['name'].lower() == text.lower()), None)
        if matching_task is None:
            self._ask_create_new_task(text)
        elif matching_task['active']:
            self.start_tracking(matching_task['id'])
        else:
            self._ask_activate_task(matching_task)

    def _restore_task_field(self):
        self.user_is_typing = False
        self._check_active_entry()

    def _ask_activate_task(self, task):
        """Ask whether to reactivate an inactive task and start tracking it."""
        if confirm(self, "Uppgiften är inaktiv",
                   f"Uppgiften \"{task['name']}\" finns men är inaktiverad.\n"
                   f"Vill du aktivera den och börja logga tid på den?"):
            self.db.activate_task(task['id'])
            self.start_tracking(task['id'])
        else:
            self._restore_task_field()

    def _ask_create_new_task(self, task_name):
        """Ask whether to create a new task (with a category) and start it."""
        dialog = Gtk.Dialog(title="Skapa ny uppgift", transient_for=self, modal=True)
        dialog.add_button("Avbryt", Gtk.ResponseType.CANCEL)
        dialog.add_button("Skapa och starta", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)

        content = dialog.get_content_area()
        content.set_spacing(10)
        for side in ("top", "bottom", "start", "end"):
            getattr(content, f"set_margin_{side}")(20)

        question_label = Gtk.Label()
        question_label.set_markup(
            f"Uppgiften <b>{GLib.markup_escape_text(task_name)}</b> finns inte.\nVill du skapa den?"
        )
        content.pack_start(question_label, False, False, 0)

        category_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        category_box.set_margin_top(10)
        content.pack_start(category_box, False, False, 0)
        category_box.pack_start(Gtk.Label(label="Kategori:"), False, False, 0)

        category_combo = Gtk.ComboBoxText()
        category_combo.append("0", "Ingen kategori")
        for cat in self.db.get_all_categories(active_only=True):
            category_combo.append(str(cat['id']), cat['name'])
        category_combo.set_active(0)
        category_box.pack_start(category_combo, True, True, 0)

        dialog.show_all()
        response = dialog.run()
        category_id_str = category_combo.get_active_id()
        dialog.destroy()

        if response != Gtk.ResponseType.OK:
            self._restore_task_field()
            return

        category_id = int(category_id_str) if category_id_str not in (None, "0") else None
        try:
            task_id = self.db.add_task(task_name, category_id=category_id)
        except sqlite3.IntegrityError:
            show_error(self, "Kunde inte skapa uppgift",
                       f"Det finns redan en uppgift som heter \"{task_name}\".")
            self._restore_task_field()
            return
        self.start_tracking(task_id)

    # --- Entries filter -------------------------------------------------------------

    def _on_period_toggled(self, button, period_id):
        if button.get_active():
            self.period = period_id
            self._refresh_entries()

    def _set_task_filter(self, task_id: Optional[int]):
        if task_id != self.filter_task_id:
            self.filter_task_id = task_id
            self._refresh_entries()

    def _on_task_filter_entry_changed(self, entry):
        if not entry.get_text().strip():
            self._set_task_filter(None)

    def _on_task_filter_activate(self, entry):
        text = entry.get_text().strip().lower()
        if not text:
            self._set_task_filter(None)
            return
        match = next((t for t in self.db.get_tasks(active_only=False)
                      if t['name'].lower() == text), None)
        if match:
            self._set_task_filter(match['id'])

    def _on_task_filter_completion_match(self, completion, model, tree_iter):
        self.task_filter_entry.set_text(model[tree_iter][1])
        self._set_task_filter(model[tree_iter][0])
        return True

    def _current_filter_entries(self):
        start_date, end_date = period_range(self.period, self._today)
        return self.db.get_entries(start_date=start_date, end_date=end_date,
                                   task_id=self.filter_task_id)

    # --- Entries actions ---------------------------------------------------------------

    def _selected_entry_id(self) -> Optional[int]:
        model, tree_iter = self.entries_tree.get_selection().get_selected()
        return model[tree_iter][COL_ID] if tree_iter else None

    def _on_entry_selection_changed(self, selection):
        has_selection = self._selected_entry_id() is not None
        self.edit_entry_button.set_sensitive(has_selection)
        self.delete_entry_button.set_sensitive(has_selection)

    def _on_entries_key_press(self, widget, event):
        if event.keyval == Gdk.KEY_Delete and self._selected_entry_id() is not None:
            self._delete_selected_entry()
            return True
        return False

    def _on_entries_button_press(self, widget, event):
        """Right-click: context menu with edit/delete."""
        if event.button != 3:
            return False
        path_info = widget.get_path_at_pos(int(event.x), int(event.y))
        if path_info:
            widget.get_selection().select_path(path_info[0])
            menu = Gtk.Menu()
            for label, handler in (("Editera", self._edit_selected_entry),
                                   ("Ta bort", self._delete_selected_entry)):
                item = Gtk.MenuItem(label=label)
                item.connect("activate", lambda _i, h=handler: h())
                menu.append(item)
            menu.show_all()
            menu.popup_at_pointer(event)
        return True

    def _confirm_overlaps(self, data: dict, exclude_id: Optional[int]) -> bool:
        """Warn if the entry overlaps other entries. Returns True to go ahead."""
        overlaps = self.db.get_overlapping_entries(data['start_time'], data['end_time'], exclude_id)
        if not overlaps:
            return True
        lines = "\n".join(
            f"• {o['task_name']}: {format_timestamp(o['start_time'])} – "
            f"{format_timestamp(o['end_time']) if o['end_time'] else 'pågår'}"
            for o in overlaps[:5])
        return confirm(self, "Tiden överlappar andra tidsinmatningar",
                       f"{lines}\n\nSamma tid räknas då två gånger. Spara ändå?")

    def _add_entry(self):
        """Log time afterwards."""
        dialog = EditEntryDialog(parent=self, db=self.db, default_task_id=self.filter_task_id)
        try:
            while True:
                data = dialog.run_until_valid()
                if data is None:
                    return
                if self._confirm_overlaps(data, exclude_id=None):
                    break
            self.db.add_time_entry(data['task_id'], data['start_time'], data['end_time'], data['note'])
        finally:
            dialog.destroy()
        self._notify_changed()

    def _edit_selected_entry(self):
        entry_id = self._selected_entry_id()
        entry = self.db.get_entry(entry_id) if entry_id is not None else None
        if entry is None:
            return

        dialog = EditEntryDialog(parent=self, db=self.db, entry_data=dict(entry))
        try:
            while True:
                data = dialog.run_until_valid()
                if data is None:
                    return
                if self._confirm_overlaps(data, exclude_id=entry_id):
                    break
            self.db.update_time_entry(entry_id, data['task_id'], data['start_time'],
                                      data['end_time'], data['duration_seconds'], data['note'])
        finally:
            dialog.destroy()
        self._notify_changed()

    def _delete_selected_entry(self):
        model, tree_iter = self.entries_tree.get_selection().get_selected()
        if not tree_iter:
            return
        row = model[tree_iter]
        if confirm(self, "Bekräfta borttagning",
                   f"Är du säker på att du vill ta bort tidsinmatningen?\n\n"
                   f"Uppgift: {row[COL_TASK]}\nStarttid: {row[COL_START]}\n"
                   f"Varaktighet: {row[COL_DURATION]}"):
            self.db.delete_time_entry(row[COL_ID])
            self._notify_changed()

    def _export_csv(self):
        entries = self._current_filter_entries()
        if not entries:
            show_error(self, "Inget att exportera", "Det finns inga tidsinmatningar i filtret.")
            return

        start_date, end_date = period_range(self.period, self._today)
        suffix = f"{start_date:%Y-%m-%d}_{end_date:%Y-%m-%d}" if start_date else "allt"

        chooser = Gtk.FileChooserNative.new("Exportera tidsinmatningar", self,
                                            Gtk.FileChooserAction.SAVE, "Spara", "Avbryt")
        chooser.set_do_overwrite_confirmation(True)
        chooser.set_current_name(f"tidrapport_{suffix}.csv")
        response = chooser.run()
        path = chooser.get_filename()
        chooser.destroy()
        if response != Gtk.ResponseType.ACCEPT or not path:
            return

        try:
            # utf-8-sig so that Excel recognises å, ä, ö
            with open(path, "w", newline="", encoding="utf-8-sig") as out:
                write_csv(entries, out)
        except OSError as e:
            show_error(self, "Kunde inte spara filen", str(e))

    def _show_report(self):
        entries = self._current_filter_entries()
        dialog = ReportDialog(self, self._summary_label_text().replace("Totalt", "Sammanställning"),
                              summarize(entries))
        dialog.run()
        dialog.destroy()

    # --- Other windows ------------------------------------------------------------------

    def _on_manage_tasks_clicked(self, button):
        TasksWindow(self.db, parent=self, on_changed=self._notify_changed).show_all()

    def _on_manage_categories_clicked(self, button):
        CategoriesWindow(self.db, parent=self, on_changed=self._notify_changed).show_all()

    def _on_delete_event(self, widget, event):
        """Closing the window hides it; the app keeps running in the tray."""
        self.hide()
        return True

    def cleanup(self):
        """Cleanup before closing."""
        if self.timer_label_update_id:
            GLib.source_remove(self.timer_label_update_id)
