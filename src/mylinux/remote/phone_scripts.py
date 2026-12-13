from __future__ import annotations

import copy
import threading
from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from mylinux.phone import scripts
from mylinux.phone.device import PhoneError
from mylinux.phone.script_runner import TAP_PATIENCE_S, Outcome, Runner
from mylinux.phone.scripts import Script, ScriptError

DESCRIPTION = ("Passos que o PC faz no celular ligado no cabo USB, pelas Mãos do MyLinux: abrir um app, tocar, digitar, "
               "esperar e deslizar. Deixe a tela do celular desbloqueada enquanto um roteiro roda.")
EMPTY_TITLE = "Nenhum roteiro ainda"
EMPTY_SUBTITLE = "Um roteiro é uma lista de passos, como abrir o app de câmera e tirar uma foto."
STEPS_DESCRIPTION = "Rodam nesta ordem. Os textos são procurados na tela do celular, sem diferenciar maiúsculas."
NO_STEPS_TITLE = "Nenhum passo ainda"
NO_STEPS_SUBTITLE = "Use “Adicionar passo”, acima."
STEP_HINTS = {
    "open_app": "O nome do pacote do app, como com.android.camera. Ele aparece no endereço do app na loja (id=…).",
    "tap": f"Toca no que aparece na tela do celular. Se ainda não estiver lá, espera até {TAP_PATIENCE_S} s.",
    "type_text": "Escreve no campo de texto em foco no celular: toque nele num passo antes.",
    "wait": "Uma pausa, para o celular terminar de abrir ou de carregar algo.",
    "wait_for": "Segue para o próximo passo assim que o texto aparecer na tela.",
    "swipe": "Desliza o dedo pelo meio da tela.",
}
CONNECTING = "Ligando ao celular…"
STOPPING = "Parando…"
DIALOG_WIDTH = 560
DIALOG_HEIGHT = 640
PROGRESS_WIDTH = 72


def _escape(text: str) -> str:
    return GLib.markup_escape_text(text)


def _icon_button(icon: str, tooltip: str, callback: Callable[[], None]) -> Gtk.Button:
    button = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tooltip)
    button.add_css_class("flat")
    button.connect("clicked", lambda *_: callback())
    return button


def _text_button(label: str, style: str, callback: Callable[[], None]) -> Gtk.Button:
    button = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
    button.add_css_class(style)
    button.connect("clicked", lambda *_: callback())
    return button


def _dialog_content(dialog: Adw.Dialog, confirm_label: str, on_confirm: Callable[[], None],
                    page: Adw.PreferencesPage) -> Gtk.Button:
    cancel = Gtk.Button(label="Cancelar")
    cancel.connect("clicked", lambda *_: dialog.close())
    confirm = _text_button(confirm_label, "suggested-action", on_confirm)
    header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
    header.pack_start(cancel)
    header.pack_end(confirm)
    view = Adw.ToolbarView()
    view.add_top_bar(header)
    view.set_content(page)
    dialog.set_child(view)
    return confirm


def _sentence(message: str) -> str:
    return message[:1].upper() + message[1:]


class _Entry:
    def __init__(self, key: str, title: str, value: str) -> None:
        self._key = key
        self.row = Adw.EntryRow(title=title, text=value)
        self.rows = [self.row]

    def values(self) -> dict:
        return {self._key: self.row.get_text()}

    def watch(self, callback: Callable[[], None]) -> None:
        self.row.connect("changed", lambda *_: callback())


class _Number:
    def __init__(self, key: str, title: str, limits: tuple[float, float, float], value: float, digits: int = 0,
                 shift: int = 0, subtitle: str = "") -> None:
        self._key = key
        self._digits = digits
        self._shift = shift
        self.row = Adw.SpinRow.new_with_range(*limits)
        self.row.set_title(title)
        self.row.set_subtitle(subtitle)
        self.row.set_digits(digits)
        self.row.set_value(value + shift)
        self.rows = [self.row]

    def values(self) -> dict:
        value = self.row.get_value() - self._shift
        return {self._key: round(value, self._digits) if self._digits else round(value)}

    def watch(self, callback: Callable[[], None]) -> None:
        self.row.connect("notify::value", lambda *_: callback())


class _Choice:
    def __init__(self, key: str, title: str, options: dict[str, str], value: str) -> None:
        self._key = key
        self._ids = list(options)
        self.row = Adw.ComboRow(title=title, model=Gtk.StringList.new([_sentence(o) for o in options.values()]))
        self.row.set_selected(self._ids.index(value) if value in self._ids else 0)
        self.rows = [self.row]

    def selected(self) -> str:
        return self._ids[self.row.get_selected()]

    def values(self) -> dict:
        return {self._key: self.selected()}

    def watch(self, callback: Callable[[], None]) -> None:
        self.row.connect("notify::selected", lambda *_: callback())


class _Target:
    def __init__(self, step: dict) -> None:
        current = next((key for key in scripts.TAP_TARGETS if step.get(key)), "text")
        self._kind = _Choice("", "Procurar por", scripts.TAP_TARGETS, current)
        self._text = _Entry("", "O que procurar", step.get(current, ""))
        self.rows = [*self._kind.rows, *self._text.rows]

    def values(self) -> dict:
        return {self._kind.selected(): self._text.row.get_text()}

    def watch(self, callback: Callable[[], None]) -> None:
        self._kind.watch(callback)
        self._text.watch(callback)


def _fields(kind: str, step: dict) -> list:
    wait_limits = (scripts.MIN_WAIT_S, scripts.MAX_WAIT_S, 0.5)
    if kind == "open_app":
        return [_Entry("package", "Pacote do app", step.get("package", ""))]
    if kind == "tap":
        return [_Target(step), _Number("index", "Qual deles", (1, scripts.MAX_INDEX + 1, 1), step.get("index", 0),
                                       shift=1, subtitle="1 é o primeiro que o celular acha na tela")]
    if kind == "type_text":
        return [_Entry("text", "Texto", step.get("text", ""))]
    if kind == "wait":
        return [_Number("seconds", "Segundos", wait_limits, step.get("seconds", scripts.DEFAULT_WAIT_S), digits=1)]
    if kind == "wait_for":
        return [_Entry("text", "Texto que deve aparecer", step.get("text", "")),
                _Number("timeout", "Esperar no máximo (segundos)", (1, scripts.MAX_WAIT_S, 1),
                        step.get("timeout", scripts.DEFAULT_WAIT_FOR_S))]
    if kind == "swipe":
        return [_Choice("direction", "Para onde", scripts.DIRECTIONS, step.get("direction", "up"))]
    return []


class StepDialog(Adw.Dialog):
    def __init__(self, kind: str, step: dict, on_done: Callable[[dict], None]) -> None:
        super().__init__(title=scripts.STEP_TITLES[kind], content_width=DIALOG_WIDTH)
        self._kind = kind
        self._on_done = on_done
        self.fields = _fields(kind, step)
        group = Adw.PreferencesGroup(description=STEP_HINTS[kind])
        for field in self.fields:
            for row in field.rows:
                group.add(row)
            field.watch(self._validate)
        page = Adw.PreferencesPage()
        page.add(group)
        self.confirm = _dialog_content(self, "Pronto", self._finish, page)
        self._validate()

    def step(self) -> dict:
        values = {"type": self._kind}
        for field in self.fields:
            values.update(field.values())
        return values

    def _validate(self) -> None:
        try:
            scripts.check_step(self.step())
        except ScriptError as exc:
            self.confirm.set_sensitive(False)
            self.confirm.set_tooltip_text(_sentence(str(exc)))
            return
        self.confirm.set_sensitive(True)
        self.confirm.set_tooltip_text(None)

    def _finish(self) -> None:
        step = scripts.check_step(self.step())
        self.close()
        self._on_done(step)


class ScriptDialog(Adw.Dialog):
    def __init__(self, script: Script, on_save: Callable[[Script], None]) -> None:
        super().__init__(title="Editar roteiro" if script.id else "Novo roteiro", content_width=DIALOG_WIDTH,
                         content_height=DIALOG_HEIGHT)
        self.script = copy.deepcopy(script)
        self._on_save = on_save
        self._step_rows: list[Gtk.Widget] = []

        names = Adw.PreferencesGroup()
        self.name_row = Adw.EntryRow(title="Nome", text=script.name)
        self.name_row.connect("changed", lambda *_: self._validate())
        names.add(self.name_row)
        self._add_button = self._add_menu()
        self._steps = Adw.PreferencesGroup(title="Passos", description=STEPS_DESCRIPTION,
                                           header_suffix=self._add_button)
        page = Adw.PreferencesPage()
        page.add(names)
        page.add(self._steps)
        self.save_button = _dialog_content(self, "Salvar", self._save, page)

        actions = Gio.SimpleActionGroup()
        add = Gio.SimpleAction.new("add", GLib.VariantType.new("s"))
        add.connect("activate", lambda _action, value: self.add_step(value.get_string()))
        actions.add_action(add)
        self.insert_action_group("script", actions)
        self._fill()

    @staticmethod
    def _add_menu() -> Gtk.MenuButton:
        menu = Gio.Menu()
        for kind, title in scripts.STEP_TITLES.items():
            menu.append(title, f"script.add('{kind}')")
        button = Gtk.MenuButton(label="Adicionar passo", menu_model=menu, valign=Gtk.Align.CENTER)
        button.add_css_class("flat")
        return button

    def _fill(self) -> None:
        for row in self._step_rows:
            self._steps.remove(row)
        steps = self.script.steps
        self._step_rows = [self._step_row(index, step) for index, step in enumerate(steps)]
        if not steps:
            self._step_rows = [Adw.ActionRow(title=NO_STEPS_TITLE, subtitle=NO_STEPS_SUBTITLE)]
        for row in self._step_rows:
            self._steps.add(row)
        self._validate()

    def _step_row(self, index: int, step: dict) -> Adw.ActionRow:
        row = Adw.ActionRow(title=_escape(scripts.summary(step)))
        number = Gtk.Label(label=str(index + 1), width_chars=2)
        number.add_css_class("dim-label")
        number.add_css_class("numeric")
        row.add_prefix(number)
        up = _icon_button("go-up-symbolic", "Subir", lambda: self.move_step(index, -1))
        up.set_sensitive(index > 0)
        down = _icon_button("go-down-symbolic", "Descer", lambda: self.move_step(index, 1))
        down.set_sensitive(index < len(self.script.steps) - 1)
        for button in (up, down, _icon_button("user-trash-symbolic", "Tirar", lambda: self.remove_step(index))):
            row.add_suffix(button)
        if scripts.has_fields(step["type"]):
            row.set_activatable(True)
            row.connect("activated", lambda *_: self._edit_step(index))
        return row

    def add_step(self, kind: str) -> None:
        if not scripts.has_fields(kind):
            self._append({"type": kind})
            return
        StepDialog(kind, {"type": kind}, self._append).present(self)

    def _append(self, step: dict) -> None:
        self.script.steps.append(step)
        self._fill()

    def _edit_step(self, index: int) -> None:
        def done(step: dict) -> None:
            self.script.steps[index] = step
            self._fill()

        step = self.script.steps[index]
        StepDialog(step["type"], step, done).present(self)

    def move_step(self, index: int, offset: int) -> None:
        steps = self.script.steps
        other = index + offset
        if 0 <= other < len(steps):
            steps[index], steps[other] = steps[other], steps[index]
            self._fill()

    def remove_step(self, index: int) -> None:
        del self.script.steps[index]
        self._fill()

    def _validate(self) -> None:
        count = len(self.script.steps)
        self._add_button.set_sensitive(count < scripts.MAX_STEPS)
        self.save_button.set_sensitive(bool(self.name_row.get_text().strip()) and 0 < count <= scripts.MAX_STEPS)

    def _save(self) -> None:
        self.script.name = self.name_row.get_text().strip()
        self.close()
        self._on_save(self.script)


class PhoneScriptsGroup(Adw.PreferencesGroup):
    def __init__(self, window) -> None:
        new = _text_button("Novo roteiro", "flat", lambda: self._edit(Script("", "", [])))
        super().__init__(title="Roteiros do celular", description=DESCRIPTION, header_suffix=new)
        self._window = window
        self.rows: list[Gtk.Widget] = []
        self._runner: Runner | None = None
        self._running: str | None = None
        self._progress = ""
        self._fraction = 0.0
        self._status_row: Adw.ActionRow | None = None
        self._bar: Gtk.ProgressBar | None = None
        self.refresh()

    def refresh(self) -> None:
        for row in self.rows:
            self.remove(row)
        self._status_row = self._bar = None
        known = scripts.load()
        self.rows = [self._row(script) for script in known]
        if not known:
            self.rows = [Adw.ActionRow(title=EMPTY_TITLE, subtitle=EMPTY_SUBTITLE)]
        for row in self.rows:
            self.add(row)

    def _row(self, script: Script) -> Adw.ActionRow:
        running = script.id == self._running
        subtitle = self._progress if running else scripts.steps_text(len(script.steps))
        row = Adw.ActionRow(title=_escape(script.name), subtitle=_escape(subtitle))
        if running:
            self._status_row = row
            self._bar = Gtk.ProgressBar(fraction=self._fraction, valign=Gtk.Align.CENTER,
                                        width_request=PROGRESS_WIDTH)
            row.add_suffix(self._bar)
            row.add_suffix(_text_button("Parar", "destructive-action", self._cancel))
        else:
            start = _text_button("Rodar", "suggested-action", lambda: self.run_script(script))
            start.set_sensitive(self._runner is None)
            row.add_suffix(start)
        edit = _icon_button("document-edit-symbolic", "Editar", lambda: self._edit(script))
        delete = _icon_button("user-trash-symbolic", "Apagar", lambda: self._confirm_delete(script))
        for button in (edit, delete):
            button.set_sensitive(not running)
            row.add_suffix(button)
        return row

    def _show_progress(self, text: str, fraction: float | None = None) -> None:
        self._progress = text
        if fraction is not None:
            self._fraction = fraction
        if self._status_row is not None and self._bar is not None:
            self._status_row.set_subtitle(_escape(text))
            self._bar.set_fraction(self._fraction)

    def _step_started(self, number: int, total: int, text: str) -> bool:
        if self._runner is not None:
            self._show_progress(f"Passo {number} de {total}: {text}", (number - 1) / total)
        return GLib.SOURCE_REMOVE

    def run_script(self, script: Script) -> None:
        def on_step(number: int, total: int, step: dict) -> None:
            GLib.idle_add(self._step_started, number, total, scripts.summary(step))

        runner = Runner(on_step=on_step)
        self._runner, self._running = runner, script.id
        self._progress, self._fraction = CONNECTING, 0.0
        self.refresh()

        def work() -> None:
            try:
                result: Outcome | Exception = runner.run(script)
            except (PhoneError, OSError) as exc:
                result = exc
            GLib.idle_add(self._finished, script, result)

        threading.Thread(target=work, name="phone-script", daemon=True).start()

    def _cancel(self) -> None:
        if self._runner is not None:
            self._runner.cancel()
            self._show_progress(STOPPING)

    def _finished(self, script: Script, result: Outcome | Exception) -> bool:
        self._runner = self._running = None
        self.refresh()
        if isinstance(result, Outcome):
            self._window.toast(result.message(script.name))
        else:
            self._alert(str(result))
        return GLib.SOURCE_REMOVE

    def _alert(self, message: str) -> None:
        dialog = Adw.AlertDialog(heading="Não deu para rodar o roteiro", body=_sentence(message))
        dialog.add_response("close", "Fechar")
        dialog.present(self._window)

    def _edit(self, script: Script) -> None:
        ScriptDialog(script, self._save).present(self._window)

    def _save(self, script: Script) -> None:
        try:
            saved = scripts.put(script)
        except (ScriptError, OSError) as exc:
            self._window.toast(f"Não salvei o roteiro: {exc}")
            return
        self.refresh()
        self._window.toast(f"“{saved.name}” salvo")

    def _confirm_delete(self, script: Script) -> None:
        dialog = Adw.AlertDialog(heading=f"Apagar “{script.name}”?", body="O roteiro some deste PC.")
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("delete", "Apagar")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)

        def answered(_dialog, response: str) -> None:
            if response == "delete":
                scripts.delete(script.id)
                self.refresh()
                self._window.toast(f"“{script.name}” apagado")

        dialog.connect("response", answered)
        dialog.present(self._window)
