"""Small shared GTK helpers for dialogs."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from typing import Optional


def show_error(parent: Optional[Gtk.Window], title: str, message: str = "") -> None:
    """Show a modal error dialog."""
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.OK,
        text=title
    )
    if message:
        dialog.format_secondary_text(message)
    dialog.run()
    dialog.destroy()


def confirm(parent: Optional[Gtk.Window], title: str, message: str = "") -> bool:
    """Ask a yes/no question. Returns True on yes."""
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        message_type=Gtk.MessageType.QUESTION,
        buttons=Gtk.ButtonsType.YES_NO,
        text=title
    )
    if message:
        dialog.format_secondary_text(message)
    response = dialog.run()
    dialog.destroy()
    return response == Gtk.ResponseType.YES


def form_dialog(parent: Optional[Gtk.Window], title: str, ok_label: str) -> Gtk.Dialog:
    """Create a dialog with Cancel/OK buttons and a padded content area."""
    dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    dialog.add_buttons("Avbryt", Gtk.ResponseType.CANCEL, ok_label, Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    ok = dialog.get_widget_for_response(Gtk.ResponseType.OK)
    ok.get_style_context().add_class("suggested-action")

    content = dialog.get_content_area()
    content.set_spacing(10)
    for side in ("top", "bottom", "start", "end"):
        getattr(content, f"set_margin_{side}")(10)
    return dialog


def add_labeled(box: Gtk.Box, label: str, widget: Gtk.Widget) -> Gtk.Widget:
    """Pack a left-aligned label followed by a widget into a vertical box."""
    lbl = Gtk.Label(label=label)
    lbl.set_xalign(0)
    box.pack_start(lbl, False, False, 0)
    box.pack_start(widget, False, False, 0)
    return widget
