"""Shared helpers for time arithmetic and formatting.

Times are stored as naive local ISO strings. Durations are computed via
aware datetimes so that a DST change during an entry gives the real elapsed
time, not the wall-clock difference.
"""
from datetime import date, datetime, timedelta
from typing import Optional, Tuple

DISPLAY_FORMAT = "%Y-%m-%d %H:%M:%S"


def elapsed_seconds(start: datetime, end: datetime) -> int:
    """Real seconds between two naive local times (DST-aware)."""
    return int((end.astimezone() - start.astimezone()).total_seconds())


def format_duration(seconds: Optional[float], pad_hours: bool = False) -> str:
    """Format seconds as h:mm:ss (or hh:mm:ss with pad_hours)."""
    if seconds is None:
        return "—"
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    hours_str = f"{hours:02d}" if pad_hours else f"{hours}"
    return f"{hours_str}:{minutes:02d}:{secs:02d}"


def format_hours(seconds: Optional[float]) -> str:
    """Format seconds as decimal hours with two decimals (for reports/export)."""
    return f"{(seconds or 0) / 3600:.2f}"


def format_timestamp(iso_text: Optional[str]) -> str:
    """Format a stored ISO timestamp for display."""
    if not iso_text:
        return ""
    return datetime.fromisoformat(iso_text).strftime(DISPLAY_FORMAT)


def smart_format_time(text: str) -> str:
    """Complete a partly typed time: 8 -> 8:00:00, 8:1 -> 8:10:00, 8:15 -> 8:15:00."""
    cleaned = ''.join(c for c in text if c.isdigit() or c == ':')
    if not cleaned or cleaned == ':' or len(text) > 8:
        return text

    parts = cleaned.split(':')
    if len(parts) > 3:
        return text

    def two_digits(part: str) -> str:
        # A single digit is taken as tens: "1" -> "10"
        if not part:
            return "00"
        return part + "0" if len(part) == 1 else part

    hours = parts[0] or "0"
    minutes = two_digits(parts[1]) if len(parts) > 1 else "00"
    seconds = two_digits(parts[2]) if len(parts) > 2 else "00"
    return f"{hours}:{minutes}:{seconds}"


def complete_datetime_text(text: str, default_date: str) -> str:
    """Complete a typed date-time, adding default_date if only a time was typed."""
    text = text.strip()
    if not text:
        return text
    if ' ' in text:
        date_part, time_part = text.rsplit(' ', 1)
        return f"{date_part} {smart_format_time(time_part)}"
    if '-' in text:
        return text  # A date without time: leave for validation to report
    return f"{default_date} {smart_format_time(text)}"


def period_range(period: str, today: date) -> Tuple[Optional[datetime], Optional[datetime]]:
    """First and last day (as midnight datetimes) of a period filter."""
    midnight = datetime.combine(today, datetime.min.time())
    if period == "today":
        return midnight, midnight
    if period == "week":
        return midnight - timedelta(days=today.weekday()), midnight
    if period == "month":
        return midnight.replace(day=1), midnight
    return None, None
