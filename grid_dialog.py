"""Timesheet view: time per task and day, for copying into a time reporting system."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

from report import Grid, write_grid_csv
from ui_helpers import show_error

WEEKDAYS = ["mån", "tis", "ons", "tor", "fre", "lör", "sön"]


def _hours(seconds: int) -> str:
    """Decimal hours as typed into most timesheet systems, blank for zero."""
    return f"{seconds / 3600:.2f}".replace('.', ',') if seconds else ""


class GridDialog(Gtk.Dialog):
    """Tasks as rows, days as columns, with row and day totals."""

    def __init__(self, parent, title: str, grid: Grid, file_suffix: str):
        super().__init__(title=title, transient_for=parent, modal=True)
        self.grid = grid
        self.file_suffix = file_suffix
        self.add_button("Exportera CSV…", Gtk.ResponseType.APPLY)
        self.add_button("Stäng", Gtk.ResponseType.CLOSE)
        self.set_default_size(min(1100, 320 + 70 * len(grid.days)), 420)

        content = self.get_content_area()
        content.set_spacing(10)
        for side in ("top", "bottom", "start", "end"):
            getattr(content, f"set_margin_{side}")(10)

        header = Gtk.Label()
        header.set_markup(f"<b>{title}</b>\nTimmar per uppgift och dag. "
                          f"Totalt {_hours(grid.total) or '0'} h.")
        header.set_xalign(0)
        content.pack_start(header, False, False, 0)

        n_days = len(grid.days)
        # Columns: task, day 1..n, total; plus a bold flag for the totals row
        store = Gtk.ListStore(*([str] * (n_days + 2) + [bool]))
        for row in grid.rows:
            store.append([row.task_name] + [_hours(s) for s in row.seconds_per_day]
                         + [_hours(row.total), False])
        store.append(["Totalt"] + [_hours(s) for s in grid.day_totals]
                     + [_hours(grid.total), True])

        tree = Gtk.TreeView(model=store)
        tree.set_grid_lines(Gtk.TreeViewGridLines.BOTH)
        bold_col = n_days + 2
        titles = ["Uppgift"] + [f"{WEEKDAYS[d.weekday()]} {d.day}/{d.month}" for d in grid.days] + ["Totalt"]
        for i, column_title in enumerate(titles):
            renderer = Gtk.CellRendererText()
            renderer.set_property("xalign", 0.0 if i == 0 else 1.0)
            column = Gtk.TreeViewColumn(column_title, renderer, text=i)
            column.add_attribute(renderer, "weight-set", bold_col)
            renderer.set_property("weight", 700)
            if i == 0:
                column.set_expand(True)
                column.set_resizable(True)
            tree.append_column(column)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.add(tree)
        content.pack_start(scrolled, True, True, 0)

        if not grid.rows:
            content.pack_start(Gtk.Label(label="Inga tidsinmatningar i perioden."), False, False, 0)

        self.show_all()

    def run_dialog(self):
        while self.run() == Gtk.ResponseType.APPLY:
            self._export()

    def _export(self):
        chooser = Gtk.FileChooserNative.new("Exportera tidrapport", self,
                                            Gtk.FileChooserAction.SAVE, "Spara", "Avbryt")
        chooser.set_do_overwrite_confirmation(True)
        chooser.set_current_name(f"tidrapport_per_dag_{self.file_suffix}.csv")
        response = chooser.run()
        path = chooser.get_filename()
        chooser.destroy()
        if response != Gtk.ResponseType.ACCEPT or not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as out:
                write_grid_csv(self.grid, out)
        except OSError as e:
            show_error(self, "Kunde inte spara filen", str(e))
