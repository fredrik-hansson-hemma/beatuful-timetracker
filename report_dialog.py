"""Dialog showing total time per category and task."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from typing import List

from report import CategoryTotal
from timeutil import format_duration, format_hours

COL_NAME, COL_DURATION, COL_HOURS, COL_PERCENT, COL_COLOR = range(5)


class ReportDialog(Gtk.Dialog):
    """Totals per category, expandable to tasks."""

    def __init__(self, parent, title: str, categories: List[CategoryTotal]):
        super().__init__(title=title, transient_for=parent, modal=True)
        self.add_button("Stäng", Gtk.ResponseType.CLOSE)
        self.set_default_size(550, 450)

        content = self.get_content_area()
        content.set_spacing(10)
        for side in ("top", "bottom", "start", "end"):
            getattr(content, f"set_margin_{side}")(10)

        total = sum(c.seconds for c in categories)
        header = Gtk.Label()
        header.set_markup(f"<b>{title}</b>\nTotalt: {format_duration(total)} "
                          f"({format_hours(total).replace('.', ',')} h)")
        header.set_xalign(0)
        content.pack_start(header, False, False, 0)

        store = Gtk.TreeStore(str, str, str, str, str)
        for cat in categories:
            parent_iter = store.append(None, self._row(cat.name, cat.seconds, total, cat.color))
            for task in cat.tasks:
                store.append(parent_iter, self._row(task.name, task.seconds, total, None))

        tree = Gtk.TreeView(model=store)

        color_renderer = Gtk.CellRendererText()
        color_column = Gtk.TreeViewColumn("", color_renderer)
        color_column.set_cell_data_func(color_renderer, self._color_cell)
        tree.append_column(color_column)

        for title_text, col, expand, xalign in (("Kategori / uppgift", COL_NAME, True, 0.0),
                                                 ("Tid", COL_DURATION, False, 1.0),
                                                 ("Timmar", COL_HOURS, False, 1.0),
                                                 ("Andel", COL_PERCENT, False, 1.0)):
            renderer = Gtk.CellRendererText()
            renderer.set_property("xalign", xalign)
            column = Gtk.TreeViewColumn(title_text, renderer, text=col)
            column.set_expand(expand)
            tree.append_column(column)
        tree.expand_all()

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.add(tree)
        content.pack_start(scrolled, True, True, 0)

        if not categories:
            content.pack_start(Gtk.Label(label="Inga tidsinmatningar i filtret."), False, False, 0)

        self.show_all()

    @staticmethod
    def _row(name: str, seconds: int, total: int, color) -> list:
        percent = f"{100 * seconds / total:.0f} %" if total else ""
        return [name, format_duration(seconds), format_hours(seconds).replace('.', ','),
                percent, color or ""]

    @staticmethod
    def _color_cell(column, cell, model, tree_iter, data):
        color = model[tree_iter][COL_COLOR]
        cell.set_property("text", "██" if color else "")
        if color:
            cell.set_property("foreground", color)
