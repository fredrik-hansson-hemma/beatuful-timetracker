"""System tray indicator for Beautiful Time Tracker."""
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('AppIndicator3', '0.1')
from gi.repository import Gtk, GLib, AppIndicator3

from report import entry_seconds
from timeutil import format_duration

IDLE_ICON = "org.gnome.clocks"
ACTIVE_ICON = "media-playback-start"
# Reserves panel space so the label does not jump as digits change
LABEL_GUIDE = "00:00:00"


class TrayIndicator:
    """System tray indicator with menu for time tracker."""

    def __init__(self, app):
        """Initialize the tray indicator.

        Args:
            app: The TimeTrackerApp instance
        """
        self.app = app
        self.db = app.db
        self.main_window = app.main_window

        self.indicator = AppIndicator3.Indicator.new(
            "beautiful-timetracker", IDLE_ICON,
            AppIndicator3.IndicatorCategory.APPLICATION_STATUS
        )
        self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
        self.indicator.set_title("Time Tracker")

        self.menu = Gtk.Menu()
        self._build_menu()
        self.indicator.set_menu(self.menu)

        self.timer_update_id = GLib.timeout_add(1000, self._update_timer)

    def _build_menu(self):
        # Status item (shows current task and timer)
        self.status_item = Gtk.MenuItem(label="Ingen aktiv uppgift")
        self.status_item.set_sensitive(False)
        self.menu.append(self.status_item)
        self.menu.append(Gtk.SeparatorMenuItem())

        self.show_window_item = Gtk.MenuItem(label="Visa fönster")
        self.show_window_item.connect("activate", self._on_toggle_window)
        self.menu.append(self.show_window_item)
        self.menu.append(Gtk.SeparatorMenuItem())

        # Start/switch task submenu (switching stops the running entry)
        self.start_menu_item = Gtk.MenuItem(label="Starta tidsinmatning")
        self.start_submenu = Gtk.Menu()
        self.start_menu_item.set_submenu(self.start_submenu)
        self.menu.append(self.start_menu_item)

        self.stop_item = Gtk.MenuItem(label="Stoppa tidsinmatning")
        self.stop_item.connect("activate", lambda _w: self.main_window.stop_tracking())
        self.stop_item.set_sensitive(False)
        self.menu.append(self.stop_item)
        self.menu.append(Gtk.SeparatorMenuItem())

        self.remind_item = Gtk.CheckMenuItem(label="Påminn när ingen timer går")
        self.remind_item.set_active(self.app.reminders_enabled())
        self.remind_item.connect("toggled", lambda item: self.app.set_reminders_enabled(item.get_active()))
        self.menu.append(self.remind_item)
        self.menu.append(Gtk.SeparatorMenuItem())

        quit_item = Gtk.MenuItem(label="Avsluta")
        quit_item.connect("activate", lambda _w: self.app.quit())
        self.menu.append(quit_item)

        self.menu.show_all()
        self.update_state()

    def update_state(self):
        """Rebuild the task submenu and update items from the database."""
        active_entry = self.db.get_active_entry()
        active_task_id = active_entry['task_id'] if active_entry else None

        for item in self.start_submenu.get_children():
            self.start_submenu.remove(item)

        tasks = self.db.get_tasks()
        for task in tasks:
            if task['id'] == active_task_id:
                item = Gtk.MenuItem(label=f"● {task['name']}")
                item.set_sensitive(False)
            else:
                item = Gtk.MenuItem(label=task['name'])
                item.connect("activate", lambda _w, task_id=task['id']:
                             self.main_window.start_tracking(task_id))
            self.start_submenu.append(item)

        if not tasks:
            no_tasks = Gtk.MenuItem(label="Inga uppgifter")
            no_tasks.set_sensitive(False)
            self.start_submenu.append(no_tasks)
        self.start_submenu.show_all()

        self.start_menu_item.set_label("Byt uppgift" if active_entry else "Starta tidsinmatning")
        self.stop_item.set_sensitive(active_entry is not None)
        self.indicator.set_icon_full(ACTIVE_ICON if active_entry else IDLE_ICON,
                                     "Tidsinmatning pågår" if active_entry else "Ingen tidsinmatning")
        self._update_timer()

    def _update_timer(self):
        """Update the timer in the panel label and the menu, every second."""
        active_entry = self.db.get_active_entry()
        if active_entry:
            time_str = format_duration(entry_seconds(active_entry), pad_hours=True)
            self.status_item.set_label(f"▶ {active_entry['task_name']} - {time_str}")
            self.indicator.set_label(time_str, LABEL_GUIDE)
            self.indicator.set_title(f"Time Tracker - {time_str}")
        else:
            self.status_item.set_label("Ingen aktiv uppgift")
            self.indicator.set_label("", "")
            self.indicator.set_title("Time Tracker")

        # Keep in step with the window, which can also be closed with its X
        self.show_window_item.set_label(
            "Dölj fönster" if self.main_window.get_visible() else "Visa fönster")
        return True

    def _on_toggle_window(self, widget):
        if self.main_window.get_visible():
            self.main_window.hide()
        else:
            self.main_window.present()
        self._update_timer()

    def cleanup(self):
        """Cleanup before closing."""
        if self.timer_update_id:
            GLib.source_remove(self.timer_update_id)
