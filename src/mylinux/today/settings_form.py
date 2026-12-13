from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

from mylinux.ask.local_ai import ollama_installed
from mylinux.today import availability
from mylinux.today.ollama import Ollama, OllamaUnavailable, is_local
from mylinux.today.settings import TodaySettings

URL_SCHEMES = ("http://", "https://")


def model_installed(model: str, installed: list[str]) -> bool:
    return model in installed or f"{model}:latest" in installed


def connection_report(url: str, model: str, client=Ollama, ollama_here=ollama_installed) -> str:
    try:
        installed = client(url).models()
    except OllamaUnavailable:
        if is_local(url) and not ollama_here():
            return f"O Ollama não está instalado neste PC (veja ollama.com). Depois baixe o modelo: ollama pull {model}"
        return f"Sem resposta do Ollama em {url}."
    if model_installed(model, installed):
        return f"O Ollama respondeu e tem o modelo {model}."
    return f"O Ollama respondeu, mas não tem o modelo {model}. Baixe com: ollama pull {model}"


class SettingsForm(Gtk.Box):
    def __init__(self, toast: Callable[[str], None], on_change: Callable[[], None], path: Path | None = None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        self._toast = toast
        self._on_change = on_change
        self._path = path
        self.settings = TodaySettings.load(path)
        self.append(self._folders_group())
        self.append(self._ai_group())
        self.append(self._hidden_group())
        self._show_folders()

    def _folders_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Pastas dos projetos",
            description="O Hoje lê as conversas do Claude Code abertas nestas pastas e conta os commits sem push.",
        )
        add = Gtk.Button(icon_name="list-add-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Adicionar pasta")
        add.add_css_class("flat")
        add.connect("clicked", lambda *_: self._choose_folder())
        group.set_header_suffix(add)
        self.folder_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.folder_list.add_css_class("boxed-list")
        empty = Gtk.Label(label="Nenhuma pasta escolhida", margin_top=14, margin_bottom=14)
        empty.add_css_class("dim-label")
        self.folder_list.set_placeholder(empty)
        group.add(self.folder_list)
        return group

    def _ai_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="IA local (Ollama)",
            description="Lê as conversas e monta a lista. Pode ser este computador ou outro da rede.",
        )
        self.url_row = Adw.EntryRow(title="Endereço do Ollama", text=self.settings.ollama_url, show_apply_button=True)
        self.url_row.connect("apply", lambda *_: self.apply_url())
        self.model_row = Adw.EntryRow(title="Modelo", text=self.settings.model, show_apply_button=True)
        self.model_row.connect("apply", lambda *_: self.apply_model())
        self.test_row = Adw.ActionRow(title="Conexão", subtitle="Confira se o Ollama responde e tem o modelo",
                                      subtitle_lines=3)
        test = Gtk.Button(label="Testar", valign=Gtk.Align.CENTER)
        test.connect("clicked", lambda *_: self._test())
        self.test_row.add_suffix(test)
        for row in (self.url_row, self.model_row, self.test_row):
            group.add(row)
        return group

    def _hidden_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Esconder",
            description="O que citar estas palavras não entra na lista, na barra nem no celular.",
        )
        self.hidden_row = Adw.EntryRow(title="Palavras, separadas por vírgula", text=", ".join(self.settings.hidden),
                                       show_apply_button=True)
        self.hidden_row.connect("apply", lambda *_: self.apply_hidden())
        group.add(self.hidden_row)
        return group

    def _save(self) -> None:
        self.settings.save(self._path)

    def _show_folders(self) -> None:
        self.folder_list.remove_all()
        for folder in self.settings.folders:
            row = Adw.ActionRow(title=GLib.markup_escape_text(Path(folder).name or folder),
                                subtitle=GLib.markup_escape_text(folder))
            remove = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Tirar da lista")
            remove.add_css_class("flat")
            remove.connect("clicked", lambda _button, chosen=folder: self.remove_folder(chosen))
            row.add_suffix(remove)
            self.folder_list.append(row)

    def _choose_folder(self) -> None:
        dialog = Gtk.FileDialog(title="Pasta do projeto")

        def chosen(source, result) -> None:
            try:
                folder = source.select_folder_finish(result)
            except GLib.Error:
                return
            if folder is not None and folder.get_path():
                self.add_folder(folder.get_path())

        dialog.select_folder(self.get_root(), None, chosen)

    def add_folder(self, folder: str) -> None:
        folder = str(Path(folder).expanduser())
        if folder in self.settings.folders:
            self._toast("Essa pasta já está na lista")
            return
        self.settings.folders.append(folder)
        self._save()
        self._show_folders()
        self._toast("Pasta adicionada. Clique em Ler as conversas agora para ver as tarefas.")
        self._on_change()

    def remove_folder(self, folder: str) -> None:
        if folder not in self.settings.folders:
            return
        self.settings.folders.remove(folder)
        self._save()
        self._show_folders()
        self._on_change()

    def apply_url(self) -> None:
        url = self.url_row.get_text().strip().rstrip("/")
        if not url.startswith(URL_SCHEMES):
            self._toast("O endereço começa com http:// ou https://")
            return
        self.settings.ollama_url = url
        self._save()
        self._toast("Endereço do Ollama salvo")
        self._on_change()

    def apply_model(self) -> None:
        model = self.model_row.get_text().strip()
        if not model:
            self._toast("Escreva o nome do modelo")
            return
        self.settings.model = model
        self._save()
        self._toast("Modelo salvo")

    def apply_hidden(self) -> None:
        self.settings.hidden = [word.strip() for word in self.hidden_row.get_text().split(",") if word.strip()]
        self._save()
        self._toast("Palavras salvas")
        self._on_change()

    def _test(self) -> None:
        url, model = self.url_row.get_text().strip().rstrip("/"), self.model_row.get_text().strip()
        self.test_row.set_subtitle("Testando…")

        def work() -> None:
            report = connection_report(url, model)
            availability.checker.check(url)
            GLib.idle_add(self._tested, report)

        threading.Thread(target=work, name="today-test", daemon=True).start()

    def _tested(self, report: str) -> bool:
        self.test_row.set_subtitle(GLib.markup_escape_text(report))
        self._on_change()
        return False
