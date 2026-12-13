from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from mylinux.alexa_bridge import service  # noqa: E402
from mylinux.alexa_bridge.commands import (  # noqa: E402
    APP, LOCK, MUSIC, NAME_MAX, ORDER, ROUTINE, SOUND, SUSPEND, TEXT, TYPES, URL, VOLUME, Command, available_routines,
    describe, phrases,
)
from mylinux.transfer.page import when  # noqa: E402

QR_MODULE = 8
QR_BORDER = 2
TICK_MS = 1000

STEPS = (
    "No app Alexa do celular: Dispositivos › + › Adicionar dispositivo.",
    "Escolha Matter (ou role até \"Outro\" › Matter) e diga que o aparelho tem o logo Matter.",
    "Aponte a câmera para o QR desta página, ou toque em \"Tentar de outra forma\" e digite o código.",
    "A Alexa acha todos os comandos de uma vez (Som do PC, Volume do PC, as rotinas…). Deixe os nomes como estão: "
    "são o que você fala.",
)
SUGGESTED_NAMES = {VOLUME: "Volume do PC", MUSIC: "Música do PC", LOCK: "Bloqueio do PC", SUSPEND: "Descanso do PC"}


def capitalized(text: str) -> str:
    return text[:1].upper() + text[1:]


def qr_pixels(matrix: list[str], module: int = QR_MODULE, border: int = QR_BORDER) -> tuple[bytes, int]:
    n = len(matrix) + 2 * border
    side = n * module
    white, black = b"\xff\xff\xff", b"\x00\x00\x00"
    rows = []
    for y in range(n):
        inside = border <= y < n - border
        cells = []
        for x in range(n):
            dark = inside and border <= x < n - border and matrix[y - border][x - border] == "1"
            cells.append((black if dark else white) * module)
        rows.append(b"".join(cells) * module)
    return b"".join(rows), side


def qr_texture(matrix: list[str]):
    if not matrix:
        return None
    data, side = qr_pixels(matrix)
    return Gdk.MemoryTexture.new(side, side, Gdk.MemoryFormat.R8G8B8, GLib.Bytes.new(data), side * 3)


def _sound_note(info: dict) -> str:
    if info["muted"] is None:
        return ""
    return " O PC está mudo agora." if info["muted"] else " O som do PC está ligado."


def status_text(info: dict, preparing: str | None = None) -> tuple[str, str, str, bool]:
    if preparing:
        return "Preparando a ponte", preparing, "", True
    if not info["on"]:
        if not info["ready"]:
            return ("Desligado", "Ao ligar, o MyLinux instala a ponte Matter (o matter.js, uns 150 MB do npm) e o PC "
                    "aparece para a Alexa.", "audio-volume-muted-symbolic", False)
        return "Desligado", "A Alexa não enxerga o PC.", "audio-volume-muted-symbolic", False
    if info["error"]:
        return "A ponte não está funcionando", info["error"], "dialog-warning-symbolic", False
    if info["opening"] or not info["running"]:
        return "Abrindo a ponte…", "", "", True
    if info["alexa"]:
        return ("Pareado com a Alexa", "Os comandos abaixo são aparelhos na Alexa." + _sound_note(info),
                "object-select-symbolic", False)
    if info["paired"]:
        return ("Pareado", "Pareado com outra casa inteligente (não a Alexa)." + _sound_note(info),
                "object-select-symbolic", False)
    return ("Esperando o pareamento", "Pareie pelo app Alexa com o QR ou o código abaixo.",
            "network-wireless-symbolic", False)


def app_name(app_id: str) -> str:
    from gi.repository import Gio

    try:
        info = Gio.DesktopAppInfo.new(app_id) if app_id else None
    except TypeError:
        info = None
    return info.get_name() if info else app_id


def _flat_button(icon: str, tooltip: str, on_click) -> Gtk.Button:
    button = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tooltip)
    button.add_css_class("flat")
    button.connect("clicked", lambda *_: on_click())
    return button


def _confirm(window, heading: str, body: str, verb: str, label: str, on_confirm) -> None:
    dialog = Adw.AlertDialog(heading=heading, body=body)
    dialog.add_response("cancel", "Cancelar")
    dialog.add_response(verb, label)
    dialog.set_response_appearance(verb, Adw.ResponseAppearance.DESTRUCTIVE)
    dialog.set_default_response("cancel")
    dialog.connect("response", lambda _d, answer: answer == verb and on_confirm())
    dialog.present(window)


class AlexaBridgePage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="PC na Alexa", tag="alexa_bridge")
        from mylinux.remote.network import firewall_enabled

        self._window = window
        self._seen: tuple | None = None
        self._firewall_on = firewall_enabled()
        self._syncing = False
        self._preparing: str | None = None
        self._matrix: list[str] = []
        self._command_rows: list[Gtk.Widget] = []
        self._commands_seen: list | None = None

        page = Adw.PreferencesPage()
        page.add(self._top_group())
        page.add(self._pairing_group())
        page.add(self._firewall_group())
        page.add(self._commands_group())
        page.add(self._forget_group())
        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.set_content(page)
        self.set_child(content)

        self._refresh()
        self._timer = GLib.timeout_add(TICK_MS, self._tick)
        self.connect("destroy", lambda *_: GLib.source_remove(self._timer))

    def _top_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            description="Cada comando abaixo vira um aparelho na Alexa: \"Alexa, liga o Modo gamer\", \"desliga o "
            "Som do PC\", \"coloca o Volume do PC em 30%\". Vai pelo Matter, na rede de casa: o Echo fala direto com "
            "o PC, sem nuvem e sem skill (não usa a conta Amazon da aba Aparelhos)."
        )
        self._switch = Adw.SwitchRow(title="Deixar a Alexa controlar o PC")
        self._switch.connect("notify::active", self._switched)
        group.add(self._switch)
        self._status = Adw.ActionRow(title_lines=2, subtitle_lines=4)
        self._icon = Gtk.Image(icon_name="audio-volume-muted-symbolic")
        self._spinner = Adw.Spinner(valign=Gtk.Align.CENTER, visible=False)
        self._status.add_prefix(self._icon)
        self._status.add_prefix(self._spinner)
        self._prepare_button = Gtk.Button(label="Preparar", valign=Gtk.Align.CENTER, visible=False)
        self._prepare_button.add_css_class("suggested-action")
        self._prepare_button.connect("clicked", lambda *_: self._start_preparing(enable_after=False))
        self._status.add_suffix(self._prepare_button)
        group.add(self._status)
        self._last = Adw.ActionRow(title="Último pedido da Alexa", visible=False)
        self._last.add_prefix(Gtk.Image(icon_name="audio-speakers-symbolic"))
        group.add(self._last)
        return group

    def _pairing_group(self) -> Adw.PreferencesGroup:
        self._pairing = Adw.PreferencesGroup(title="Parear no app Alexa", visible=False)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24, margin_top=12, margin_bottom=12,
                      margin_start=12, margin_end=12)
        self._qr = Gtk.Picture(can_shrink=False, valign=Gtk.Align.START)
        box.append(Gtk.Frame(child=self._qr, valign=Gtk.Align.START))
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True)
        label = Gtk.Label(label="Código", xalign=0)
        label.add_css_class("dim-label")
        side.append(label)
        code_line = Gtk.Box(spacing=8)
        self._code = Gtk.Label(xalign=0, selectable=True)
        self._code.add_css_class("title-1")
        self._code.add_css_class("monospace")
        code_line.append(self._code)
        code_line.append(_flat_button("edit-copy-symbolic", "Copiar o código", lambda: self._copy(
            self._code.get_label().replace("-", ""), "Código copiado")))
        side.append(code_line)
        for number, step in enumerate(STEPS, 1):
            side.append(Gtk.Label(label=f"{number}. {step}", xalign=0, wrap=True))
        box.append(side)
        self._pairing.add(box)
        return self._pairing

    def _firewall_group(self) -> Adw.PreferencesGroup:
        self._firewall = Adw.PreferencesGroup(
            title="Firewall",
            description="O firewall do PC barra o Echo até liberar a porta da ponte na rede de casa. Rode uma vez "
            "no terminal (pede a sua senha):",
            visible=False,
        )
        self._rule = Adw.ActionRow(subtitle_selectable=True, use_markup=False)
        self._rule.add_css_class("monospace")
        self._rule.add_suffix(_flat_button("edit-copy-symbolic", "Copiar", lambda: self._copy(
            self._rule.get_subtitle() or "", "Comando copiado")))
        self._firewall.add(self._rule)
        return self._firewall

    def _commands_group(self) -> Adw.PreferencesGroup:
        self._commands = Adw.PreferencesGroup(
            title="Comandos na Alexa",
            description="A Alexa só entende ligar, desligar e porcentagem, por isso cada comando tem um nome. Para "
            "falar do seu jeito (\"abre o Spotify\", \"mute o PC\"), crie uma rotina no app Alexa: Mais › Rotinas › "
            "+; Quando: Voz; Ação: Casa inteligente › o comando.",
        )
        add = Gtk.Button(child=Adw.ButtonContent(icon_name="list-add-symbolic", label="Novo comando"),
                         valign=Gtk.Align.CENTER)
        add.add_css_class("flat")
        add.connect("clicked", lambda *_: NewCommandDialog(self._window, self._added).present(self._window))
        self._commands.set_header_suffix(add)
        return self._commands

    def _forget_group(self) -> Adw.PreferencesGroup:
        self._forget = Adw.PreferencesGroup(visible=False)
        forget = Adw.ButtonRow(title="Esquecer o pareamento")
        forget.add_css_class("destructive-action")
        forget.connect("activated", lambda *_: self._ask_forget())
        self._forget.add(forget)
        return self._forget

    def _tick(self) -> bool:
        self._refresh()
        return GLib.SOURCE_CONTINUE

    def _refresh(self, force: bool = False) -> None:
        info = service.summary()
        seen = (repr(sorted(info.items())), self._preparing)
        if seen == self._seen and not force:
            return
        self._seen = seen
        self._syncing = True
        self._switch.set_active(info["on"])
        self._syncing = False
        self._switch.set_sensitive(self._preparing is None)
        self._show_status(info)
        self._show_last(info)
        self._show_pairing(info)
        self._firewall.set_visible(info["on"] and self._firewall_on)
        self._rule.set_subtitle(info["firewall"])
        self._forget.set_visible(info["on"] and info["paired"])
        self._show_commands()

    def _show_status(self, info: dict) -> None:
        title, subtitle, icon, busy = status_text(info, self._preparing)
        self._status.set_title(GLib.markup_escape_text(title))
        self._status.set_subtitle(GLib.markup_escape_text(subtitle))
        self._status.set_visible(bool(title))
        self._spinner.set_visible(busy)
        self._icon.set_visible(not busy)
        if icon:
            self._icon.set_from_icon_name(icon)
        self._prepare_button.set_visible(info["on"] and not info["ready"] and self._preparing is None)

    def _show_last(self, info: dict) -> None:
        if not (info["last"] and info["lastAt"]):
            self._last.set_visible(False)
            return
        self._last.set_subtitle(GLib.markup_escape_text(f"{capitalized(info['last'])} · {when(info['lastAt'])}"))
        self._last.set_visible(info["on"])

    def _show_pairing(self, info: dict) -> None:
        waiting = info["on"] and info["running"] and not info["alexa"] and bool(info["code"])
        self._pairing.set_visible(waiting)
        if not waiting:
            return
        self._code.set_label(info["code"])
        if info["qrMatrix"] != self._matrix:
            self._matrix = list(info["qrMatrix"])
            self._qr.set_paintable(qr_texture(self._matrix))

    def _copy(self, text: str, toast: str) -> None:
        if not text:
            return
        Gdk.Display.get_default().get_clipboard().set(text)
        self._window.toast(toast)

    def _switched(self, switch, _param) -> None:
        if self._syncing:
            return
        if switch.get_active() and not service.is_ready():
            self._start_preparing(enable_after=True)
            return
        service.set_enabled(switch.get_active())
        if switch.get_active():
            self._ensure_service()
        self._refresh(force=True)

    def _ensure_service(self) -> None:
        from mylinux import service as background

        if not background.is_running():
            threading.Thread(target=background.sync, name="mylinux-alexa-service", daemon=True).start()

    def _start_preparing(self, enable_after: bool) -> None:
        if self._preparing is not None:
            return
        self._preparing = "Começando…"

        def say(text: str) -> None:
            GLib.idle_add(self._preparing_says, text)

        def run() -> None:
            ok = service.prepare(say)
            GLib.idle_add(self._prepared, ok, enable_after)

        threading.Thread(target=run, name="mylinux-alexa-prepare", daemon=True).start()
        self._refresh(force=True)

    def _preparing_says(self, text: str) -> bool:
        if self._preparing is not None:
            self._preparing = capitalized(text)
            self._refresh(force=True)
        return GLib.SOURCE_REMOVE

    def _prepared(self, ok: bool, enable_after: bool) -> bool:
        message = self._preparing or ""
        self._preparing = None
        if ok and enable_after:
            service.set_enabled(True)
            self._ensure_service()
        self._refresh(force=True)
        if not ok:
            self._window.toast(f"A ponte não ficou pronta. {message}")
        return GLib.SOURCE_REMOVE

    def _ask_forget(self) -> None:
        _confirm(self._window, "Esquecer o pareamento?",
                 "O PC sai da Alexa e ganha um código novo. Apague também o \"Som do PC\" no app Alexa, senão ele "
                 "fica lá como \"sem resposta\".", "forget", "Esquecer", self._forget_pairing)

    def _forget_pairing(self) -> None:
        service.forget()
        self._refresh(force=True)
        self._window.toast("Pareamento esquecido: o código novo aparece em instantes")

    def _show_commands(self) -> None:
        items = service.commands()
        seen = [c.to_dict() for c in items]
        if seen == self._commands_seen:
            return
        self._commands_seen = seen
        for row in self._command_rows:
            self._commands.remove(row)
        self._command_rows = []
        routines = dict(available_routines())
        for command in items:
            row = self._command_row(command, routines)
            self._commands.add(row)
            self._command_rows.append(row)

    def _command_row(self, command: Command, routines: dict[str, str]) -> Adw.ActionRow:
        row = Adw.ActionRow(title=GLib.markup_escape_text(command.name), subtitle_lines=2)
        target = ""
        if command.type == ROUTINE:
            target = routines.get(command.target, "rotina apagada no MyLinux")
        elif command.type == APP:
            target = app_name(command.target)
        phrase, effect = phrases(command)[0]
        row.set_subtitle(GLib.markup_escape_text(f"{describe(command, target)} · \"{phrase}\" {effect}"))
        row.add_prefix(Gtk.Image(icon_name=command.info.icon))
        if command.id != SOUND:
            row.add_suffix(_flat_button("user-trash-symbolic", "Tirar da Alexa", lambda c=command: self._ask_remove(c)))
        return row

    def _ask_remove(self, command: Command) -> None:
        _confirm(self._window, f"Tirar \"{command.name}\" da Alexa?",
                 "O PC deixa de responder a ele. No app Alexa o aparelho fica como \"sem resposta\" até você apagá-lo "
                 "lá (Dispositivos › o aparelho › engrenagem › lixeira).", "remove", "Tirar",
                 lambda: self._remove(command))

    def _remove(self, command: Command) -> None:
        service.remove(command.id)
        self._commands_seen = None
        self._show_commands()
        self._window.toast(f"{command.name} saiu da lista")

    def _added(self, command: Command) -> None:
        self._commands_seen = None
        self._show_commands()
        self._window.toast(f"{command.name} entra na Alexa em instantes (se não, \"Alexa, descobrir dispositivos\")")


class NewCommandDialog(Adw.Dialog):
    def __init__(self, window, on_added) -> None:
        super().__init__(title="Novo comando", content_width=560)
        from mylinux.routines import launch

        self._window = window
        self._on_added = on_added
        self._kinds = [t for t in ORDER if t != SOUND]
        self._routines = available_routines()
        self._apps = [(a.get_id(), a.get_name()) for a in launch.installed_apps() if a.get_id()]
        self._suggested_name = ""

        group = Adw.PreferencesGroup()
        self._kind = Adw.ComboRow(title="O que faz", model=Gtk.StringList.new([TYPES[t].label for t in self._kinds]))
        self._kind.connect("notify::selected", lambda *_: self._kind_changed())
        group.add(self._kind)
        self._routine = Adw.ComboRow(title="Rotina", model=Gtk.StringList.new([n for _i, n in self._routines]))
        self._routine.connect("notify::selected", lambda *_: self._suggest_name())
        group.add(self._routine)
        self._app = Adw.ComboRow(title="App", model=Gtk.StringList.new([n for _i, n in self._apps]),
                                 enable_search=True)
        self._app.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        self._app.connect("notify::selected", lambda *_: self._suggest_name())
        group.add(self._app)
        self._url = Adw.EntryRow(title="Endereço do site (youtube.com/@NASA)")
        group.add(self._url)
        self._text = Adw.EntryRow(title="O pedido, como no Pedir ao PC")
        group.add(self._text)
        self._name = Adw.EntryRow(title="Nome na Alexa (o que você fala)")
        self._name.connect("entry-activated", lambda *_: self._save())
        group.add(self._name)
        self._error = Gtk.Label(xalign=0, wrap=True, visible=False, margin_top=8)
        self._error.add_css_class("error")
        self._help = Gtk.Label(xalign=0, wrap=True, margin_top=8)
        self._help.add_css_class("dim-label")
        self.set_child(self._layout(group))
        self._kind_changed()

    def _layout(self, group: Adw.PreferencesGroup) -> Adw.ToolbarView:
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Cancelar")
        cancel.connect("clicked", lambda *_: self.close())
        header.pack_start(cancel)
        add = Gtk.Button(label="Adicionar")
        add.add_css_class("suggested-action")
        add.connect("clicked", lambda *_: self._save())
        header.pack_end(add)
        page = Adw.PreferencesPage()
        page.add(group)
        notes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=24, margin_end=24, margin_bottom=18)
        notes.append(self._help)
        notes.append(self._error)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.append(page)
        body.append(notes)
        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(body)
        return view

    def _chosen_kind(self) -> str:
        return self._kinds[self._kind.get_selected()]

    def _kind_changed(self) -> None:
        kind = self._chosen_kind()
        target = TYPES[kind].target
        self._routine.set_visible(target == ROUTINE)
        self._app.set_visible(target == APP)
        self._url.set_visible(target == URL)
        self._text.set_visible(target == TEXT)
        phrase, effect = phrases(Command("x", "Nome", kind, "x"))[0]
        one_tap = " Volta a desligado sozinho, para o próximo \"liga\"." if TYPES[kind].momentary else ""
        self._help.set_label(f"Na Alexa: \"{phrase.replace('Nome', '…')}\" {effect}." + one_tap)
        self._error.set_visible(False)
        if kind in SUGGESTED_NAMES:
            self._replace_name(SUGGESTED_NAMES[kind])
        else:
            self._suggest_name()

    def _suggest_name(self) -> None:
        kind = self._chosen_kind()
        if kind == ROUTINE and self._routines:
            self._replace_name(self._routines[self._routine.get_selected()][1])
        elif kind == APP and self._apps:
            self._replace_name(self._apps[self._app.get_selected()][1])

    def _replace_name(self, name: str) -> None:
        if self._name.get_text() in ("", self._suggested_name):
            self._name.set_text(name[:NAME_MAX])
            self._suggested_name = name[:NAME_MAX]

    def _target(self, kind: str) -> str:
        target = TYPES[kind].target
        if target == ROUTINE:
            return self._routines[self._routine.get_selected()][0] if self._routines else ""
        if target == APP:
            return self._apps[self._app.get_selected()][0] if self._apps else ""
        if target == URL:
            return self._url.get_text()
        if target == TEXT:
            return self._text.get_text()
        return ""

    def _save(self) -> None:
        kind = self._chosen_kind()
        try:
            command = service.add(self._name.get_text(), kind, self._target(kind))
        except ValueError as exc:
            self._error.set_label(str(exc))
            self._error.set_visible(True)
            return
        self.close()
        self._on_added(command)
