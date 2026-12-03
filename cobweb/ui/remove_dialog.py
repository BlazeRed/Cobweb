"""Ask before removing one item, then remove it."""

import shlex
import threading

from gi.repository import Adw, GLib, Gtk, Pango

from cobweb.core import remove


def in_thread(work, done) -> None:
    """Run work() off the UI thread, then call done(result, error) on it."""

    def worker():
        try:
            result, error = work(), None
        except Exception as caught:  # the window must always get an answer
            result, error = None, caught
        GLib.idle_add(done, result, error)

    # Not a daemon: quitting must not abandon a running removal or export.
    threading.Thread(target=worker).start()


def show_error(window, heading: str, message: str) -> None:
    label = Gtk.Label(label=message, wrap=True, selectable=True, xalign=0, css_classes=["monospace"])
    scrolled = Gtk.ScrolledWindow(child=label, propagate_natural_height=True, max_content_height=240)
    dialog = Adw.AlertDialog(heading=heading, extra_child=scrolled)
    dialog.add_response("close", "Close")
    dialog.present(window)


def _preview(title: str, size: int | None, planned: remove.Plan, save: bool) -> tuple[Adw.AlertDialog, Gtk.CheckButton]:
    size = planned.bytes_freed if planned.bytes_freed is not None else size
    lines = [f"Frees about {GLib.format_size(size)}." if size else "", planned.note]
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    if planned.packages:
        names = Gtk.Label(label="\n".join(planned.packages), xalign=0, selectable=True)
        box.append(Gtk.Label(label=f"apt removes {len(planned.packages)} package(s):", xalign=0))
        box.append(Gtk.ScrolledWindow(child=names, propagate_natural_height=True, max_content_height=160))
    box.append(Gtk.Label(
        label=shlex.join(planned.command), wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=True, xalign=0,
        css_classes=["monospace", "card", "command"],
    ))
    snapshot = Gtk.CheckButton(label="First save a list of installed packages (gpk snapshot)", active=save)
    box.append(snapshot)
    dialog = Adw.AlertDialog(heading=f"Remove {title}?", body=" ".join(filter(None, lines)), extra_child=box)
    dialog.add_response("cancel", "Cancel")
    dialog.add_response("remove", "Remove")
    dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
    dialog.set_default_response("cancel")
    dialog.set_close_response("cancel")
    dialog.set_focus(snapshot)  # else GTK focuses a label and selects all its text
    return dialog, snapshot


def start(window, title: str, size: int | None, make_plan, finished, snapshot_default: bool = False) -> None:
    """make_plan() returns a remove.Plan. finished(removed) is always called once."""

    def planned_(planned, error):
        if error:
            show_error(window, f"Cannot Remove {title}", str(error))
            finished(False)
            return
        dialog, snapshot = _preview(title, size, planned, snapshot_default)
        dialog.connect("response", answered, planned, snapshot)
        dialog.present(window)

    def answered(_, response, planned, snapshot):
        if response != "remove":
            finished(False)
            return
        save = snapshot.get_active()
        toast = Adw.Toast(title=GLib.markup_escape_text(f"Removing {title}…"), timeout=0)
        window.toasts.add_toast(toast)
        # Keeps the process alive if the window is closed while removing.
        application = window.get_application()
        application.hold()

        def removed(done, error):
            toast.dismiss()
            if error:
                show_error(window, f"Could Not Remove {title}", str(error))
            else:
                message = f"{title} removed" if done else "Removal cancelled"
                window.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(message)))
            # A failed command may still have changed something: reload then too.
            finished(bool(done or error))
            application.release()

        in_thread(lambda: remove.run(planned, save), removed)

    in_thread(make_plan, planned_)
