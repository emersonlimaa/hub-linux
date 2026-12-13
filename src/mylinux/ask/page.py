from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from mylinux.ask import local_ai, voice  # noqa: E402
from mylinux.ask.launcher import shared  # noqa: E402
from mylinux.ask.local_ai import CLAUDE, LOCAL, LOCAL_AND_CLAUDE  # noqa: E402
from mylinux.ask.store import FAILED, NOTHING, OPENED, PC, PHONE, THINKING, Request, RequestError  # noqa: E402
from mylinux.ask.wake import DEFAULT_NAME  # noqa: E402
from mylinux.transfer.page import when  # noqa: E402

ICONS = {
    THINKING: "content-loading-symbolic",
    OPENED: "object-select-symbolic",
    NOTHING: "dialog-question-symbolic",
    FAILED: "dialog-warning-symbolic",
}
WHO = {LOCAL: "IA do PC", CLAUDE: "Claude", LOCAL_AND_CLAUDE: "IA do PC e Claude"}
WHISPER = (("turbo", "Preciso (large-v3-turbo)"), ("small", "Leve (small, no processador)"))
HISTORY_SIZE = 15
TICK_MS = 500


def capitalized(text: str) -> str:
    return text[:1].upper() + text[1:]


def status_line(item: Request) -> str:
    origin = "Celular" if item.source == PHONE else "Este PC"
    if item.voice:
        origin += ", por voz"
    if item.state == THINKING:
        state = "Pensando…" if item.agent else "Abrindo…"
    else:
        state = item.reply or ", ".join(item.opened)
    who = f" · {WHO[item.ai]}" if item.ai in WHO else ""
    return f"{origin} · {when(item.created)}{who} · {state}"


def ai_subtitle(settings: local_ai.Settings) -> str:
    if not settings.on:
        return "Desligada: o Claude entende os pedidos, e só abre apps e sites."
    return ("Roda no Ollama: som, volume, música, rotinas, apps, sites, Casa, bloquear e suspender. "
            "O primeiro pedido depois de um tempo parado carrega o modelo (alguns segundos).")


def voice_description(name: str) -> str:
    return (f"Ligada, o PC ouve o microfone e lê o que você fala na hora. Vira pedido o que começa com \"{name}\": "
            f"\"{name}, volume em 30\", \"{name}, começa o modo gamer\". \"{name}\" sozinho espera o pedido; "
            f"\"{name}, para de ouvir\" desliga. O Whisper roda aqui: o áudio não sai do PC. No celular, toque no "
            "microfone do cartão.")


def whisper_subtitle(info: dict) -> str:
    if info.get("device") == voice.GPU:
        return "Na placa de vídeo: responde em menos de meio segundo."
    if info.get("device") == voice.CPU:
        return ("No processador: o preciso leva uns 3 s por frase." if info["model"] == "turbo"
                else "No processador: rápido, mas erra mais palavras.")
    return "O preciso roda na placa de vídeo (ou no processador, mais devagar, se ela não der)."


def _heard_line(info: dict, name: str) -> str:
    if not info["heard"]:
        return ""
    verdict = " (virou pedido)" if info["request"] else f" (sem \"{name}\" no começo, não é pedido)"
    return f"Ouvi: \"{info['heard']}\"" + verdict


def voice_text(info: dict, preparing: str | None = None) -> tuple[str, str, bool]:
    if preparing is not None:
        return "Preparando a voz do PC", preparing, True
    if not info["prepared"]:
        return ("A voz do PC não está preparada",
                "Instala o Whisper que roda aqui (o modelo já baixado é usado; uns minutos na primeira vez).", False)
    name = info.get("name") or DEFAULT_NAME
    heard = _heard_line(info, name)
    if not info["on"]:
        return "Escuta desligada", heard or "Ligue para falar com o PC.", False
    if info["error"]:
        return "Não está ouvindo", info["error"], False
    if info["loading"]:
        return "Carregando o Whisper…", "Leva uns segundos.", True
    if info["speaking"]:
        return "Ouvindo…", info["partial"] or "…", False
    if info["waiting"]:
        return "Pode falar o pedido", f"Ouvi \"{name}\": a próxima frase vira pedido.", False
    if info["listening"]:
        return f"Ouvindo. Diga \"{name}\" e o pedido", heard or "Nada ouvido ainda.", False
    return "Começando a escuta…", "", True


def voice_icon(info: dict) -> str:
    if info["error"] and info["on"]:
        return "dialog-warning-symbolic"
    if info["speaking"]:
        return "microphone-sensitivity-high-symbolic"
    if info["listening"]:
        return "audio-input-microphone-symbolic"
    return "microphone-disabled-symbolic"


def models_note(url: str, installed=local_ai.ollama_installed, startable=local_ai.user_unit_exists) -> str:
    if not local_ai.is_local(url):
        return f"O Ollama em {url} não respondeu."
    if not installed():
        return "O Ollama não está instalado neste PC: sem ele, a IA do PC não entende os pedidos (veja ollama.com)."
    if startable():
        return "O Ollama está parado: liga sozinho no primeiro pedido."
    return "O Ollama está parado: ligue com sudo systemctl start ollama (ou ollama serve num terminal)."


class AiSection:
    def __init__(self, window) -> None:
        self._window = window
        self._models: list[str] = []
        self._syncing = False
        self.group = Adw.PreferencesGroup(title="IA do PC")
        self.switch = Adw.SwitchRow(title="A IA do PC entende os pedidos", subtitle_lines=3)
        self.switch.connect("notify::active", self._toggled)
        self.group.add(self.switch)
        self.model_list = Gtk.StringList()
        self.model_row = Adw.ComboRow(title="Modelo", model=self.model_list)
        self.model_row.connect("notify::selected", self._model_chosen)
        self.group.add(self.model_row)
        self.url_row = Adw.EntryRow(title="Endereço do Ollama", show_apply_button=True)
        self.url_row.connect("apply", self._url_applied)
        self.group.add(self.url_row)
        self.search_switch = Adw.SwitchRow(
            title="Pesquisar na internet pelo Claude", subtitle_lines=3,
            subtitle="Só o que precisa achar um canal ou página (\"a live da NASA no YouTube\"). Desligada, nada sai do PC.")
        self.search_switch.connect("notify::active", self._search_toggled)
        self.group.add(self.search_switch)
        self.refresh()
        self.load_models()

    def refresh(self) -> None:
        settings = local_ai.Settings.load()
        self._syncing = True
        self.switch.set_active(settings.on)
        self.switch.set_subtitle(GLib.markup_escape_text(ai_subtitle(settings)))
        self.search_switch.set_active(settings.search)
        if self.url_row.get_text() != settings.url:
            self.url_row.set_text(settings.url)
        names = self._models if settings.model in self._models else [settings.model, *self._models]
        if [self.model_list.get_string(i) for i in range(self.model_list.get_n_items())] != names:
            self.model_list.splice(0, self.model_list.get_n_items(), names)
        self.model_row.set_selected(names.index(settings.model))
        for row in (self.model_row, self.url_row, self.search_switch):
            row.set_sensitive(settings.on)
        self._syncing = False

    def load_models(self) -> None:
        threading.Thread(target=self._load_models, name="mylinux-ai-models", daemon=True).start()

    def _load_models(self) -> None:
        try:
            names = local_ai.models(caller=lambda path, body=None, timeout=5: local_ai.call(
                path, body, timeout, start=lambda: False))
        except Exception:
            names = []
        note = "" if names else models_note(local_ai.Settings.load().url)
        GLib.idle_add(self._models_loaded, names, note)

    def _models_loaded(self, names: list[str], note: str) -> bool:
        self._models = names
        self.refresh()
        self.model_row.set_subtitle(note)
        return GLib.SOURCE_REMOVE

    def _toggled(self, row, _param) -> None:
        if not self._syncing:
            local_ai.update(on=row.get_active())
            self.refresh()

    def _search_toggled(self, row, _param) -> None:
        if not self._syncing:
            local_ai.update(search=row.get_active())

    def _model_chosen(self, row, _param) -> None:
        if self._syncing:
            return
        chosen = self.model_list.get_string(row.get_selected())
        if chosen:
            local_ai.update(model=chosen)

    def _url_applied(self, row) -> None:
        try:
            settings = local_ai.update(url=row.get_text())
        except ValueError as exc:
            self._window.toast(capitalized(str(exc)))
            row.set_text(local_ai.Settings.load().url)
            return
        row.set_text(settings.url)
        self.load_models()


class VoiceSection:
    def __init__(self, window) -> None:
        self._window = window
        self._name = ""
        self._seen: tuple | None = None
        self._syncing = False
        self.preparing: str | None = None
        self.group = Adw.PreferencesGroup(title="Voz", description=voice_description(DEFAULT_NAME))
        self.switch = Adw.SwitchRow(title="Ouvir o microfone do PC")
        self.switch.connect("notify::active", self._toggled)
        self.group.add(self.switch)
        self.row = Adw.ActionRow(title_lines=2, subtitle_lines=4)
        self.icon = Gtk.Image(icon_name="audio-input-microphone-symbolic")
        self.spinner = Adw.Spinner(valign=Gtk.Align.CENTER, visible=False)
        self.row.add_prefix(self.icon)
        self.row.add_prefix(self.spinner)
        self.prepare_button = Gtk.Button(label="Preparar", valign=Gtk.Align.CENTER, visible=False)
        self.prepare_button.add_css_class("suggested-action")
        self.prepare_button.connect("clicked", lambda *_: self.prepare())
        self.row.add_suffix(self.prepare_button)
        self.group.add(self.row)
        self.name_row = Adw.EntryRow(title="Nome da chamada", show_apply_button=True)
        self.name_row.connect("apply", self._name_applied)
        self.group.add(self.name_row)
        self.whisper_row = Adw.ComboRow(title="Reconhecimento",
                                        model=Gtk.StringList.new([label for _key, label in WHISPER]))
        self.whisper_row.connect("notify::selected", self._whisper_chosen)
        self.group.add(self.whisper_row)
        self.refresh()

    def refresh(self, force: bool = False) -> None:
        info = voice.summary()
        seen = (tuple(sorted(info.items())), self.preparing)
        if seen == self._seen and not force:
            return
        self._seen = seen
        self._sync_controls(info)
        title, subtitle, busy = voice_text(info, self.preparing)
        self.row.set_title(GLib.markup_escape_text(title))
        self.row.set_subtitle(GLib.markup_escape_text(subtitle))
        self.spinner.set_visible(busy)
        self.icon.set_visible(not busy)
        self.icon.set_from_icon_name(voice_icon(info))
        self.prepare_button.set_visible(not info["prepared"])
        self.prepare_button.set_sensitive(self.preparing is None)

    def _sync_controls(self, info: dict) -> None:
        self._syncing = True
        self.switch.set_active(info["on"])
        keys = [key for key, _label in WHISPER]
        if info["model"] in keys:
            self.whisper_row.set_selected(keys.index(info["model"]))
        self.whisper_row.set_subtitle(GLib.markup_escape_text(whisper_subtitle(info)))
        if info["name"] != self._name:
            self._name = info["name"]
            self.name_row.set_text(info["name"])
            self.group.set_description(voice_description(info["name"]))
        self._syncing = False
        self.switch.set_sensitive(info["prepared"] or info["on"])

    def _toggled(self, row, _param) -> None:
        if self._syncing:
            return
        if row.get_active() and not voice.ready():
            self._window.toast("Prepare a voz primeiro")
            self._syncing = True
            row.set_active(False)
            self._syncing = False
            return
        voice.set_enabled(row.get_active())
        self.refresh(force=True)

    def _name_applied(self, row) -> None:
        try:
            voice.update(name=row.get_text())
        except ValueError as exc:
            self._window.toast(capitalized(str(exc)))
            row.set_text(self._name)
            return
        self.refresh(force=True)
        self._window.toast(f"Agora a chamada é \"{self._name}\"")

    def _whisper_chosen(self, row, _param) -> None:
        if self._syncing:
            return
        voice.update(model=WHISPER[row.get_selected()][0])
        self.refresh(force=True)

    def prepare(self) -> None:
        if self.preparing is not None:
            return
        self.preparing = "Começando…"

        def say(text: str) -> None:
            GLib.idle_add(self._preparing_says, text)

        def run() -> None:
            ok = voice.prepare(say)
            GLib.idle_add(self._prepared, ok)

        threading.Thread(target=run, name="mylinux-voice-prepare", daemon=True).start()
        self.refresh()

    def _preparing_says(self, text: str) -> bool:
        if self.preparing is not None:
            self.preparing = capitalized(text)
            self.refresh()
        return GLib.SOURCE_REMOVE

    def _prepared(self, ok: bool) -> bool:
        message = self.preparing or ""
        self.preparing = None
        self.refresh(force=True)
        self._window.toast("Voz do PC pronta: ligue a escuta" if ok else f"A voz não ficou pronta. {message}")
        return GLib.SOURCE_REMOVE


class HistorySection:
    def __init__(self, requests, send) -> None:
        self._requests = requests
        self._send = send
        self._seen: list[tuple] | None = None
        self.rows: list[Gtk.Widget] = []
        self.group = Adw.PreferencesGroup(title="Pedidos")
        clear = Gtk.Button(label="Limpar", valign=Gtk.Align.CENTER)
        clear.add_css_class("flat")
        clear.connect("clicked", lambda *_: self.clear())
        self.group.set_header_suffix(clear)

    def refresh(self) -> None:
        items = self._requests.store.items(HISTORY_SIZE)
        seen = [(i.id, i.state, i.agent, i.reply) for i in items]
        if seen == self._seen:
            return
        self._seen = seen
        for row in self.rows:
            self.group.remove(row)
        self.rows = []
        if not items:
            self._add(Adw.ActionRow(title="Nenhum pedido ainda",
                                    subtitle="O que você ou o celular pedirem aparece aqui."))
            return
        for item in items:
            self._add(self._row(item))

    def _row(self, item: Request) -> Adw.ActionRow:
        row = Adw.ActionRow(title=GLib.markup_escape_text(item.text),
                            subtitle=GLib.markup_escape_text(status_line(item)), title_lines=2, subtitle_lines=3)
        if item.state == THINKING:
            row.add_prefix(Adw.Spinner(valign=Gtk.Align.CENTER))
        else:
            row.add_prefix(Gtk.Image(icon_name=ICONS.get(item.state, "dialog-information-symbolic")))
        again = Gtk.Button(icon_name="view-refresh-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Pedir de novo")
        again.add_css_class("flat")
        again.connect("clicked", lambda *_a, t=item.text: self._send(t))
        row.add_suffix(again)
        return row

    def _add(self, row: Gtk.Widget) -> None:
        self.group.add(row)
        self.rows.append(row)

    def clear(self) -> None:
        self._requests.store.clear()
        self.refresh()


class AskPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Pedir ao PC", tag="ask")
        self._window = window
        self._requests = shared()
        page = Adw.PreferencesPage()
        page.add(self._ask_group())
        self.ai = AiSection(window)
        page.add(self.ai.group)
        self.voice = VoiceSection(window)
        page.add(self.voice.group)
        self.history = HistorySection(self._requests, self.send)
        page.add(self.history.group)
        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.set_content(page)
        self.set_child(content)
        self.history.refresh()
        self._timer = GLib.timeout_add(TICK_MS, self._tick)
        self.connect("destroy", lambda *_: GLib.source_remove(self._timer))

    def _ask_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            description="Escreva o que quer, do jeito que falaria: \"muta o PC\", \"volume em 30\", \"começa o "
            "modo gamer\", \"abre o Steam e pausa a música\", \"apaga a luz da sala\". Endereço e nome de app "
            "abrem na hora; o resto a IA do PC entende e o MyLinux faz. No celular, o app MyLinux tem o mesmo "
            "campo no Início."
        )
        self.entry = Adw.EntryRow(title="O que fazer no PC?")
        self.entry.connect("entry-activated", lambda *_: self.send())
        send = Gtk.Button(icon_name="go-next-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Pedir")
        send.add_css_class("flat")
        send.connect("clicked", lambda *_: self.send())
        self.entry.add_suffix(send)
        group.add(self.entry)
        return group

    def _tick(self) -> bool:
        self.history.refresh()
        self.voice.refresh()
        return GLib.SOURCE_CONTINUE

    def send(self, text: str | None = None) -> None:
        text = self.entry.get_text() if text is None else text
        try:
            self._requests.ask(text, PC)
        except RequestError as exc:
            self._window.toast(str(exc).capitalize())
            return
        self.entry.set_text("")
        self.history.refresh()
