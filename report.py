"""GTK-free reporting: totals per category and task, and CSV export."""
import csv
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, List, Optional, TextIO

from timeutil import elapsed_seconds, format_duration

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
