"""Tests for switching tasks with a backdated start, reminders, periods and the grid."""
import io
from datetime import date, datetime, timedelta

import pytest

import away_time
import tracking
from report import daily_grid, write_grid_csv
from timeutil import period_range, shift_period
from tracking import ReminderTracker, SwitchError, parse_start_time, switch_task

NOW = datetime(2024, 1, 17, 14, 0, 0)  # A Wednesday


class TestParseStartTime:
    def test_empty_means_now(self):
        assert parse_start_time("", NOW) is None
        assert parse_start_time("  nu ", NOW) is None

    @pytest.mark.parametrize("text", ["-15", "- 15", "15 min", "15m", "-15min"])
    def test_minutes_ago(self, text):
        assert parse_start_time(text, NOW) == NOW - timedelta(minutes=15)

    def test_time_of_day(self):
        assert parse_start_time("13:40", NOW) == datetime(2024, 1, 17, 13, 40)
        assert parse_start_time("9", NOW) == datetime(2024, 1, 17, 9, 0)

    def test_later_time_of_day_is_yesterday(self):
        just_after_midnight = datetime(2024, 1, 17, 0, 10)
        assert parse_start_time("23:50", just_after_midnight) == datetime(2024, 1, 16, 23, 50)

    def test_full_datetime(self):
        assert parse_start_time("2024-01-16 08:30", NOW) == datetime(2024, 1, 16, 8, 30)

    def test_garbage(self):
        with pytest.raises(SwitchError):
            parse_start_time("lunch", NOW)


class TestSwitchTask:
    def test_backdated_switch_shortens_running_entry(self, db_with_tasks):
        db, tasks = db_with_tasks
        first = db.start_time_entry(tasks['programming'], NOW - timedelta(hours=2))
        switch_task(db, tasks['meetings'], NOW - timedelta(minutes=20), now=NOW)

        stopped = db.get_entry(first)
        assert stopped['end_time'] == (NOW - timedelta(minutes=20)).isoformat()
        assert stopped['duration_seconds'] == 100 * 60
        active = db.get_active_entry()
        assert active['task_id'] == tasks['meetings']
        assert active['start_time'] == (NOW - timedelta(minutes=20)).isoformat()

    def test_switch_now(self, db_with_tasks):
        db, tasks = db_with_tasks
        db.start_time_entry(tasks['programming'], NOW - timedelta(hours=1))
        switch_task(db, tasks['meetings'], None, now=NOW)
        assert db.get_active_entry()['start_time'] == NOW.isoformat()

    def test_before_running_entry_is_refused(self, db_with_tasks):
        db, tasks = db_with_tasks
        db.start_time_entry(tasks['programming'], NOW - timedelta(minutes=10))
        with pytest.raises(SwitchError):
            switch_task(db, tasks['meetings'], NOW - timedelta(minutes=30), now=NOW)
        assert db.get_active_entry()['task_id'] == tasks['programming']

    def test_future_is_refused(self, db_with_tasks):
        db, tasks = db_with_tasks
        with pytest.raises(SwitchError):
            switch_task(db, tasks['meetings'], NOW + timedelta(minutes=5), now=NOW)

    def test_backdated_start_without_timer_must_not_overlap(self, db_with_tasks):
        db, tasks = db_with_tasks
        db.add_time_entry(tasks['programming'], NOW - timedelta(hours=1), NOW - timedelta(minutes=10))
        with pytest.raises(SwitchError):
            switch_task(db, tasks['meetings'], NOW - timedelta(minutes=30), now=NOW)
        switch_task(db, tasks['meetings'], NOW - timedelta(minutes=10), now=NOW)
        assert db.get_active_entry()['task_id'] == tasks['meetings']

    def test_backdated_stop(self, db_with_tasks):
        db, tasks = db_with_tasks
        entry = db.start_time_entry(tasks['programming'], NOW - timedelta(hours=1))
        tracking.stop_tracking(db, NOW - timedelta(minutes=15), now=NOW)
        assert db.get_entry(entry)['duration_seconds'] == 45 * 60
        assert db.get_active_entry() is None

    def test_stop_before_start_is_refused(self, db_with_tasks):
        db, tasks = db_with_tasks
        db.start_time_entry(tasks['programming'], NOW - timedelta(minutes=5))
        with pytest.raises(SwitchError):
            tracking.stop_tracking(db, NOW - timedelta(minutes=30), now=NOW)


class TestNotes:
    def test_note_on_running_entry(self, db_with_tasks):
        db, tasks = db_with_tasks
        entry = db.start_time_entry(tasks['programming'], NOW)
        db.set_entry_note(entry, "Felsöker exporten")
        assert db.get_active_entry()['note'] == "Felsöker exporten"
        db.set_entry_note(entry, "")
        assert db.get_entry(entry)['note'] is None

    def test_note_follows_work_after_away_on_other_task(self, db_with_tasks):
        db, tasks = db_with_tasks
        entry = db.start_time_entry(tasks['programming'], NOW - timedelta(hours=1))
        db.set_entry_note(entry, "Exporten")
        db.set_lock_time(NOW - timedelta(minutes=30))
        period = away_time.detect_away_period(db, NOW)
        away_time.resolve_away_time(db, period, away_time.OTHER, NOW, tasks['meetings'])
        assert db.get_active_entry()['note'] == "Exporten"


class TestSettings:
    def test_default_and_set(self, temp_db):
        assert temp_db.get_setting("x", "1") == "1"
        temp_db.set_setting("x", "0")
        assert temp_db.get_setting("x", "1") == "0"


class TestReminder:
    def ticks(self, reminder, start, minutes, **kwargs):
        """Tick every 30 s for a number of minutes; return the times reminded."""
        fired = []
        for i in range(minutes * 2 + 1):
            now = start + timedelta(seconds=30 * i)
            if reminder.tick(now, **kwargs):
                fired.append(now)
        return fired

    def test_reminds_after_15_then_every_30_minutes(self):
        fired = self.ticks(ReminderTracker(), NOW, 60, tracking=False, user_present=True)
        assert [f - NOW for f in fired] == [timedelta(minutes=15), timedelta(minutes=45)]

    def test_no_reminder_while_tracking_or_away(self):
        assert not self.ticks(ReminderTracker(), NOW, 60, tracking=True, user_present=True)
        assert not self.ticks(ReminderTracker(), NOW, 60, tracking=False, user_present=False)

    def test_not_outside_working_hours(self):
        evening = datetime(2024, 1, 17, 19, 0)
        saturday = datetime(2024, 1, 20, 10, 0)
        for start in (evening, saturday):
            assert not self.ticks(ReminderTracker(), start, 60, tracking=False, user_present=True)

    def test_tracking_resets(self):
        reminder = ReminderTracker()
        self.ticks(reminder, NOW, 10, tracking=False, user_present=True)
        reminder.tick(NOW + timedelta(minutes=11), tracking=True, user_present=True)
        fired = self.ticks(reminder, NOW + timedelta(minutes=12), 10, tracking=False, user_present=True)
        assert not fired

    def test_suspend_gap_is_not_counted(self):
        reminder = ReminderTracker()
        reminder.tick(NOW, tracking=False, user_present=True)
        assert not reminder.tick(NOW + timedelta(hours=2), tracking=False, user_present=True)


class TestPeriods:
    WEDNESDAY = date(2024, 1, 17)

    def test_full_week_and_month(self):
        assert period_range("week", self.WEDNESDAY) == (datetime(2024, 1, 15), datetime(2024, 1, 21))
        assert period_range("month", date(2024, 2, 10)) == (datetime(2024, 2, 1), datetime(2024, 2, 29))
        assert period_range("month", date(2024, 12, 5))[1] == datetime(2024, 12, 31)

    def test_shift(self):
        assert shift_period("day", self.WEDNESDAY, -1) == date(2024, 1, 16)
        assert shift_period("week", self.WEDNESDAY, -1) == date(2024, 1, 10)
        assert shift_period("month", self.WEDNESDAY, -1) == date(2023, 12, 1)
        assert shift_period("month", date(2024, 12, 31), 1) == date(2025, 1, 1)


class TestGrid:
    def entry(self, task, start, end, category="Kat"):
        return {'task_name': task, 'category_name': category,
                'start_time': start.isoformat(),
                'end_time': end.isoformat() if end else None}

    def test_hours_per_task_and_day(self):
        monday = datetime(2024, 1, 15)
        entries = [
            self.entry("A", monday.replace(hour=8), monday.replace(hour=10)),
            self.entry("A", monday.replace(hour=13), monday.replace(hour=14)),
            self.entry("B", monday.replace(day=16, hour=9), monday.replace(day=16, hour=9, minute=30)),
        ]
        grid = daily_grid(entries, date(2024, 1, 15), date(2024, 1, 21))
        assert len(grid.days) == 7
        assert [r.task_name for r in grid.rows] == ["A", "B"]
        assert grid.rows[0].seconds_per_day[:2] == [3 * 3600, 0]
        assert grid.rows[1].seconds_per_day[:2] == [0, 1800]
        assert grid.day_totals[:2] == [3 * 3600, 1800]
        assert grid.total == 3 * 3600 + 1800

    def test_entry_past_midnight_is_split(self):
        entries = [self.entry("A", datetime(2024, 1, 14, 23, 0), datetime(2024, 1, 15, 1, 0))]
        grid = daily_grid(entries, date(2024, 1, 15), date(2024, 1, 16))
        assert grid.rows[0].seconds_per_day == [3600, 0]

    def test_running_entry_counts_to_now(self):
        entries = [self.entry("A", datetime(2024, 1, 15, 8, 0), None)]
        grid = daily_grid(entries, date(2024, 1, 15), date(2024, 1, 15),
                          now=datetime(2024, 1, 15, 9, 30))
        assert grid.total == 5400

    def test_csv(self):
        entries = [self.entry("A", datetime(2024, 1, 15, 8, 0), datetime(2024, 1, 15, 9, 30))]
        grid = daily_grid(entries, date(2024, 1, 15), date(2024, 1, 16))
        out = io.StringIO()
        write_grid_csv(grid, out)
        lines = out.getvalue().splitlines()
        assert lines[0] == "Uppgift;Kategori;2024-01-15;2024-01-16;Totalt"
        assert lines[1] == "A;Kat;1,50;;1,50"
        assert lines[2] == "Totalt;;1,50;0,00;1,50"
