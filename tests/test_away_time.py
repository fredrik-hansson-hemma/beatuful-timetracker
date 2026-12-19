"""Tests for away_time: the logic the app actually runs after a lock or downtime."""
from datetime import datetime, timedelta


import away_time
from away_time import CONTINUE, OTHER, SKIP


def _total(db, task_id):
    return db.get_task_total_time(task_id)


def _start_and_lock(db, task_id, start, lock):
    entry_id = db.start_time_entry(task_id, start)
    db.update_heartbeat(lock)
    db.set_lock_time(lock)
    return entry_id


START = datetime(2024, 1, 15, 9, 0, 0)
LOCK = datetime(2024, 1, 15, 11, 0, 0)    # 2 h of work
UNLOCK = datetime(2024, 1, 15, 12, 0, 0)  # 1 h away


class TestStopTimeEntryGuard:
    def test_stopping_twice_keeps_first_end_time(self, db_with_tasks):
        db, tasks = db_with_tasks
        entry_id = db.start_time_entry(tasks['programming'], START)
        db.stop_time_entry(entry_id, LOCK)

        duration = db.stop_time_entry(entry_id, UNLOCK)

        assert duration == 7200
        assert _total(db, tasks['programming']) == 7200

    def test_stopping_old_entry_keeps_state_of_new_one(self, db_with_tasks):
        db, tasks = db_with_tasks
        old = db.start_time_entry(tasks['programming'], START)
        db.stop_time_entry(old, LOCK)
        new = db.start_time_entry(tasks['meetings'], LOCK)

        db.stop_time_entry(old, UNLOCK)

        state = db.get_session_state()
        assert state['last_entry_id'] == new
        assert state['active_task_id'] == tasks['meetings']


class TestUnlock:
    def _period(self, db):
        period = away_time.detect_away_period(db, UNLOCK)
        assert period is not None and not period.is_crash
        assert period.away_start == LOCK
        return period

    def test_continue_counts_away_time_once(self, db_with_tasks):
        db, tasks = db_with_tasks
        entry_id = _start_and_lock(db, tasks['programming'], START, LOCK)

        away_time.resolve_away_time(db, self._period(db), CONTINUE, UNLOCK)
        db.stop_time_entry(entry_id, UNLOCK)

        assert _total(db, tasks['programming']) == 3 * 3600
        assert db.get_session_state()['lock_time'] is None

    def test_other_moves_away_time_and_resumes(self, db_with_tasks):
        db, tasks = db_with_tasks
        _start_and_lock(db, tasks['programming'], START, LOCK)

        away_time.resolve_away_time(db, self._period(db), OTHER, UNLOCK,
                                    other_task_id=tasks['meetings'])

        assert _total(db, tasks['programming']) == 2 * 3600
        assert _total(db, tasks['meetings']) == 3600
        active = db.get_active_entry()
        assert active['task_id'] == tasks['programming']
        assert datetime.fromisoformat(active['start_time']) == UNLOCK

    def test_skip_stops_at_lock_time(self, db_with_tasks):
        db, tasks = db_with_tasks
        _start_and_lock(db, tasks['programming'], START, LOCK)

        away_time.resolve_away_time(db, self._period(db), SKIP, UNLOCK)

        assert _total(db, tasks['programming']) == 2 * 3600
        assert db.get_active_entry() is None

    def test_other_without_task_falls_back_to_continue(self, db_with_tasks):
        db, tasks = db_with_tasks
        _start_and_lock(db, tasks['programming'], START, LOCK)

        away_time.resolve_away_time(db, self._period(db), OTHER, UNLOCK)

        assert db.get_active_entry()['start_time'] == START.isoformat()


class TestDowntime:
    HEARTBEAT = datetime(2024, 1, 15, 17, 0, 0)
    NEXT_MORNING = datetime(2024, 1, 16, 8, 0, 0)

    def _setup(self, db, task_id):
        entry_id = db.start_time_entry(task_id, START)
        db.update_heartbeat(self.HEARTBEAT)
        return entry_id

    def test_detects_downtime_from_heartbeat(self, db_with_tasks):
        db, tasks = db_with_tasks
        self._setup(db, tasks['programming'])

        period = away_time.detect_away_period(db, self.NEXT_MORNING)

        assert period.is_crash
        assert period.away_start == self.HEARTBEAT + away_time.HEARTBEAT_INTERVAL

    def test_long_running_entry_with_fresh_heartbeat_is_not_downtime(self, db_with_tasks):
        db, tasks = db_with_tasks
        db.start_time_entry(tasks['programming'], START)
        now = START + timedelta(hours=5)
        db.update_heartbeat(now - timedelta(seconds=30))

        assert away_time.detect_away_period(db, now) is None

    def test_skip_keeps_work_before_downtime(self, db_with_tasks):
        db, tasks = db_with_tasks
        self._setup(db, tasks['programming'])
        period = away_time.detect_away_period(db, self.NEXT_MORNING)

        away_time.resolve_away_time(db, period, SKIP, self.NEXT_MORNING)

        # 09:00 -> 17:01, not deleted and not including the night
        assert _total(db, tasks['programming']) == 8 * 3600 + 60
        assert db.get_active_entry() is None

    def test_other_does_not_double_count(self, db_with_tasks):
        db, tasks = db_with_tasks
        self._setup(db, tasks['programming'])
        period = away_time.detect_away_period(db, self.NEXT_MORNING)

        away_time.resolve_away_time(db, period, OTHER, self.NEXT_MORNING,
                                    other_task_id=tasks['meetings'])
        db.stop_time_entry(db.get_active_entry()['id'], self.NEXT_MORNING)

        downtime = int((self.NEXT_MORNING - period.away_start).total_seconds())
        assert _total(db, tasks['programming']) == 8 * 3600 + 60
        assert _total(db, tasks['meetings']) == downtime

    def test_no_heartbeat_falls_back_to_start_time(self, db_with_tasks):
        db, tasks = db_with_tasks
        db.start_time_entry(tasks['programming'], START)
        db.clear_heartbeat()

        period = away_time.detect_away_period(db, self.NEXT_MORNING)

        assert period.away_start == START


class TestDefaultAction:
    def _lock_period(self, db, task_id, away):
        db.start_time_entry(task_id, START)
        db.set_lock_time(LOCK)
        now = LOCK + away
        return away_time.detect_away_period(db, now), now

    def test_short_lock_defaults_to_continue(self, db_with_tasks):
        db, tasks = db_with_tasks
        period, now = self._lock_period(db, tasks['programming'], timedelta(hours=1))
        assert away_time.default_action(period, now) == CONTINUE

    def test_lock_exactly_three_hours_defaults_to_continue(self, db_with_tasks):
        db, tasks = db_with_tasks
        period, now = self._lock_period(db, tasks['programming'], timedelta(hours=3))
        assert away_time.default_action(period, now) == CONTINUE

    def test_long_lock_defaults_to_skip(self, db_with_tasks):
        db, tasks = db_with_tasks
        period, now = self._lock_period(db, tasks['programming'],
                                        timedelta(hours=3, minutes=1))
        assert away_time.default_action(period, now) == SKIP

    def test_downtime_defaults_to_skip_even_when_short(self, db_with_tasks):
        db, tasks = db_with_tasks
        db.start_time_entry(tasks['programming'], START)
        db.update_heartbeat(START)
        now = START + timedelta(minutes=10)
        period = away_time.detect_away_period(db, now)
        assert period.is_crash
        assert away_time.default_action(period, now) == SKIP
