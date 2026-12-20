"""Unified dialog for handling time when user has been away (unlock or crash)."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib
from datetime import datetime, timedelta
from typing import Optional, Tuple
from database import TimeTrackerDB
from timeutil import format_duration


class AwayTimeDialog(Gtk.Dialog):
    """Unified dialog for handling away time - both unlock and crash scenarios."""

    def __init__(self, db: TimeTrackerDB, task_name: str, away_duration: timedelta,
                 is_crash: bool = False, start_time: Optional[datetime] = None,
                 default_action: str = 'continue', is_idle: bool = False):
        """Initialize the away time dialog.

        Args:
            db: Database instance
            task_name: Name of the task that was active
            away_duration: How long the user was away
            is_crash: True if this is crash recovery, False if unlock from lock screen
            is_idle: True if the user was idle (no input) without locking
            default_action: Pre-selected choice, also used on Esc/Cancel
                            ('continue' or 'skip')
            start_time: When the away period began (lock time, or estimated
                        time the app stopped running)
        """
        title = "Timern var igång när programmet stängdes" if is_crash else "Tidsinmatning - Du är tillbaka!"
        super().__init__(
            title=title,
            modal=True,
            destroy_with_parent=True
        )

        self.db = db
        self.task_name = task_name
        self.away_duration = away_duration
        self.is_crash = is_crash
        self.is_idle = is_idle
        self.default_action = default_action
        self.start_time = start_time
        self.result_task_id = None
        self.result_action = None  # 'continue', 'other', or 'skip'

        self.set_default_size(500, 300)
        self.set_position(Gtk.WindowPosition.CENTER)

        # Make dialog stay on top and grab focus
        self.set_keep_above(True)
        self.set_urgency_hint(True)

        self._build_ui()

    def _build_ui(self):
        """Build the dialog UI."""
        content = self.get_content_area()
        content.set_spacing(10)
        content.set_margin_top(20)
        content.set_margin_bottom(20)
        content.set_margin_start(20)
        content.set_margin_end(20)

        # Header - different based on scenario
        if self.is_crash:
            header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=15)
            icon = Gtk.Image.new_from_icon_name("dialog-warning", Gtk.IconSize.DIALOG)
            header_box.pack_start(icon, False, False, 0)

            header_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            header = Gtk.Label()
            header.set_markup("<span size='large' weight='bold'>Programmet var inte igång</span>")
            header.set_xalign(0)
            header_vbox.pack_start(header, False, False, 0)

            subheader = Gtk.Label()
            subheader.set_markup("<span size='small'>En tidsinmatning pågick när programmet stängdes eller datorn stängdes av</span>")
            subheader.set_xalign(0)
            subheader.get_style_context().add_class("dim-label")
            header_vbox.pack_start(subheader, False, False, 0)

            header_box.pack_start(header_vbox, True, True, 0)
            content.pack_start(header_box, False, False, 0)

            # Separator
            content.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 5)
        else:
            header = Gtk.Label()
            header.set_markup("<span size='large' weight='bold'>Välkommen tillbaka!</span>")
            content.pack_start(header, False, False, 0)

        # Duration info
        away_text = format_duration(self.away_duration.total_seconds())

        if self.is_crash:
            duration_text = f"Tid sedan dess: {away_text}"
            if self.start_time:
                duration_label = Gtk.Label()
                duration_label.set_markup(
                    f"<b>Programmet stängdes ungefär:</b> {self.start_time.strftime('%Y-%m-%d %H:%M')}"
                )
                duration_label.set_xalign(0)
                content.pack_start(duration_label, False, False, 0)
        else:
            since = f" (sedan {self.start_time:%H:%M})" if self.start_time else ""
            if self.is_idle:
                duration_text = f"Du har inte använt datorn på {away_text}{since}"
            else:
                duration_text = f"Du var borta i {away_text}{since}"

        duration_label = Gtk.Label(label=duration_text)
        content.pack_start(duration_label, False, False, 0)

        # Task info
        task_info = Gtk.Label()
        escaped_name = GLib.markup_escape_text(self.task_name)
        if self.is_crash:
            task_info.set_markup(f"<b>Aktiv uppgift:</b> {escaped_name}")
        else:
            task_info.set_markup(f"Du loggade tid på uppgiften: <b>{escaped_name}</b>")
        task_info.set_xalign(0 if self.is_crash else 0.5)
        task_info.set_margin_top(10)
        content.pack_start(task_info, False, False, 0)

        # Question
        question = Gtk.Label(label="Vad vill du göra med tiden?")
        question.set_margin_top(20)
        content.pack_start(question, False, False, 0)

        # Radio buttons for choices
        self.radio_continue = Gtk.RadioButton.new_with_label_from_widget(
            None,
            f"Fortsätt logga på '{self.task_name}'"
        )
        content.pack_start(self.radio_continue, False, False, 5)

        self.radio_other = Gtk.RadioButton.new_with_label_from_widget(
            self.radio_continue,
            "Logga på en annan uppgift:"
        )
        content.pack_start(self.radio_other, False, False, 5)

        # Task selector (only enabled when "other" is selected)
        tasks = self.db.get_tasks()
        self.task_combo = Gtk.ComboBoxText()
        self.task_combo.set_margin_start(30)
        self.task_combo.set_sensitive(False)

        for task in tasks:
            if task['name'] != self.task_name:  # Don't show current task
                self.task_combo.append(str(task['id']), task['name'])

        if self.task_combo.get_model() and len(self.task_combo.get_model()) > 0:
            self.task_combo.set_active(0)

        content.pack_start(self.task_combo, False, False, 0)

        self.radio_skip = Gtk.RadioButton.new_with_label_from_widget(
            self.radio_continue,
            "Logga inte tiden (t.ex. lunch, rast)"
        )
        content.pack_start(self.radio_skip, False, False, 5)

        # Pre-select the default. When it is "don't log", say why, so the
        # changing default is visible rather than a surprise on Enter.
        if self.default_action == 'skip':
            self.radio_skip.set_active(True)
            if self.is_crash:
                reason = "programmet var inte igång"
            else:
                reason = "du var borta i mer än 3 timmar"
            hint = Gtk.Label()
            hint.set_markup(f"<i>Förvalt: Logga inte tiden, eftersom {reason}.</i>")
            hint.set_xalign(0)
            hint.set_margin_top(10)
            hint.get_style_context().add_class("dim-label")
            content.pack_start(hint, False, False, 0)
        else:
            self.radio_continue.set_active(True)

        # Connect radio button signals
        self.radio_other.connect("toggled", self._on_radio_toggled)

        # Buttons
        self.add_button("Avbryt", Gtk.ResponseType.CANCEL)
        ok_button = self.add_button("OK", Gtk.ResponseType.OK)
        ok_button.get_style_context().add_class("suggested-action")

        self.show_all()

    def _on_radio_toggled(self, button):
        """Enable/disable task combo based on radio selection."""
        self.task_combo.set_sensitive(self.radio_other.get_active())

    def run_and_get_result(self) -> Tuple[Optional[str], Optional[int]]:
        """Run dialog and return the user's choice.

        Returns:
            Tuple of (action, task_id) where:
            - action: 'continue', 'other', or 'skip'
            - task_id: ID of task to log to (if action is 'other'), otherwise None

        If the user cancels, the pre-selected default_action is used.
        """
        response = self.run()

        if response == Gtk.ResponseType.OK:
            if self.radio_continue.get_active():
                return ('continue', None)
            elif self.radio_other.get_active():
                task_id = self.task_combo.get_active_id()
                if task_id:
                    return ('other', int(task_id))
                else:
                    # No other task available or selected - default to continue
                    return ('continue', None)
            elif self.radio_skip.get_active():
                return ('skip', None)

        # User cancelled or closed dialog - use the pre-selected default
        return (self.default_action, None)
