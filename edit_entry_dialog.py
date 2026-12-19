"""Dialog for adding or editing a time entry."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from datetime import datetime, timedelta
from typing import Optional, Dict

from database import TimeTrackerDB
from timeutil import DISPLAY_FORMAT, complete_datetime_text, elapsed_seconds, format_timestamp
from ui_helpers import show_error


class EditEntryDialog(Gtk.Dialog):
    """Dialog for adding (entry_data None) or editing a time entry."""

    def __init__(self, parent, db: TimeTrackerDB, entry_data: Optional[Dict] = None,
                 default_task_id: Optional[int] = None):
        """Initialize the dialog.

        Args:
            parent: Parent window
            db: Database instance
            entry_data: Entry to edit (keys: id, task_id, start_time, end_time,
                        duration_seconds, note). None to add a new entry.
            default_task_id: Task pre-selected when adding a new entry
        """
        self.is_new = not entry_data
        super().__init__(
            title="Lägg till tid" if self.is_new else "Editera tidsinmatning",
            transient_for=parent,
            modal=True,
            destroy_with_parent=True
        )

        self.db = db
        self.entry_data = entry_data or {}
        self.default_task_id = default_task_id
        self._updating = False  # Prevents recursive updates between fields

        self.set_default_size(500, 400)
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)

        self._build_ui()
        self._populate_fields()

        self.add_button("Avbryt", Gtk.ResponseType.CANCEL)
        save_button = self.add_button("Spara", Gtk.ResponseType.OK)
        save_button.get_style_context().add_class("suggested-action")

    def _labeled_row(self, content: Gtk.Box, label: str, widget: Gtk.Widget):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        lbl = Gtk.Label(label=label)
        lbl.set_width_chars(12)
        lbl.set_xalign(0)
        box.pack_start(lbl, False, False, 0)
        box.pack_start(widget, True, True, 0)
        content.pack_start(box, False, False, 0)

    def _spin(self, upper: int, page: int) -> Gtk.SpinButton:
        spin = Gtk.SpinButton()
        spin.set_range(0, upper)
        spin.set_increments(1, page)
        spin.connect("value-changed", self._on_duration_changed)
        return spin

    def _build_ui(self):
        content = self.get_content_area()
        content.set_spacing(15)
        for side in ("top", "bottom", "start", "end"):
            getattr(content, f"set_margin_{side}")(20)

        self.task_combo = Gtk.ComboBoxText()
        # When adding, only active tasks; when editing, all (the entry may be on an inactive one)
        for task in self.db.get_tasks(active_only=self.is_new):
            self.task_combo.append(str(task['id']), task['name'])
        self._labeled_row(content, "Uppgift:", self.task_combo)

        content.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 5)

        self.start_entry = Gtk.Entry()
        self.start_entry.set_placeholder_text("ÅÅÅÅ-MM-DD HH:MM:SS")
        self.start_entry.connect("changed", self._on_time_changed)
        self.start_entry.connect("focus-out-event", self._on_time_focus_out)
        self._labeled_row(content, "Starttid:", self.start_entry)

        self.end_entry = Gtk.Entry()
        self.end_entry.set_placeholder_text(
            "ÅÅÅÅ-MM-DD HH:MM:SS" if self.is_new else "Tom = pågår fortfarande")
        self.end_entry.connect("changed", self._on_time_changed)
        self.end_entry.connect("focus-out-event", self._on_time_focus_out)
        self._labeled_row(content, "Sluttid:", self.end_entry)

        time_input_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.hours_spin = self._spin(999, 5)
        self.minutes_spin = self._spin(59, 15)
        self.seconds_spin = self._spin(59, 10)
        for spin, unit in ((self.hours_spin, "h"), (self.minutes_spin, "m"), (self.seconds_spin, "s")):
            time_input_box.pack_start(spin, True, True, 0)
            time_input_box.pack_start(Gtk.Label(label=unit), False, False, 0)
        self._labeled_row(content, "Varaktighet:", time_input_box)

        hint = Gtk.Label()
        hint.set_markup("<small>Tips: skriv bara klockslag, t.ex. <i>8</i> eller <i>13:30</i>, "
                        "så fylls dagens datum i.</small>")
        hint.set_xalign(0)
        hint.get_style_context().add_class("dim-label")
        content.pack_start(hint, False, False, 0)

        content.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 5)

        note_label = Gtk.Label(label="Anteckning:")
        note_label.set_xalign(0)
        content.pack_start(note_label, False, False, 0)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(100)
        self.note_textview = Gtk.TextView()
        self.note_textview.set_wrap_mode(Gtk.WrapMode.WORD)
        scrolled.add(self.note_textview)
        content.pack_start(scrolled, True, True, 0)

        content.show_all()

    def _populate_fields(self):
        if self.is_new:
            # Default: the hour up to now, on the given (or first) task
            now = datetime.now().replace(second=0, microsecond=0)
            self.start_entry.set_text((now - timedelta(hours=1)).strftime(DISPLAY_FORMAT))
            self.end_entry.set_text(now.strftime(DISPLAY_FORMAT))
            if self.default_task_id is None or not self.task_combo.set_active_id(str(self.default_task_id)):
                self.task_combo.set_active(0)
            return

        data = self.entry_data
        self.task_combo.set_active_id(str(data['task_id']))
        self.start_entry.set_text(format_timestamp(data['start_time']))
        if data.get('end_time'):
            self.end_entry.set_text(format_timestamp(data['end_time']))
        if data.get('duration_seconds'):
            self._set_duration_from_seconds(data['duration_seconds'])
        if data.get('note'):
            self.note_textview.get_buffer().set_text(data['note'])

    # --- Keeping start, end and duration consistent -----------------------

    def _set_duration_from_seconds(self, total_seconds: int):
        self._updating = True
        hours, rest = divmod(total_seconds, 3600)
        minutes, seconds = divmod(rest, 60)
        self.hours_spin.set_value(hours)
        self.minutes_spin.set_value(minutes)
        self.seconds_spin.set_value(seconds)
        self._updating = False

    def _get_duration_seconds(self) -> int:
        return (int(self.hours_spin.get_value()) * 3600
                + int(self.minutes_spin.get_value()) * 60
                + int(self.seconds_spin.get_value()))

    def _parse(self, entry: Gtk.Entry) -> Optional[datetime]:
        try:
            return datetime.strptime(entry.get_text().strip(), DISPLAY_FORMAT)
        except ValueError:
            return None

    def _update_duration_from_times(self):
        start_dt, end_dt = self._parse(self.start_entry), self._parse(self.end_entry)
        if start_dt and end_dt and end_dt > start_dt:
            self._set_duration_from_seconds(elapsed_seconds(start_dt, end_dt))

    def _on_time_changed(self, widget):
        if not self._updating:
            self._update_duration_from_times()

    def _on_time_focus_out(self, widget, event):
        """Complete a partly typed time when leaving a time field."""
        if self._updating:
            return False

        # The date defaults to the start's date for the end field, else today
        default_date = datetime.now().strftime("%Y-%m-%d")
        if widget is self.end_entry and self._parse(self.start_entry):
            default_date = self._parse(self.start_entry).strftime("%Y-%m-%d")

        text = widget.get_text()
        completed = complete_datetime_text(text, default_date)
        if completed != text:
            self._updating = True
            widget.set_text(completed)
            self._updating = False
            self._update_duration_from_times()
        return False

    def _on_duration_changed(self, widget):
        """Duration changed: move the end time."""
        if self._updating:
            return
        start_dt = self._parse(self.start_entry)
        if not start_dt:
            return
        end_dt = start_dt + timedelta(seconds=self._get_duration_seconds())
        self._updating = True
        self.end_entry.set_text(end_dt.strftime(DISPLAY_FORMAT))
        self._updating = False

    # --- Result -------------------------------------------------------------

    def get_entry_data(self) -> Optional[Dict]:
        """Validate and return the entered data, or None (after showing why)."""
        task_id = self.task_combo.get_active_id()
        if not task_id:
            show_error(self, "Välj en uppgift")
            return None

        start_time = self._parse(self.start_entry)
        end_text = self.end_entry.get_text().strip()
        end_time = self._parse(self.end_entry) if end_text else None
        if start_time is None or (end_text and end_time is None):
            show_error(self, "Ogiltigt datumformat", "Använd ÅÅÅÅ-MM-DD HH:MM:SS")
            return None

        if self.is_new and end_time is None:
            show_error(self, "Ange en sluttid")
            return None

        if end_time and end_time <= start_time:
            show_error(self, "Sluttid måste vara efter starttid")
            return None

        if end_time and end_time > datetime.now():
            show_error(self, "Sluttiden ligger i framtiden")
            return None

        buffer = self.note_textview.get_buffer()
        note = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False).strip()

        return {
            'id': self.entry_data.get('id'),
            'task_id': int(task_id),
            'start_time': start_time,
            'end_time': end_time,
            # A running entry (no end time) has no duration yet; storing one
            # would count it twice in the task totals.
            'duration_seconds': elapsed_seconds(start_time, end_time) if end_time else None,
            'note': note or None,
        }

    def run_until_valid(self) -> Optional[Dict]:
        """Run the dialog, re-showing it on invalid input. Returns data or None."""
        while True:
            if self.run() != Gtk.ResponseType.OK:
                return None
            data = self.get_entry_data()
            if data is not None:
                return data
