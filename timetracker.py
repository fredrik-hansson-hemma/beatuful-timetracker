#!/usr/bin/env python3
"""Beautiful Time Tracker - Main application."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gio, Gtk, GLib
import signal
import sys
from datetime import datetime, timedelta
from pydbus import SessionBus, SystemBus
from database import TimeTrackerDB
from main_window import MainWindow
from away_time_dialog import AwayTimeDialog
from idle_monitor import IdleMonitor
from tray_indicator import TrayIndicator
import away_time
import tracking


APP_ID = "io.github.fredrik_hansson_hemma.BeautifulTimeTracker"

# Activity is checked this often (idle time and reminders)
ACTIVITY_POLL_SECONDS = 10
# No keyboard/mouse input for this long while a timer runs counts as away,
# just like a locked screen
IDLE_THRESHOLD = timedelta(minutes=10)
# Input within this long means the user is back
ACTIVE_AGAIN = timedelta(seconds=2 * ACTIVITY_POLL_SECONDS)
# On lock, idle time longer than this is taken as away already (auto-lock)
LOCK_IDLE_MARGIN = timedelta(minutes=1)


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
        self.idle = None
        self._idle_away = False  # The recorded lock_time came from idleness
        self.reminders = tracking.ReminderTracker()
        self.notifications = None
        self._notification_id = 0
        self.activity_poll_id = None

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

        # Idle detection and "no timer running" reminders
        self.idle = IdleMonitor(self.bus)
        self._setup_notifications()
        self.activity_poll_id = GLib.timeout_add_seconds(ACTIVITY_POLL_SECONDS,
                                                         self._poll_activity)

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
            # An automatic lock comes after some idle time: the user left then
            idle = self.idle.idle_time() if self.idle else None
            if idle is not None and idle > LOCK_IDLE_MARGIN:
                lock_time -= idle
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
            default_action=away_time.default_action(period, now),
            is_idle=self._idle_away and not period.is_crash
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
        self._idle_away = False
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

    # --- Idle detection and reminders ------------------------------------------

    def _poll_activity(self):
        """Every 10 s: detect idleness while tracking, and remind when not tracking."""
        now = datetime.now()
        idle = self.idle.idle_time()
        locked = self._screen_is_locked()
        tracking_now = self.db.get_active_entry() is not None

        if self._idle_away and not tracking_now:
            # The timer was stopped meanwhile: nothing left to ask about
            self._idle_away = False
            self.db.clear_lock_time()
        if tracking_now and idle is not None and not locked and not self._away_dialog_open:
            state = self.db.get_session_state()
            if not state['lock_time'] and idle >= IDLE_THRESHOLD:
                # Treat the idle time like a locked screen, from the last input
                self.db.set_lock_time(now - idle)
                self._idle_away = True
            elif state['lock_time'] and self._idle_away and idle < ACTIVE_AGAIN:
                self._handle_away_period()

        user_present = not locked and (idle is None or idle < IDLE_THRESHOLD)
        if self.reminders.tick(now, tracking_now, user_present) and self.reminders_enabled():
            self._send_reminder()
        return True

    def reminders_enabled(self) -> bool:
        return self.db.get_setting(tracking.REMINDER_SETTING, "1") == "1"

    def set_reminders_enabled(self, enabled: bool):
        self.db.set_setting(tracking.REMINDER_SETTING, "1" if enabled else "0")
        self.reminders.reset()

    def _setup_notifications(self):
        try:
            self.notifications = self.bus.get('org.freedesktop.Notifications',
                                              '/org/freedesktop/Notifications')
            self.notifications.ActionInvoked.connect(self._on_notification_action)
        except Exception as e:
            print(f"Warning: notifications unavailable: {e}")
            self.notifications = None

    def _send_reminder(self):
        """Desktop notification: no timer is running."""
        if self.notifications is None:
            return
        recent = self.db.get_recent_tasks(1)
        actions = []
        if recent:
            actions += [f"start:{recent[0]['id']}", f"Starta {recent[0]['name']}"]
        actions += ["default", "Öppna Time Tracker"]
        minutes = int(tracking.FIRST_REMINDER.total_seconds() // 60)
        try:
            self._notification_id = self.notifications.Notify(
                "Time Tracker", self._notification_id, "org.gnome.clocks",
                "Ingen timer går",
                f"Du har använt datorn i minst {minutes} minuter utan att logga tid.",
                actions, {}, -1)
        except Exception as e:
            print(f"Warning: could not show notification: {e}")

    def _on_notification_action(self, notification_id, action):
        if notification_id != self._notification_id:
            return
        if action.startswith("start:"):
            self.main_window.start_tracking(int(action.split(":", 1)[1]))
        else:
            self.activate()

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
            if self.activity_poll_id:
                GLib.source_remove(self.activity_poll_id)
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
