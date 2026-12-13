from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from ..core import privileged  # noqa: E402
from . import widgets as w  # noqa: E402

PULSE_MS = 120
HELPER_MISSING_TITLE = "Falta o ajudante do Monitor"
HELPER_MISSING_TEXT = ("As ações que mexem no sistema rodam por um ajudante instalado como administrador. "
                       f"Na pasta onde você baixou o MyLinux, rode uma vez:\n\n{privileged.INSTALL_COMMAND}")


class _ProgressDialog:
    def __init__(self, title: str, parent: Gtk.Widget) -> None:
        self._dialog = Adw.Dialog(title=title, can_close=False, content_width=420)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.add_css_class("ml-monitor-progress-body")
        w.set_margins(box, 24)
        heading = w.heading(title, 3)
        heading.set_halign(Gtk.Align.CENTER)
        heading.set_wrap(True)
        heading.set_justify(Gtk.Justification.CENTER)
        box.append(heading)
        self._bar = Gtk.ProgressBar(pulse_step=0.12)
        box.append(self._bar)
        self._status = w.dim("Pedindo autorização…", caption=False)
        self._status.set_halign(Gtk.Align.CENTER)
        self._status.set_justify(Gtk.Justification.CENTER)
        self._status.set_max_width_chars(44)
        box.append(self._status)
        self._dialog.set_child(box)
        self._pulse_id = 0
        self._start_pulsing()
        self._dialog.present(parent)

    def _pulse(self) -> bool:
        self._bar.pulse()
        return GLib.SOURCE_CONTINUE

    def _start_pulsing(self) -> None:
        if not self._pulse_id:
            self._pulse_id = GLib.timeout_add(PULSE_MS, self._pulse)

    def _stop_pulsing(self) -> None:
        if self._pulse_id:
            GLib.source_remove(self._pulse_id)
            self._pulse_id = 0

    def set_status(self, text: str) -> None:
        if text:
            self._status.set_label(text)

    def set_progress(self, value: float) -> None:
        if value < 0:
            self._start_pulsing()
            return
        self._stop_pulsing()
        self._bar.set_fraction(min(max(value, 0.0), 1.0))

    def close(self) -> None:
        self._stop_pulsing()
        self._dialog.set_can_close(True)
        self._dialog.close()


def _on_main_loop(callback: Callable[..., object]) -> Callable[..., None]:
    def schedule(*args) -> None:
        GLib.idle_add(lambda: (callback(*args), GLib.SOURCE_REMOVE)[1])

    return schedule


def _explain_missing_helper(host) -> None:
    dialog = Adw.AlertDialog(heading=HELPER_MISSING_TITLE, body=HELPER_MISSING_TEXT)
    dialog.add_response("close", "Entendi")
    dialog.present(host)


def _blocked(host) -> bool:
    ok, reason = privileged.available()
    if not ok:
        host.toast(reason)
        return True
    if not privileged.helper_installed():
        _explain_missing_helper(host)
        return True
    return False


def run_privileged(host, args: list[str], *, title: str, success: str = "",
                   on_finish: Callable[[bool], object] | None = None,
                   on_payload: Callable[[str], object] | None = None,
                   on_status: Callable[[str], object] | None = None,
                   silent: bool = False) -> None:
    if _blocked(host):
        if on_finish:
            on_finish(False)
        return
    dialog = None if silent else _ProgressDialog(title, host)

    def status(text: str) -> None:
        if dialog:
            dialog.set_status(text)
        if on_status:
            on_status(text)

    def progress(value: float) -> None:
        if dialog:
            dialog.set_progress(value)

    def finished(result: privileged.OperationResult) -> None:
        if dialog:
            dialog.close()
        message = "Operação cancelada." if result.cancelled else result.error or success
        if message:
            host.toast(message)
        if on_finish:
            on_finish(result.ok)

    privileged.Operation(
        args,
        on_status=_on_main_loop(status),
        on_progress=_on_main_loop(progress),
        on_result=_on_main_loop(on_payload) if on_payload else None,
        on_done=_on_main_loop(finished),
    ).start()
