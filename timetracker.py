#!/usr/bin/env python3
"""Beautiful Time Tracker - Main application."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gio, Gtk, GLib
import signal
import sys
from datetime import datetime
from pydbus import SessionBus, SystemBus
from database import TimeTrackerDB
from main_window import MainWindow
from away_time_dialog import AwayTimeDialog
from tray_indicator import TrayIndicator
import away_time


APP_ID = "io.github.fredrik_hansson_hemma.BeautifulTimeTracker"


class TimeTrackerApp(Gtk.Application):
    """Main time tracker application with lock/unlock handling.

    A Gtk.Application is single-instance: starting the program again while
    it runs (e.g. from the app menu after autostart) just shows the window
    of the running instance instead of starting a second tracker.
    """

    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.db = None
        self.main_window = None
        self.tray = None
        self.heartbeat_update_id = None
        self.screensaver = None
        self._away_dialog_open = False
        self._window_shown = False

    def do_startup(self):
        """Set up the (primary) instance."""
        Gtk.Application.do_startup(self)
        # Keep running when the window is hidden: the app lives in the tray
        self.hold()

        self.db = TimeTrackerDB()
        self.main_window = MainWindow(self.db)
        self.bus = SessionBus()

        # Setup system tray indicator
        self.tray = TrayIndicator(self)
        self.main_window.set_tray(self.tray)

        # Setup DBus signal listeners for screen lock/unlock
        self._setup_dbus_listeners()

        # Check if we were locked and need to show unlock dialog
        self._check_unlock_on_startup()

        # Start heartbeat timer (updates every 60 seconds while tracking)
        self._start_heartbeat_timer()

        # Quit cleanly (stopping the running timer) on Ctrl+C, logout and shutdown
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signum, self._on_quit_signal)

    def do_activate(self):
        """Show the window: at start, and when the program is started again."""
        if not self._window_shown:
            self.main_window.show_all()
            self._window_shown = True
        self.main_window.present()

    def _setup_dbus_listeners(self):
        """Setup DBus listeners for lock/unlock signals."""
        try:
            # Listen to screensaver signals (works for GNOME, Unity, etc.)
            self.screensaver = self.bus.get(
                'org.gnome.ScreenSaver',
                '/org/gnome/ScreenSaver'
            )
            self.screensaver.ActiveChanged.connect(self._on_lock_state_changed)
        except Exception as e:
            print(f"Warning: Could not connect to screensaver DBus: {e}")

        try:
            # Also listen to suspend/resume. login1 lives on the system bus.
            login1 = SystemBus().get(
                'org.freedesktop.login1',
                '/org/freedesktop/login1'
            )
            login1.PrepareForSleep.connect(self._on_prepare_for_sleep)
        except Exception as e:
            print(f"Warning: Could not connect to login1 DBus: {e}")

    def _on_lock_state_changed(self, locked):
        """Handle screen lock state change.

        Args:
            locked: True if screen was locked, False if unlocked
        """
        if locked:
            self._on_lock()
        else:
            self._on_unlock()

    def _on_prepare_for_sleep(self, sleeping):
        """Handle system suspend/resume.

        Args:
            sleeping: True if going to sleep, False if waking up
        """
        if sleeping:
            self._on_lock()
        elif not self._screen_is_locked():
            self._on_unlock()
        # If the screen is still locked after resume, wait for the unlock
        # signal instead of showing the dialog behind the lock screen.

    def _screen_is_locked(self) -> bool:
        """Whether the screensaver/lock screen is currently active."""
        if self.screensaver is None:
            return False
        try:
            return bool(self.screensaver.GetActive())
        except Exception:
            return False

    def _on_lock(self):
        """Handle screen lock event."""
        print("Screen locked")

        # Check if there's an active task
        state = self.db.get_session_state()
        # Lock followed by suspend sends two lock events: keep the first time
        if state and state['active_task_id'] and not state['lock_time']:
            lock_time = datetime.now()
            self.db.set_lock_time(lock_time)
            print(f"Active task detected, lock time recorded: {lock_time}")

    def _on_unlock(self):
        """Handle screen unlock event."""
        print("Screen unlocked")
        self._show_unlock_dialog_if_needed()

    def _check_unlock_on_startup(self):
        """Check on startup for a timer left running by a previous session."""
        if away_time.detect_away_period(self.db):
            # Delay slightly to ensure window manager is ready
            GLib.timeout_add(500, self._handle_away_period)

    def _show_unlock_dialog_if_needed(self):
        """Show the away dialog after unlock, if a timer was running when locked."""
        return self._handle_away_period()

    def _handle_away_period(self):
        """Ask the user what to do with away time, and apply the choice.

        Covers both a screen lock and time when the app was not running.
        """
        # Resume and unlock can both fire while the dialog is open (it runs
        # a nested main loop): never show two dialogs for the same period.
        if self._away_dialog_open:
            return False

        now = datetime.now()
        period = away_time.detect_away_period(self.db, now)

        if period is None:
            self.db.clear_lock_time()
            return False

        if not period.is_crash and period.duration(now) < away_time.MIN_LOCK_DURATION:
            self.db.clear_lock_time()
            return False

        dialog = AwayTimeDialog(
            self.db,
            period.task_name,
            period.duration(now),
            is_crash=period.is_crash,
            start_time=period.away_start,
            default_action=away_time.default_action(period, now)
        )
        self._away_dialog_open = True
        try:
            action, other_task_id = dialog.run_and_get_result()
        finally:
            self._away_dialog_open = False
            dialog.destroy()

        # Time has passed while the dialog was open
        now = datetime.now()
        away_time.resolve_away_time(self.db, period, action, now, other_task_id)
        print(f"Away time resolved: {action}")

        self.main_window.refresh()
        self.tray.update_state()

        return False  # Don't repeat timeout

    def _start_heartbeat_timer(self):
        """Start the heartbeat update timer."""
        if self.heartbeat_update_id:
            GLib.source_remove(self.heartbeat_update_id)

        # Update heartbeat every 60 seconds
        self.heartbeat_update_id = GLib.timeout_add(60000, self._update_heartbeat)

    def _update_heartbeat(self):
        """Update heartbeat if tracking is active."""
        active_entry = self.db.get_active_entry()

        if active_entry:
            self.db.update_heartbeat()

        return True  # Continue calling

    def _on_quit_signal(self):
        """Handle a termination signal."""
        self.quit()
        return False

    def _stop_running_entry(self):
        """Stop the running entry, so a normal exit is not treated as a crash.

        If there is unresolved away time (a locked screen, or downtime not
        yet answered), the entry is stopped where that period began, so the
        away time is not logged.
        """
        active = self.db.get_active_entry()
        if not active:
            return
        period = away_time.detect_away_period(self.db)
        end_time = period.away_start if period else datetime.now()
        self.db.stop_time_entry(active['id'], end_time)
        self.db.clear_lock_time()

    def do_shutdown(self):
        """Cleanup before exit (runs on quit, signals and Avsluta)."""
        if self.db is not None:
            self._stop_running_entry()
            if self.heartbeat_update_id:
                GLib.source_remove(self.heartbeat_update_id)
            self.tray.cleanup()
            self.main_window.cleanup()
            self.db.close()
        Gtk.Application.do_shutdown(self)


def main():
    """Main entry point."""
    app = TimeTrackerApp()
    return app.run(sys.argv)


if __name__ == '__main__':
    sys.exit(main())
