from __future__ import annotations

import json
import threading
from datetime import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

from mylinux import service
from mylinux.bar import claude, games, model
from mylinux.shell.banner import ExtensionBanner
from mylinux.widgets.model import geocode

DELAYED_SAVE_MS = 300


def _thousands(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f} M".replace(".", ",")
    if value >= 1_000:
        return f"{value / 1_000:.0f} mil"
    return str(value)


def _read_json(path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def games_now() -> str:
    data = _read_json(games.output_path())
    if data is None:
        return "O serviço do MyLinux lê a Steam depois que o módulo é ligado"
    if not data.get("steam"):
        return "A Steam não foi achada neste PC"
    if data.get("playing"):
        return f"Jogando {data['playing']['name']}"
    if data.get("downloading"):
        first = data["downloading"][0]
        fraction = first.get("fraction")
        return f"Baixando {first['name']}" + (f" ({round(fraction * 100)}%)" if fraction is not None else "")
    recent = data.get("recent") or []
    return f"Nada aberto · último: {recent[0]['name']}" if recent else "Nada aberto"


def claude_now() -> str:
    data = _read_json(claude.OUTPUT)
    if data is None:
        return "O serviço do MyLinux calcula depois que o módulo é ligado"
    if not data.get("reset"):
        return "Nenhuma janela aberta agora"
    reset = datetime.fromisoformat(data["reset"]).astimezone()
    return f"{_thousands(int(data.get('tokens', 0)))} tokens · zera às {reset:%H:%M}"


def _option_setter(module: dict, key: str, convert):
    def set_value(value: float) -> None:
        module["options"][key] = convert(value)

    return set_value


def _info(row: Adw.ExpanderRow, title: str, subtitle: str) -> None:
    row.add_row(Adw.ActionRow(title=title, subtitle=subtitle))


class BarPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Barra", tag="bar")
        self._window = window
        self._modules = model.load()
        self._pending: int | None = None

        self._banner = ExtensionBanner()
        self._page = Adw.PreferencesPage()
        self._group = Adw.PreferencesGroup(
            title="Módulos da barra superior",
            description="Ligue os que quiser. Na mesma posição, a ordem é a desta lista. "
            "O estilo da barra (cor, transparente, flutuante) fica em Tela.",
        )
        self._page.add(self._group)
        self._rows: list[Gtk.Widget] = []
        self._fill()

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.add_top_bar(self._banner.widget)
        content.set_content(self._page)
        self.set_child(content)

    def _save(self, delay: int = 0, sync_service: bool = False) -> None:
        if self._pending is not None:
            GLib.source_remove(self._pending)
            self._pending = None

        def write() -> bool:
            self._pending = None
            model.save(self._modules)
            self._banner.refresh()
            if sync_service:
                service.sync()
            return GLib.SOURCE_REMOVE

        if delay:
            self._pending = GLib.timeout_add(delay, write)
        else:
            write()

    def _fill(self) -> None:
        for row in self._rows:
            self._group.remove(row)
        self._rows = []
        for index, module in enumerate(self._modules):
            row = self._module_row(index, module)
            self._group.add(row)
            self._rows.append(row)

    def _position_row(self, module: dict) -> Gtk.Widget:
        boxes = list(model.BOXES)
        position = Adw.ComboRow(title="Posição", model=Gtk.StringList.new(list(model.BOXES.values())))
        position.set_selected(boxes.index(module["box"]) if module["box"] in boxes else 0)
        position.connect("notify::selected", lambda r, _p: self._set_box(module, boxes[r.get_selected()]))
        return position

    def _order_row(self, index: int) -> Gtk.Widget:
        order = Adw.ActionRow(title="Ordem na lista", subtitle="Na mesma posição, quem vem antes fica mais à esquerda")
        for step, icon_name, tip in ((-1, "go-up-symbolic", "Subir"), (1, "go-down-symbolic", "Descer")):
            button = Gtk.Button(icon_name=icon_name, valign=Gtk.Align.CENTER, tooltip_text=tip)
            button.add_css_class("flat")
            target = index + step
            button.set_sensitive(0 <= target < len(self._modules))
            button.connect("clicked", lambda *_a, i=index, t=target: self._move(i, t))
            order.add_suffix(button)
        return order

    def _module_row(self, index: int, module: dict) -> Adw.ExpanderRow:
        title, subtitle, icon = model.MODULES[module["type"]]
        row = Adw.ExpanderRow(title=title, subtitle=subtitle, show_enable_switch=True)
        row.add_prefix(Gtk.Image(icon_name=icon))
        row.set_enable_expansion(module["enabled"])
        row.connect("notify::enable-expansion", lambda r, _p: self._toggle(module, r.get_enable_expansion()))
        row.add_row(self._position_row(module))
        row.add_row(self._order_row(index))
        options = getattr(self, f"_options_{module['type']}", None)
        if options is not None:
            options(row, module)
        return row

    def _toggle(self, module: dict, enabled: bool) -> None:
        if module["enabled"] == enabled:
            return
        module["enabled"] = enabled
        self._save(sync_service=module["type"] in model.SERVICE_MODULES)

    def _move(self, index: int, target: int) -> None:
        if not 0 <= target < len(self._modules):
            return
        self._modules[index], self._modules[target] = self._modules[target], self._modules[index]
        self._save()
        GLib.idle_add(self._fill)

    def _set_box(self, module: dict, box: str) -> None:
        module["box"] = box
        self._save()

    def _switch(self, row: Adw.ExpanderRow, module: dict, key: str, title: str, subtitle: str = "") -> None:
        switch = Adw.SwitchRow(title=title, subtitle=subtitle, active=bool(module["options"].get(key)))

        def changed(r, _p) -> None:
            module["options"][key] = r.get_active()
            self._save()

        switch.connect("notify::active", changed)
        row.add_row(switch)

    def _spin(self, row: Adw.ExpanderRow, title: str, low: int, high: int, step: int, value: float, on_change,
              subtitle: str = "") -> None:
        spin = Adw.SpinRow.new_with_range(low, high, step)
        spin.set_title(title)
        if subtitle:
            spin.set_subtitle(subtitle)
        spin.set_value(value)

        def changed(r, _p) -> None:
            on_change(r.get_value())
            self._save(delay=DELAYED_SAVE_MS)

        spin.connect("notify::value", changed)
        row.add_row(spin)

    def _page_link(self, row: Adw.ExpanderRow, title: str, subtitle: str, tooltip: str, page: str) -> None:
        go = Gtk.Button(icon_name="go-next-symbolic", valign=Gtk.Align.CENTER, tooltip_text=tooltip)
        go.add_css_class("flat")
        go.connect("clicked", lambda *_: self._window.show_page(page))
        link = Adw.ActionRow(title=title, subtitle=subtitle)
        link.add_suffix(go)
        link.set_activatable_widget(go)
        row.add_row(link)

    def _options_media(self, row, module) -> None:
        self._switch(row, module, "lyricsInBar", "Letra na barra", "A linha que está sendo cantada no lugar do nome")
        self._switch(row, module, "lyrics", "Letra no menu", "Da lrclib.net, quando a música tem")
        self._spin(row, "Largura máxima (letras)", 10, 60, 2, float(module["options"].get("maxWidth", 20)),
                   _option_setter(module, "maxWidth", int))

    def _options_resources(self, row, module) -> None:
        self._switch(row, module, "cpu", "Processador")
        self._switch(row, module, "ram", "Memória")
        self._switch(row, module, "temp", "Temperatura do processador")

    def _options_weather(self, row, module) -> None:
        place = Adw.ActionRow(title="Cidade", subtitle=module["options"].get("city") or "nenhuma")
        row.add_row(place)
        search = Adw.EntryRow(title="Procurar cidade", show_apply_button=True)
        search.connect("apply", lambda r: self._geocode(module, r.get_text(), place))
        row.add_row(search)

    def _geocode(self, module: dict, name: str, place: Adw.ActionRow) -> None:
        name = name.strip()
        if not name:
            return
        place.set_subtitle("procurando…")

        def work() -> None:
            try:
                places, error = geocode(name), None
            except Exception as exc:
                places, error = [], exc
            GLib.idle_add(done, places, error)

        def done(places, error) -> bool:
            if error is not None or not places:
                place.set_subtitle("não achei essa cidade" if error is None else f"sem conexão: {error}")
                return GLib.SOURCE_REMOVE
            first = places[0]
            module["options"].update(city=first["city"], lat=first["lat"], lon=first["lon"])
            place.set_subtitle(first["label"])
            self._save()
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()

    def _options_netspeed(self, row, module) -> None:
        _info(row, "Soma todas as conexões", "Menos as internas (lo, docker, veth)")

    def _options_caffeine(self, row, module) -> None:
        _info(row, "Como usar", "Clique na xícara: cheia, a tela não apaga e o PC não suspende; vazia, volta ao normal")

    def _options_claude(self, row, module) -> None:
        self._spin(row, "Limite da janela (mil tokens)", 0, 500_000, 1_000, module["options"].get("limit", 0) / 1000,
                   _option_setter(module, "limit", lambda value: int(value) * 1000),
                   "Com limite, a barra mostra a porcentagem; 0 mostra só o total")
        _info(row, "Agora", claude_now())

    def _options_downloads(self, row, module) -> None:
        _info(row, "Como funciona", "Mostra quantos estão baixando e a velocidade somada, só enquanto algo baixa. "
              "Um clique abre a página Downloads. O serviço do MyLinux lê as fontes de download a cada 2 s")
        self._page_link(row, "Página Downloads", "A lista completa: baixando, na fila e terminados",
                        "Abrir Downloads", "downloads")

    def _options_games(self, row, module) -> None:
        self._switch(row, module, "always", "Mostrar sempre",
                     "Desligado, o controle só aparece na barra com um jogo aberto ou baixando")
        _info(row, "Como funciona", "Na barra: o jogo aberto e há quanto tempo, ou o download com a porcentagem. "
              "No menu: os jogos recentes (um clique joga). Tudo lido da Steam deste PC")
        _info(row, "Agora", games_now())

    def _options_smarthome(self, row, module) -> None:
        self._switch(row, module, "summary", "Resumo na barra",
                     "A temperatura do ar ligado e quantas luzes estão acesas, ao lado da casinha")
        _info(row, "Como funciona", "No menu: as luzes e tomadas com chave (e brilho), o ar com chave, temperatura e "
              "modos. O serviço do MyLinux usa os dispositivos da página Casa")
        self._page_link(row, "Página Casa", "Adicionar dispositivos e ver tudo com cor e branco", "Abrir a Casa",
                        "smarthome")

    def _options_phone(self, row, module) -> None:
        _info(row, "Como funciona", "Na barra: a bateria do celular ligado no cabo USB. No menu: volume, música, "
              "brilho, não perturbe, Wi-Fi, Bluetooth, apagar e acender a tela e abrir o espelho. O serviço do MyLinux "
              "fala com o celular pelo adb (só o do cabo)")

    def _options_today(self, row, module) -> None:
        _info(row, "Como funciona", "Na barra: quantas coisas as sessões do Claude deixaram para você fazer. No menu: "
              "a lista, com feito e dispensar. O serviço do MyLinux lê as conversas das pastas escolhidas na página "
              "Hoje e usa a IA só se o Ollama já estiver no ar")
        self._page_link(row, "Página Hoje", "A lista completa, por projeto", "Abrir o Hoje", "today")
