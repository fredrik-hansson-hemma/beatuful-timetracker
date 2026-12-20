"""GTK-free logic for deciding what to do with time spent away.

"Away time" is either the time the screen was locked, or the time the
application was not running while a timer was active (crash, logout,
shutdown). Both cases are resolved the same way, so the logic lives here
where it can be tested without a display.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from database import TimeTrackerDB

# A gap in heartbeats longer than this means the app was not running.
HEARTBEAT_INTERVAL = timedelta(seconds=60)
DOWNTIME_THRESHOLD = timedelta(minutes=5)

# Lock periods shorter than this are silently counted as work.
MIN_LOCK_DURATION = timedelta(minutes=1)

# Lock periods longer than this are more likely a night than a break, so the
# dialog defaults to not logging them.
LONG_AWAY_THRESHOLD = timedelta(hours=3)

CONTINUE = 'continue'
OTHER = 'other'
SKIP = 'skip'


@dataclass
class AwayPeriod:
    """A period during which the user (or the app) was away."""
    entry_id: int
    task_id: int
    task_name: str
    entry_start: datetime
    away_start: datetime
    is_crash: bool

    def duration(self, now: datetime) -> timedelta:
        return now - self.away_start


def estimate_away_start(entry_start: datetime, last_heartbeat: Optional[datetime],
                        now: datetime) -> datetime:
    """Estimate when the app stopped running, based on the last heartbeat.

    The app may have stopped at any point up to one interval after the last
    heartbeat, so we assume it stopped one interval later, but never earlier
    than the entry start and never later than now.
    """
    if last_heartbeat is None:
        return entry_start
    estimate = last_heartbeat + HEARTBEAT_INTERVAL
    return max(entry_start, min(estimate, now))


def detect_away_period(db: TimeTrackerDB, now: Optional[datetime] = None
                               ) -> Optional[AwayPeriod]:
    """Find away time on the running entry.

    Returns an AwayPeriod if the screen was locked, or the app was not
    running for a significant time, while a timer was active; otherwise None.
    """
    if now is None:
        now = datetime.now()

    active = db.get_active_entry()
    if not active:
        return None

    state = db.get_session_state()
    entry_start = datetime.fromisoformat(active['start_time'])

    if state['lock_time']:
        lock_time = max(entry_start, datetime.fromisoformat(state['lock_time']))
        return AwayPeriod(active['id'], active['task_id'], active['task_name'],
                          entry_start, lock_time, is_crash=False)

    last_heartbeat = (datetime.fromisoformat(state['last_heartbeat'])
                      if state['last_heartbeat'] else None)
    away_start = estimate_away_start(entry_start, last_heartbeat, now)
    if now - away_start > DOWNTIME_THRESHOLD:
        return AwayPeriod(active['id'], active['task_id'], active['task_name'],
                          entry_start, away_start, is_crash=True)
    return None


def default_action(period: AwayPeriod, now: datetime) -> str:
    """The pre-selected choice in the away dialog (also used on Esc/Cancel).

    Logging is the default after an ordinary break. When the app was not
    running, or the screen was locked for a long time, the gap is more likely
    a night or a weekend than work, so the default is to not log it.
    """
    if period.is_crash or period.duration(now) > LONG_AWAY_THRESHOLD:
        return SKIP
    return CONTINUE


def resolve_away_time(db: TimeTrackerDB, period: AwayPeriod, action: str,
                      now: datetime, other_task_id: Optional[int] = None) -> None:
    """Apply the user's choice for an away period to the database.

    - continue: the running entry keeps running, so the away time is
      counted on the same task.
    - other: the running entry is stopped when the away period began, the
      away period is logged on other_task_id, and tracking resumes on the
      original task from now.
    - skip: the running entry is stopped when the away period began and
      the away time is not logged.

    Clears the recorded lock time in all cases.
    """
    if action == OTHER and other_task_id is None:
        action = CONTINUE

    if action == OTHER:
        db.stop_time_entry(period.entry_id, period.away_start)
        away_entry = db.start_time_entry(other_task_id, period.away_start)
        db.stop_time_entry(away_entry, now)
        resumed = db.start_time_entry(period.task_id, now)
        # The work goes on, so its note goes along
        original = db.get_entry(period.entry_id)
        if original is not None and original['note']:
            db.set_entry_note(resumed, original['note'])
    elif action == SKIP:
        db.stop_time_entry(period.entry_id, period.away_start)
    else:
        # CONTINUE: the entry is still running; just record that we are alive
        db.update_heartbeat(now)

    db.clear_lock_time()
