"""GTK-free logic for starting and switching tasks, and for reminders."""
import re
from datetime import datetime, timedelta
from typing import Optional

from database import TimeTrackerDB
from timeutil import complete_datetime_text


class SwitchError(ValueError):
    """A backdated start time that cannot be used; the message is for the user."""


def parse_start_time(text: str, now: datetime) -> Optional[datetime]:
    """Parse the "from" field for starting a task.

    Accepts an empty field (start now), minutes ago ("-15", "15 min") or a
    time of day ("13:40", "9", or a full "YYYY-MM-DD HH:MM"). A time of day
    later than now is taken as yesterday's (e.g. "23:50" just after midnight).
    Raises SwitchError if the text cannot be understood.
    """
    text = text.strip()
    if not text or text.lower() == "nu":
        return None

    minutes_ago = re.fullmatch(r"-\s*(\d+)\s*(m|min)?|(\d+)\s*(m|min)", text)
    if minutes_ago:
        minutes = int(minutes_ago.group(1) or minutes_ago.group(3))
        return (now - timedelta(minutes=minutes)).replace(microsecond=0)

    completed = complete_datetime_text(text, now.strftime("%Y-%m-%d"))
    try:
        start = datetime.strptime(completed, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        raise SwitchError(f"Förstår inte \"{text}\". Skriv ett klockslag som 13:40, "
                          f"eller antal minuter sedan som -15.")
    if start > now and ' ' not in text and '-' not in text:
        start -= timedelta(days=1)
    return start


def switch_task(db: TimeTrackerDB, task_id: int, start: Optional[datetime] = None,
                now: Optional[datetime] = None) -> int:
    """Start tracking task_id from start (default now), stopping any running entry there.

    Backdating lets you say "I actually switched to this 20 minutes ago":
    the running entry is shortened to end at start. Raises SwitchError if
    start is in the future, before the running entry began, or (with no
    running entry) overlaps an entry already logged.
    """
    now = now or datetime.now()
    if start is None or start >= now:
        if start is not None and start > now + timedelta(seconds=1):
            raise SwitchError("Starttiden ligger i framtiden.")
        start = now

    active = db.get_active_entry()
    if start < now:
        if active is not None:
            active_start = datetime.fromisoformat(active['start_time'])
            if start < active_start:
                raise SwitchError(
                    f"Starttiden är före den pågående tidsinmatningen på "
                    f"\"{active['task_name']}\", som började "
                    f"{active_start:%H:%M}. Redigera den i listan i stället.")
        else:
            overlaps = db.get_overlapping_entries(start, now)
            if overlaps:
                last = overlaps[-1]
                raise SwitchError(
                    f"Tiden från {start:%H:%M} överlappar tidsinmatningen på "
                    f"\"{last['task_name']}\". Välj en senare starttid.")

    if active is not None:
        db.stop_time_entry(active['id'], start)
    return db.start_time_entry(task_id, start)


def stop_tracking(db: TimeTrackerDB, end: Optional[datetime] = None,
                  now: Optional[datetime] = None) -> None:
    """Stop the running entry at end (default now), e.g. "I left at 17:00"."""
    now = now or datetime.now()
    active = db.get_active_entry()
    if active is None:
        return
    if end is None or end >= now:
        if end is not None and end > now + timedelta(seconds=1):
            raise SwitchError("Sluttiden ligger i framtiden.")
        end = now
    active_start = datetime.fromisoformat(active['start_time'])
    if end < active_start:
        raise SwitchError(f"Sluttiden är före starten av tidsinmatningen ({active_start:%H:%M}).")
    db.stop_time_entry(active['id'], end)


# --- Reminder when no timer is running -------------------------------------

FIRST_REMINDER = timedelta(minutes=15)
REPEAT_REMINDER = timedelta(minutes=30)
# Reminders are only given during working hours (Monday-Friday)
WORK_DAYS = range(0, 5)
WORK_HOURS = (7, 18)

REMINDER_SETTING = "remind_untracked"


def in_working_hours(now: datetime) -> bool:
    return now.weekday() in WORK_DAYS and WORK_HOURS[0] <= now.hour < WORK_HOURS[1]


class ReminderTracker:
    """Decides when to remind that no timer is running.

    Only time when the user is actually at the computer, during working
    hours, counts: ticks while the screen is locked or the user is idle are
    ignored, so the reminder measures "working without a timer", not
    "computer left on".
    """

    def __init__(self):
        self.untracked = timedelta(0)
        self.reminded = False
        self._last_tick: Optional[datetime] = None

    def reset(self):
        self.untracked = timedelta(0)
        self.reminded = False
        self._last_tick = None

    def tick(self, now: datetime, tracking: bool, user_present: bool) -> bool:
        """Call periodically. Returns True when a reminder should be shown."""
        last, self._last_tick = self._last_tick, now
        if tracking:
            self.reset()
            return False
        if not user_present or last is None or not in_working_hours(now):
            return False
        # A long gap between ticks (suspend) is not time at the computer
        step = now - last
        if step > timedelta(minutes=5):
            return False
        self.untracked += step
        threshold = REPEAT_REMINDER if self.reminded else FIRST_REMINDER
        if self.untracked >= threshold:
            self.untracked = timedelta(0)
            self.reminded = True
            return True
        return False
