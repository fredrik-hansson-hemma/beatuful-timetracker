"""Tests for time helpers, reports, CSV export and new database queries."""
import io
import sqlite3
from datetime import date, datetime

import pytest

from database import TimeTrackerDB
from report import summarize, write_csv
from timeutil import (complete_datetime_text, elapsed_seconds, format_duration,
                      period_range, smart_format_time)


class TestFormatting:
    @pytest.mark.parametrize("seconds,expected", [
        (0, "0:00:00"), (59, "0:00:59"), (3600, "1:00:00"), (3 * 3600 + 61, "3:01:01"),
        (None, "—"), (-5, "0:00:00"),
    ])
    def test_format_duration(self, seconds, expected):
        assert format_duration(seconds) == expected

    def test_format_duration_padded(self):
        assert format_duration(65, pad_hours=True) == "00:01:05"

    @pytest.mark.parametrize("typed,expected", [
        ("8", "8:00:00"), ("8:1", "8:10:00"), ("8:15", "8:15:00"),
        ("13:30:5", "13:30:50"), ("8:", "8:00:00"), ("abc", "abc"),
    ])
    def test_smart_format_time(self, typed, expected):
        assert smart_format_time(typed) == expected

    def test_complete_time_only_adds_date(self):
        assert complete_datetime_text("13:30", "2024-01-15") == "2024-01-15 13:30:00"

    def test_complete_keeps_typed_date(self):
        assert complete_datetime_text("2024-01-10 9", "2024-01-15") == "2024-01-10 9:00:00"


class TestPeriodRange:
    WEDNESDAY = date(2024, 1, 17)

    def test_today(self):
        assert period_range("today", self.WEDNESDAY) == (datetime(2024, 1, 17), datetime(2024, 1, 17))

    def test_week_starts_monday(self):
        assert period_range("week", self.WEDNESDAY)[0] == datetime(2024, 1, 15)

    def test_month(self):
        assert period_range("month", self.WEDNESDAY)[0] == datetime(2024, 1, 1)

    def test_all(self):
        assert period_range("all", self.WEDNESDAY) == (None, None)


class TestElapsedSeconds:
    def test_plain_difference(self):
        assert elapsed_seconds(datetime(2024, 1, 15, 8), datetime(2024, 1, 15, 9, 30)) == 5400

    def test_dst_change_gives_real_time(self, monkeypatch):
        import time
        monkeypatch.setenv("TZ", "Europe/Stockholm")
        time.tzset()
        try:
            # Clocks go forward 02:00 -> 03:00 on 2024-03-31: 01:00-04:00 is 2 real hours
            assert elapsed_seconds(datetime(2024, 3, 31, 1), datetime(2024, 3, 31, 4)) == 2 * 3600
        finally:
            monkeypatch.undo()
            time.tzset()


def _entries(db, tasks):
    cat = db.add_category("Kund", "", "#00ff00")
    db.update_task(tasks['programming'], "Programming", "", cat)
    db.add_time_entry(tasks['programming'], datetime(2024, 1, 15, 8), datetime(2024, 1, 15, 10), "Fix; bug")
    db.add_time_entry(tasks['programming'], datetime(2024, 1, 15, 13), datetime(2024, 1, 15, 14))
    db.add_time_entry(tasks['meetings'], datetime(2024, 1, 15, 10), datetime(2024, 1, 15, 10, 30))
    return db.get_entries()


class TestReport:
    def test_summarize_groups_and_sorts(self, db_with_tasks):
        db, tasks = db_with_tasks
        result = summarize(_entries(db, tasks))

        assert [(c.name, c.seconds) for c in result] == [("Kund", 3 * 3600), ("(Ingen kategori)", 1800)]
        assert result[0].color == "#00ff00"
        assert [(t.name, t.seconds) for t in result[0].tasks] == [("Programming", 3 * 3600)]

    def test_summarize_counts_running_entry_up_to_now(self, db_with_tasks):
        db, tasks = db_with_tasks
        db.start_time_entry(tasks['meetings'], datetime(2024, 1, 15, 9))
        result = summarize(db.get_entries(), now=datetime(2024, 1, 15, 9, 45))
        assert result[0].seconds == 45 * 60

    def test_csv(self, db_with_tasks):
        db, tasks = db_with_tasks
        out = io.StringIO()
        rows = write_csv(_entries(db, tasks), out)

        lines = out.getvalue().splitlines()
        assert rows == 3
        assert lines[0] == "Datum;Uppgift;Kategori;Start;Slut;Timmar;Varaktighet;Anteckning"
        # Oldest first, decimal comma, a semicolon in a note is quoted
        assert lines[1] == '2024-01-15;Programming;Kund;08:00;10:00;2,00;2:00:00;"Fix; bug"'
        assert lines[2] == "2024-01-15;Meetings;;10:00;10:30;0,50;0:30:00;"


class TestNewQueries:
    def test_add_time_entry_does_not_touch_running_timer(self, db_with_tasks):
        db, tasks = db_with_tasks
        running = db.start_time_entry(tasks['programming'])
        db.add_time_entry(tasks['meetings'], datetime(2024, 1, 15, 8), datetime(2024, 1, 15, 9))

        assert db.get_active_entry()['id'] == running
        assert db.get_task_total_time(tasks['meetings']) == 3600

    def test_overlapping_entries(self, db_with_tasks):
        db, tasks = db_with_tasks
        _entries(db, tasks)
        overlaps = db.get_overlapping_entries(datetime(2024, 1, 15, 9, 30), datetime(2024, 1, 15, 10, 15))
        assert [o['task_name'] for o in overlaps] == ["Programming", "Meetings"]

    def test_touching_entries_do_not_overlap(self, db_with_tasks):
        db, tasks = db_with_tasks
        _entries(db, tasks)
        assert db.get_overlapping_entries(datetime(2024, 1, 15, 10, 30), datetime(2024, 1, 15, 13)) == []

    def test_overlap_excludes_the_edited_entry(self, db_with_tasks):
        db, tasks = db_with_tasks
        entry = db.add_time_entry(tasks['meetings'], datetime(2024, 1, 15, 8), datetime(2024, 1, 15, 9))
        assert db.get_overlapping_entries(datetime(2024, 1, 15, 8), datetime(2024, 1, 15, 9), entry) == []

    def test_recent_tasks(self, db_with_tasks):
        db, tasks = db_with_tasks
        _entries(db, tasks)
        db.deactivate_task(tasks['meetings'])
        assert [t['name'] for t in db.get_recent_tasks()] == ["Programming"]

    def test_task_totals(self, db_with_tasks):
        db, tasks = db_with_tasks
        _entries(db, tasks)
        assert db.get_task_totals() == {tasks['programming']: 3 * 3600, tasks['meetings']: 1800}


class TestMigration:
    def test_old_database_gets_new_columns(self, tmp_path):
        path = tmp_path / "old.db"
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
                                description TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE session_state (id INTEGER PRIMARY KEY CHECK (id = 1), active_task_id INTEGER,
                                        lock_time TIMESTAMP, last_entry_id INTEGER);
            INSERT INTO tasks (name) VALUES ('Gammal');
        """)
        conn.close()

        db = TimeTrackerDB(str(path))
        task = db.get_tasks()[0]
        assert task['name'] == "Gammal" and task['active'] == 1 and task['category_id'] is None
        db.update_heartbeat()
        assert db.get_session_state()['last_heartbeat'] is not None
        db.close()

    def test_foreign_keys_enforced(self, temp_db):
        with pytest.raises(sqlite3.IntegrityError):
            temp_db.start_time_entry(9999)
