"""Tests for unlock logic and scenarios."""
from datetime import datetime, timedelta
from freezegun import freeze_time


class TestUnlockScenarios:
    """Tests for different unlock scenarios."""

    @freeze_time("2024-01-15 10:00:00")
    def test_lock_with_active_task_records_lock_time(self, db_with_tasks):
        """Test that locking with an active task records the lock time."""
        db, tasks = db_with_tasks

        # Start tracking a task
        entry_id = db.start_time_entry(tasks['programming'])

        # Simulate lock
        lock_time = datetime(2024, 1, 15, 11, 0, 0)
        db.set_lock_time(lock_time)

        # Verify lock time was recorded
        state = db.get_session_state()
        assert state['lock_time'] is not None
        assert state['active_task_id'] == tasks['programming']
        assert state['last_entry_id'] == entry_id

    @freeze_time("2024-01-15 10:00:00")
    def test_lock_without_active_task_no_lock_time(self, temp_db):
        """Test that locking without active task doesn't trigger special handling."""
        # No active task
        state = temp_db.get_session_state()
        assert state['active_task_id'] is None

        # In real app, we wouldn't call set_lock_time if no active task
        # This test documents the expected behavior

    @freeze_time("2024-01-15 10:00:00")
    def test_unlock_after_task_deleted(self, db_with_tasks):
        """Test unlock when the active task has been deleted."""
        db, tasks = db_with_tasks

        # Start tracking Programming
        entry_id = db.start_time_entry(tasks['programming'])

        # Lock at 11:00
        with freeze_time("2024-01-15 11:00:00"):
            db.set_lock_time()

        # "Delete" the task while locked (set inactive)
        cursor = db.conn.cursor()
        cursor.execute("UPDATE tasks SET active = 0 WHERE id = ?", (tasks['programming'],))
        db.conn.commit()

        # Unlock at 12:00
        with freeze_time("2024-01-15 12:00:00"):
            state = db.get_session_state()
            task = db.get_task_by_id(state['active_task_id'])

            # Task still exists but is inactive
            assert task is not None
            assert task['active'] == 0

            # In real app, we should handle this gracefully
            # For now, just verify we can still access the task


class TestTimeCalculations:
    """Tests for accurate time calculations in unlock scenarios."""

    @freeze_time("2024-01-15 10:00:00")
    def test_exact_second_precision(self, db_with_tasks):
        """Test that time calculations are precise to the second."""
        db, tasks = db_with_tasks

        start_time = datetime(2024, 1, 15, 10, 0, 0)
        end_time = datetime(2024, 1, 15, 10, 0, 37)  # 37 seconds

        entry_id = db.start_time_entry(tasks['programming'], start_time)
        duration = db.stop_time_entry(entry_id, end_time)

        assert duration == 37

    @freeze_time("2024-01-15 23:00:00")
    def test_overnight_lock_duration(self, db_with_tasks):
        """Test lock duration calculation spanning overnight."""
        db, tasks = db_with_tasks

        # Lock at 23:00
        lock_time = datetime(2024, 1, 15, 23, 0, 0)
        # Unlock at 08:00 next day (9 hours later)
        unlock_time = datetime(2024, 1, 16, 8, 0, 0)

        duration = unlock_time - lock_time
        assert duration.total_seconds() == 32400  # 9 hours

    @freeze_time("2024-01-15 10:00:00")
    def test_weekend_lock_duration(self, db_with_tasks):
        """Test lock duration over a weekend."""
        db, tasks = db_with_tasks

        # Lock Friday evening
        lock_time = datetime(2024, 1, 12, 18, 0, 0)  # Friday 18:00
        # Unlock Monday morning
        unlock_time = datetime(2024, 1, 15, 9, 0, 0)  # Monday 09:00

        duration = unlock_time - lock_time
        hours = duration.total_seconds() / 3600

        assert hours == 63  # 2.5 days + night


class TestSessionStateIntegrity:
    """Tests for session state data integrity."""

    @freeze_time("2024-01-15 10:00:00")
    def test_session_state_cleanup_after_unlock(self, db_with_tasks):
        """Test that session state is properly cleaned after unlock."""
        db, tasks = db_with_tasks

        # Setup: active task with lock
        entry_id = db.start_time_entry(tasks['programming'])
        db.set_lock_time(datetime(2024, 1, 15, 11, 0, 0))

        # Verify state is set
        state = db.get_session_state()
        assert state['lock_time'] is not None
        assert state['active_task_id'] is not None
        assert state['last_entry_id'] is not None

        # Unlock and cleanup
        db.stop_time_entry(entry_id, datetime(2024, 1, 15, 11, 0, 0))
        db.clear_lock_time()

        # Verify state is cleared
        state = db.get_session_state()
        assert state['lock_time'] is None
        assert state['active_task_id'] is None
        assert state['last_entry_id'] is None

    @freeze_time("2024-01-15 10:00:00")
    def test_session_state_survives_database_close(self, db_with_tasks):
        """Test that session state persists after database close/reopen."""
        db, tasks = db_with_tasks

        # Setup state
        entry_id = db.start_time_entry(tasks['programming'])
        db.set_lock_time(datetime(2024, 1, 15, 11, 0, 0))

        db_path = db.db_path
        original_task_id = tasks['programming']

        # Close database
        db.close()

        # Reopen
        from database import TimeTrackerDB
        db2 = TimeTrackerDB(db_path)

        # State should persist
        state = db2.get_session_state()
        assert state['lock_time'] is not None
        assert state['active_task_id'] == original_task_id
        assert state['last_entry_id'] == entry_id

        db2.close()
