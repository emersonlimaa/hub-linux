from __future__ import annotations

import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from mylinux.design import data, sizes  # noqa: E402
from mylinux.design.components import Block, Icon, ListRow, box, button, children, dot, label, tag  # noqa: E402
from mylinux.design.dashboard import open_server, run_in_background  # noqa: E402
from mylinux.home import readings  # noqa: E402
from mylinux.home.card import Card  # noqa: E402
from mylinux.home.music_card import MusicCard  # noqa: E402
from mylinux.home.pc_card import PcCard, allowed_power_actions  # noqa: E402
from mylinux.home.smarthome_cards import SmarthomeCards  # noqa: E402
from mylinux.monitor.resources.core import sysinfo  # noqa: E402
from mylinux.monitor.resources.util import fmt_bytes  # noqa: E402
from mylinux.today import availability  # noqa: E402

FAST_MS = 2000
SLOW_S = 5
SERVERS_S = 10
MAX_SCENES = 4
MAX_TODAY = 3
MAX_PIPS = 32
NAMES = {"alert": "Precisa de você", "ask": "Barra de pedir", "pc": "PC", "music": "Tocando no PC", "ac": "Ar",
         "smarthome": "Casa", "servers": "Servidores", "scenes": "Cenas", "today": "Para hoje",
         "downloading": "Baixando"}
TASK_TYPES = {"reply": ("Responder", "warning"), "awaiting": ("Esperando", ""), "task": ("Tarefa", "")}
SCENES_INFO = ("Uma cena (rotina) abre os apps, põe as janelas no lugar e acerta as luzes e o ar. "
               "Ao parar, devolve a casa como estava.")


class HomePage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Início", tag="home")
        self._window = window
        self.sizes = sizes.CardSizes()
        self.editing = False
        self.narrow = False
        self.on_editing_changed = None
        self._timer = 0
        self._slow_at = 0.0
        self._servers_at = 0.0
        self._reading = False
        self._downloads_reader = None
        self._layout: list[tuple[str, int, int, int]] = []
        self._scenes_seen = None
        self._today_seen = None
        self.today_problem = ""
        self._stopped: data.Server | None = None

        self.cards: dict[str, Card] = {}
        self.visible: dict[str, bool] = {}
        self.servers = data.Servers()
        self.scenes: list[data.Scene] = []
        self.today: tuple[list[dict], int] = ([], 0)
        self.downloading: data.Downloading | None = None
        self.music: data.Music | None = None

        self.grid = Gtk.Grid(column_homogeneous=True, column_spacing=16, row_spacing=16)
        body = box(True, 0, "ml-content")
        body.append(self.grid)
        clamp = Adw.Clamp(maximum_size=100_000, tightening_threshold=100_000, child=body)
        viewport = Gtk.Viewport(child=clamp, vscroll_policy=Gtk.ScrollablePolicy.NATURAL)
        self.scroller = Gtk.ScrolledWindow(child=viewport, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.set_child(self.scroller)

        self._build_cards()
        self.rearrange()
        self.connect("map", lambda *_: self._start())
        self.connect("unmap", lambda *_: self._stop())

    def add_card(self, card_id: str, block: Block, content: Gtk.Widget, name: str | None = None) -> Card:
        card = Card(self.sizes, card_id, block, content, name or NAMES.get(sizes.card_type(card_id), card_id),
                    self.set_size)
        self.cards[card_id] = card
        return card

    def _build_cards(self) -> None:
        go = self._window.show_page
        self._alert_card()
        self._ask_card()
        self.pc = PcCard(self._window)
        self.add_card("pc", Block("PC", "pc", on_tap=lambda: go("monitor")), self.pc.content)
        self.music_card = MusicCard(self.read_in_background)
        self.add_card("music", Block("Tocando no PC", "sound", classes=("ml-music",)), self.music_card.content)
        self.smarthome = SmarthomeCards(self, self._window)
        self._servers_card(go)
        self.scenes_grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, column_spacing=10,
                                       row_spacing=10, min_children_per_line=1, max_children_per_line=MAX_SCENES)
        self.add_card("scenes", Block("Cenas", "bolt", action=("Todas", lambda: go("routines")), explains=SCENES_INFO),
                      self.scenes_grid)
        self.today_list = box(True, 0, "ml-list")
        self.add_card("today", Block("Para hoje", "calendar", action=("Ver tudo", lambda: go("today"))),
                      self.today_list)
        self._downloading_card(go)
        self.visible = {"alert": False, "ask": True, "pc": True, "music": True, "ac": False, "smarthome": False,
                        "servers": True, "scenes": True, "today": True, "downloading": False}

    def _alert_card(self) -> None:
        content = box(True, 10)
        heading = box(False, 8)
        heading.append(dot("danger"))
        heading.append(label("Precisa de você", "ml-focus-label"))
        content.append(heading)
        self.alert_title = label("", "ml-focus-title", lines=2, wrap=True)
        content.append(self.alert_title)
        self.alert_body = label("", "ml-focus-supporting", lines=2, wrap=True)
        content.append(self.alert_body)
        buttons = box(False, 10, margin_top=4)
        buttons.append(button("Ver o servidor", None, "ml-button", "primary", on_click=self._open_stopped))
        content.append(buttons)
        self.add_card("alert", Block(classes=("ml-focus", "danger")), content)

    def _ask_card(self) -> None:
        field = Gtk.Button(css_classes=["ml-command"], hexpand=True)
        inner = box(False, 12)
        inner.append(Icon("search", 20, css_classes=["ml-icon", "ml-dim"]))
        inner.append(label("Peça ao PC ou à casa…", hexpand=True))
        inner.append(button(None, "mic", "ml-icon-button", on_click=lambda: self._window.ask_panel.listen(),
                            hint="Ouvir o microfone do PC"))
        field.set_child(inner)
        field.connect("clicked", lambda *_: self._window.open_ask())
        self.add_card("ask", Block(classes=("plain",)), field)

    def _servers_card(self, go) -> None:
        content = box(True, 12)
        count = box(False, 0)
        self.servers_running = Gtk.Label(label="—", css_classes=["ml-big-number", "ml-num"])
        count.append(self.servers_running)
        self.servers_total = Gtk.Label(label="", css_classes=["ml-big-number-total"], valign=Gtk.Align.END, margin_bottom=4)
        count.append(self.servers_total)
        content.append(count)
        self.server_pips = Adw.WrapBox(child_spacing=6, line_spacing=6)
        content.append(self.server_pips)
        self.add_card("servers", Block("Servidores", "server", on_tap=lambda: go("servers")), content)

    def _downloading_card(self, go) -> None:
        content = box(True, 8)
        self.downloading_name = label("", "ml-row-name")
        self.downloading_sub = label("", "ml-row-subtitle")
        content.append(self.downloading_name)
        content.append(self.downloading_sub)
        self.downloading_bar = Gtk.LevelBar(min_value=0, max_value=1, css_classes=["ml-meter"], valign=Gtk.Align.END,
                                            vexpand=True)
        for offset in ("low", "high", "full"):
            self.downloading_bar.remove_offset_value(offset)
        content.append(self.downloading_bar)
        self.add_card("downloading", Block("Baixando", "download", on_tap=lambda: go("downloads")), content)

    def order(self) -> list[str]:
        lights = [i for i in self.smarthome.light_card_ids() if self.visible.get(i)]
        base = ["alert", "ask", "pc", "music", "ac", *lights, "smarthome", "servers", "scenes", "today", "downloading"]
        return [i for i in base if self.visible.get(i)]

    def rearrange(self, force: bool = False) -> None:
        ids = self.order()
        widths = [sizes.in_window(self.sizes.columns(i), self.narrow) for i in ids]
        layout = [(i, c, r, w) for i, (c, r), w in zip(ids, sizes.positions(widths), widths)]
        if layout == self._layout and not force:
            return
        self._layout = layout
        for child in list(children(self.grid)):
            self.grid.remove(child)
        for card_id, column, row, width in layout:
            self.grid.attach(self.cards[card_id].root, column, row, width, 1)

    def set_narrow(self, narrow: bool) -> None:
        if narrow != self.narrow:
            self.narrow = narrow
            self.rearrange()

    def _editing_changed(self) -> None:
        if self.on_editing_changed:
            self.on_editing_changed(self.editing)

    def set_editing(self, editing: bool) -> None:
        self.editing = editing
        if editing:
            self.grid.add_css_class("ml-editing")
        else:
            self.grid.remove_css_class("ml-editing")
        for card in self.cards.values():
            card.refresh_selection(self.sizes)
            card.set_editing(editing)
        self._editing_changed()

    def set_size(self, card_id: str, size: str) -> None:
        self.sizes.set_size(card_id, size)
        self.cards[card_id].refresh_selection(self.sizes)
        self.rearrange()
        self._editing_changed()

    def reset_sizes(self) -> None:
        self.sizes.reset()
        for card in self.cards.values():
            card.refresh_selection(self.sizes)
        self.rearrange()
        self._editing_changed()
        self._window.toast("Os cartões voltaram ao tamanho padrão")

    def _start(self) -> None:
        self.pc.refresh_fast()
        self._slow_at = 0.0
        self._servers_at = 0.0
        self.read_in_background()
        if not self._timer:
            self._timer = GLib.timeout_add(FAST_MS, self._tick)

    def _stop(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _tick(self) -> bool:
        self.pc.refresh_fast()
        self.read_in_background()
        return True

    def refresh(self) -> None:
        self._slow_at = 0.0
        self._servers_at = 0.0
        self.read_in_background()

    def read_in_background(self) -> None:
        if self._reading:
            return
        self._reading = True
        slow = time.monotonic() - self._slow_at >= SLOW_S
        if slow:
            self._slow_at = time.monotonic()
        threading.Thread(target=self._read, args=(slow,), daemon=True).start()

    def _reader(self):
        if self._downloads_reader is None:
            try:
                from mylinux.downloads import source

                self._downloads_reader = source.Reader()
            except Exception:  # noqa: BLE001
                self._downloads_reader = False
        return self._downloads_reader

    def _read(self, slow: bool) -> None:
        result: dict = {"music": data.read_music(), "volume": data.read_volume()}
        if slow:
            reader = self._reader()
            result.update(gpu=readings.gpu(), smarthome=data.read_smarthome(), scenes=data.read_scenes(),
                          today=data.read_today(), today_problem=data.read_today_problem(), disk=sysinfo.root_disk(),
                          power=allowed_power_actions(),
                          downloading=data.read_downloading(reader) if reader else None)
            if time.monotonic() - self._servers_at >= SERVERS_S:
                self._servers_at = time.monotonic()
                result["servers"] = data.read_servers()
        GLib.idle_add(self._show, result)

    def _show(self, result: dict) -> bool:
        self._reading = False
        self.music = result["music"]
        self.music_card.show(result["music"], result["volume"])
        if "smarthome" in result:
            self.pc.show_gpu(result["gpu"])
            self.pc.show_disk(result.get("disk"))
            self.pc.show_power(result.get("power"))
            self.smarthome.show(result["smarthome"])
            if "servers" in result:
                self._show_servers(result["servers"])
            self._show_scenes(result["scenes"])
            self._show_today(result["today"], result["today_problem"])
            self._show_downloading(result["downloading"])
            self.rearrange()
        return GLib.SOURCE_REMOVE

    def _show_servers(self, servers: data.Servers) -> None:
        self.servers = servers
        tooltip = None
        if servers.error and not servers.items:
            self.servers_running.set_label("—")
            self.servers_total.set_label("")
            tooltip = servers.error
        else:
            self.servers_running.set_label(str(servers.running_count))
            self.servers_total.set_label(f" de {len(servers.items)}")
        self.cards["servers"].block.set_tooltip_text(tooltip)
        for child in list(children(self.server_pips)):
            self.server_pips.remove(child)
        shown = [s for s in servers.items if s.state != "off"] or servers.items
        for server in shown[:MAX_PIPS]:
            self.server_pips.append(Gtk.Box(css_classes=["ml-pip", server.state],
                                            tooltip_text=f"{server.name}: {server.text or server.state}"))
        self._show_alert(servers.stopped)

    def _show_alert(self, stopped: list[data.Server]) -> None:
        self.visible["alert"] = bool(stopped)
        if not stopped:
            self._stopped = None
            return
        first = self._stopped = stopped[0]
        others = len(stopped) - 1
        self.alert_title.set_label(f"{first.name} está fora do ar" + (f" (e mais {others})" if others else ""))
        self.alert_body.set_label(first.text or "Não respondeu.")

    def _open_stopped(self) -> None:
        if self._stopped is None:
            self._window.show_page("servers")
            return
        open_server(self._window, self._stopped.key)

    def _scene_button(self, scene: data.Scene) -> Gtk.Button:
        widget = Gtk.Button(css_classes=["ml-scene"] + (["active"] if scene.active else []))
        inner = box(True, 10, halign=Gtk.Align.START, valign=Gtk.Align.START)
        inner.append(Icon("pause" if scene.active else "bolt", 20, halign=Gtk.Align.START))
        texts = box(True, 0)
        texts.append(label(scene.name, "ml-scene-name"))
        since = time.strftime("%H:%M", time.localtime(scene.since)) if scene.active and scene.since else ""
        texts.append(label(f"Desde {since}" if since else ("Rodando" if scene.active else "Parada"), "ml-scene-subtitle"))
        inner.append(texts)
        widget.set_child(inner)
        widget.set_tooltip_text(("Parar: " if scene.active else "Começar: ") + scene.name
                                + (f"\n{scene.summary}" if scene.summary else ""))
        widget.connect("clicked", lambda _b: self._toggle_scene(scene))
        return widget

    def _show_scenes(self, scenes: list[data.Scene]) -> None:
        signature = [(s.id, s.name, s.active) for s in scenes[:MAX_SCENES]]
        if signature == self._scenes_seen:
            return
        self._scenes_seen = signature
        self.scenes = scenes
        self.scenes_grid.remove_all()
        active = next((s for s in scenes if s.active), None)
        self.pc.show_routine(active.name if active else "")
        if not scenes:
            self.scenes_grid.append(label("Nenhuma rotina ainda: crie a primeira em PC › Rotinas.", "ml-row-subtitle",
                                          lines=2, wrap=True))
            return
        for scene in sorted(scenes, key=lambda s: not s.active)[:MAX_SCENES]:
            self.scenes_grid.append(self._scene_button(scene))

    def _show_today(self, today: tuple[list[dict], int], problem: str = "") -> None:
        items, total = today
        shown = MAX_TODAY - 1 if problem else MAX_TODAY
        signature = ([(i["text"], i["type"]) for i in items[:shown]], total, problem)
        if signature == self._today_seen:
            return
        self._today_seen = signature
        self.today = today
        self.today_problem = problem
        for child in list(children(self.today_list)):
            self.today_list.remove(child)
        action = self.cards["today"].block.action
        if action is not None:
            action.set_label(f"Ver as {total}" if total > shown else "Ver tudo")
        if problem:
            notice = f"{problem} {availability.STILL_WORKS}"
            self.today_list.append(ListRow(availability.TITLE, notice, stripe="warning", sub_lines=3,
                                           on_tap=lambda: self._window.show_page("today")))
        elif not items:
            self.today_list.append(ListRow("Nada para hoje", "As sessões do Claude não deixaram tarefa aberta"))
        for item in items[:shown]:
            name, tone = TASK_TYPES.get(item["type"], (item["type"].capitalize() or "Tarefa", ""))
            self.today_list.append(ListRow(item["text"], item["project"], data=tag(name, tone), stripe=tone,
                                           on_tap=lambda: self._window.show_page("today")))

    def _show_downloading(self, downloading: data.Downloading | None) -> None:
        self.downloading = downloading
        self.visible["downloading"] = downloading is not None
        if downloading is None:
            return
        self.downloading_name.set_label(downloading.name)
        parts = [f"{round(downloading.fraction * 100)}%" if downloading.fraction is not None else "",
                 f"{fmt_bytes(downloading.speed)}/s", f"mais {downloading.others}" if downloading.others else ""]
        self.downloading_sub.set_label(" · ".join(p for p in parts if p))
        self.downloading_bar.set_value(downloading.fraction or 0)

    def _toggle_scene(self, scene: data.Scene) -> None:
        def work() -> str | None:
            from mylinux.routines import launch, model

            if scene.active:
                launch.stop()
                return None
            routine = model.find(model.load(), scene.id)
            if routine is None:
                return "Essa rotina não existe mais"
            warnings = launch.start(routine)
            return "; ".join(warnings[:2]) if warnings else None

        def done(warning: str | None) -> None:
            self._window.toast(warning or (f"{scene.name}: parada" if scene.active else f"{scene.name}: começando"))
            self._scenes_seen = None
            self.refresh()

        run_in_background(work, done)
