"""GTK-free reporting: totals per category and task, and CSV export."""
import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, Iterable, List, Optional, TextIO

from timeutil import days_in_range, elapsed_seconds, format_duration

NO_CATEGORY = "(Ingen kategori)"


def entry_seconds(entry, now: Optional[datetime] = None) -> int:
    """Seconds of an entry; a running entry counts up to now."""
    if entry['end_time'] is not None:
        return entry['duration_seconds'] or 0
    now = now or datetime.now()
    return max(0, elapsed_seconds(datetime.fromisoformat(entry['start_time']), now))


@dataclass
class TaskTotal:
    name: str
    seconds: int = 0


@dataclass
class CategoryTotal:
    name: str
    color: Optional[str]
    seconds: int = 0
    tasks: List[TaskTotal] = field(default_factory=list)


def summarize(entries: Iterable, now: Optional[datetime] = None) -> List[CategoryTotal]:
    """Group entries into totals per category and task, largest first."""
    categories = {}
    for entry in entries:
        seconds = entry_seconds(entry, now)
        cat_name = entry['category_name'] or NO_CATEGORY
        cat = categories.setdefault(cat_name, CategoryTotal(cat_name, entry['category_color']))
        cat.seconds += seconds
        task = next((t for t in cat.tasks if t.name == entry['task_name']), None)
        if task is None:
            task = TaskTotal(entry['task_name'])
            cat.tasks.append(task)
        task.seconds += seconds

    result = sorted(categories.values(), key=lambda c: c.seconds, reverse=True)
    for cat in result:
        cat.tasks.sort(key=lambda t: t.seconds, reverse=True)
    return result


CSV_HEADER = ["Datum", "Uppgift", "Kategori", "Start", "Slut",
              "Timmar", "Varaktighet", "Anteckning"]


def write_csv(entries: Iterable, out: TextIO, now: Optional[datetime] = None) -> int:
    """Write entries as CSV, oldest first. Returns the number of rows.

    Uses semicolons and decimal commas, which is what Excel and LibreOffice
    expect with Swedish settings. Running entries are counted up to now.
    """
    writer = csv.writer(out, delimiter=';')
    writer.writerow(CSV_HEADER)
    rows = 0
    for entry in sorted(entries, key=lambda e: e['start_time']):
        start = datetime.fromisoformat(entry['start_time'])
        end = datetime.fromisoformat(entry['end_time']) if entry['end_time'] else None
        seconds = entry_seconds(entry, now)
        writer.writerow([
            start.strftime("%Y-%m-%d"),
            entry['task_name'],
            entry['category_name'] or "",
            start.strftime("%H:%M"),
            end.strftime("%H:%M") if end else "pågår",
            f"{seconds / 3600:.2f}".replace('.', ','),
            format_duration(seconds),
            entry['note'] or "",
        ])
        rows += 1
    return rows


# --- Timesheet grid: task x day ----------------------------------------------

@dataclass
class GridRow:
    task_name: str
    category_name: str
    seconds_per_day: List[int]

    @property
    def total(self) -> int:
        return sum(self.seconds_per_day)


@dataclass
class Grid:
    days: List[date]
    rows: List[GridRow]

    @property
    def day_totals(self) -> List[int]:
        return [sum(row.seconds_per_day[i] for row in self.rows) for i in range(len(self.days))]

    @property
    def total(self) -> int:
        return sum(row.total for row in self.rows)


def _split_by_day(start: datetime, end: datetime) -> Dict[date, int]:
    """Seconds of [start, end) falling on each day (an entry past midnight is split)."""
    result = {}
    while start < end:
        next_midnight = datetime.combine(start.date() + timedelta(days=1), datetime.min.time())
        part_end = min(end, next_midnight)
        result[start.date()] = result.get(start.date(), 0) + elapsed_seconds(start, part_end)
        start = part_end
    return result


def daily_grid(entries: Iterable, first_day: date, last_day: date,
               now: Optional[datetime] = None) -> Grid:
    """Time per task and day, as in a timesheet. Rows sorted by task name."""
    now = now or datetime.now()
    days = days_in_range(first_day, last_day)
    index = {day: i for i, day in enumerate(days)}
    rows: Dict[str, GridRow] = {}
    for entry in entries:
        start = datetime.fromisoformat(entry['start_time'])
        end = datetime.fromisoformat(entry['end_time']) if entry['end_time'] else now
        for day, seconds in _split_by_day(start, end).items():
            if day not in index:
                continue
            row = rows.setdefault(entry['task_name'], GridRow(
                entry['task_name'], entry['category_name'] or "", [0] * len(days)))
            row.seconds_per_day[index[day]] += seconds
    return Grid(days, sorted(rows.values(), key=lambda r: r.task_name.lower()))


def _hours(seconds: int) -> str:
    return f"{seconds / 3600:.2f}".replace('.', ',')


def write_grid_csv(grid: Grid, out: TextIO) -> None:
    """Write the grid as CSV in decimal hours (Swedish Excel/LibreOffice format)."""
    writer = csv.writer(out, delimiter=';')
    writer.writerow(["Uppgift", "Kategori"] + [d.isoformat() for d in grid.days] + ["Totalt"])
    for row in grid.rows:
        writer.writerow([row.task_name, row.category_name]
                        + [_hours(s) if s else "" for s in row.seconds_per_day]
                        + [_hours(row.total)])
    writer.writerow(["Totalt", ""] + [_hours(s) for s in grid.day_totals] + [_hours(grid.total)])
