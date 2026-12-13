from __future__ import annotations

import threading
import time
from datetime import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk

from mylinux.design.components import Block, ListRow, box, button, dot, label, list_box
from mylinux.today import availability, watch
from mylinux.today.settings import TodaySettings
from mylinux.today.settings_form import SettingsForm
from mylinux.today.store import ANSWERED, AWAITING, DISMISSED, DONE, OPEN, REPLACED, REPLY

REFRESH_MS = 4000
COLUMNS = 12
SIDE_SPLIT = 8
NARROW_SIDE_SPLIT = 7
TASKS_SHOWN = 7
SIDE_SHOWN = 5
PROJECTS_SHOWN = 12
PANEL_ROWS = 60
RESOLVED_SHOWN = 30

SETTINGS_PANEL = "today-settings"
PROJECT_PANEL = "project:"

BUTTON = "ml-button"
ICON_BUTTON = "ml-icon-button"
FILLED = "primary"
SMALL = "small"
DANGER = "danger"
WARNING = "warning"

NOT_READ = "O Ollama não respondeu, então as conversas não foram lidas. Os commits sem push foram conferidos."
EMPTY = "Nenhuma tarefa aberta. Cada rodada que termina é lida pela IA local em até 2 minutos."
EMPTY_WITHOUT_AI = "Nenhuma tarefa aberta. Sem o Ollama, as conversas não são lidas e nenhuma tarefa nova entra aqui."

STATE_NAMES = {
    DONE: "feito",
    DISMISSED: "dispensado",
    REPLACED: "versão mais nova pedida",
    ANSWERED: "respondido na conversa",
}


def _clock(when: float) -> str:
    moment = datetime.fromtimestamp(when)
    return moment.strftime("%H:%M") if moment.date() == datetime.now().date() else moment.strftime("%d/%m %H:%M")


def _plural(count: int, one: str, several: str) -> str:
    return f"{count} {one if count == 1 else several}"


def _newest_first(items) -> list[dict]:
    return sorted(items, key=lambda item: -item.get("created", 0))


def _without_time(data: dict) -> dict:
    return {key: value for key, value in data.items() if key != "updated"}


class TodayPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Hoje", tag="today")
        self._window = window
        self._timer = 0
        self._last: dict | None = None
        self._expanded: set[str] = set()
        self._projects: dict[str, list[dict]] = {}
        self._open_project: str | None = None
        self._reading = False
        self._configured = True
        self._ai_problem = ""
        self._checking_ai = False
        self.narrow = False

        content = box(True, 16, "ml-content")
        self.grid = Gtk.Grid(column_homogeneous=True, column_spacing=16, row_spacing=16)
        content.append(self.grid)
        clamp = Adw.Clamp(maximum_size=100_000, tightening_threshold=100_000, child=content)
        viewport = Gtk.Viewport(child=clamp, vscroll_policy=Gtk.ScrollablePolicy.NATURAL)
        self.set_child(Gtk.ScrolledWindow(child=viewport, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.connect("map", lambda *_: self._start())
        self.connect("unmap", lambda *_: self._stop())

    def _start(self) -> None:
        self.refresh()
        if not self._timer:
            self._timer = GLib.timeout_add(REFRESH_MS, self._tick)

    def _stop(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _tick(self) -> bool:
        self.refresh()
        return True

    def set_narrow(self, narrow: bool) -> None:
        if narrow != self.narrow:
            self.narrow = narrow
            if self._last is not None:
                self._build(self._last)

    def refresh(self, force: bool = False) -> None:
        data = watch.read_summary()
        settings = TodaySettings.load()
        configured = bool(settings.folders)
        problem = self._ai_problem_for(settings.ollama_url) if configured else ""
        unchanged = self._last is not None and _without_time(data) == _without_time(self._last)
        if not force and unchanged and configured == self._configured and problem == self._ai_problem:
            return
        self._last = data
        self._configured = configured
        self._ai_problem = problem
        self._build(data)

    def _ai_problem_for(self, url: str) -> str:
        known = availability.checker.cached(url)
        if known is not None:
            return known
        self._check_ai(url)
        return self._ai_problem

    def _check_ai(self, url: str) -> None:
        if self._checking_ai:
            return
        self._checking_ai = True

        def work() -> None:
            availability.checker.check(url)
            GLib.idle_add(finish)

        def finish() -> bool:
            self._checking_ai = False
            self.refresh()
            return False

        threading.Thread(target=work, name="today-ai-check", daemon=True).start()

    def _toast(self, text: str) -> None:
        self._window.toast(text)

    def read_now(self) -> None:
        if self._reading:
            return
        self._reading = True
        self._toast("Lendo as conversas do Claude…")
        url = TodaySettings.load().ollama_url

        def work() -> None:
            try:
                problem = availability.checker.check(url)
                watch.sweep(with_ai=not problem)
                message = NOT_READ if problem else "Conversas lidas"
            except Exception as exc:
                message = f"Não deu para ler agora: {exc}"
            GLib.idle_add(finish, message)

        def finish(message: str) -> bool:
            self._reading = False
            self._toast(message)
            self.refresh(force=True)
            return False

        threading.Thread(target=work, name="today-read", daemon=True).start()

    def _mark(self, ids: list[str], state: str, notice: str) -> None:
        def work() -> None:
            changed = all([watch.mark(item_id, state) for item_id in ids])
            GLib.idle_add(finish, changed)

        def finish(changed: bool) -> bool:
            if changed:
                self._toast(notice)
            self.refresh(force=True)
            project = self._open_project
            if project and self._window.panel.name == PROJECT_PANEL + project:
                self.open_project(project)
            return False

        threading.Thread(target=work, name="today-mark", daemon=True).start()

    def _copy(self, command: str) -> None:
        Gdk.Display.get_default().get_clipboard().set(command)
        self._toast("Comando copiado")

    def _toggle(self, key: str) -> None:
        self._expanded.symmetric_difference_update({key})
        if self._last is not None:
            self._build(self._last)

    def open_settings(self) -> None:
        form = SettingsForm(self._toast, lambda: self.refresh(force=True))
        self._window.panel.open(SETTINGS_PANEL, "Ajustes do Hoje", form, None)

    def _clear(self) -> None:
        child = self.grid.get_first_child()
        while child is not None:
            following = child.get_next_sibling()
            self.grid.remove(child)
            child = following

    def _build(self, data: dict) -> None:
        self._clear()
        if not self._configured:
            self.grid.attach(self._welcome(), 0, 0, COLUMNS, 1)
            return
        entries = data.get("todo", [])
        replies = _newest_first(item for item in entries if item.get("type") == REPLY)
        tasks = [item for item in entries if item.get("type") != REPLY]
        mine = _newest_first(item for item in tasks if item.get("type") != AWAITING)
        unpushed = data.get("unpushed", [])
        self._projects = {}
        for item in _newest_first(tasks):
            self._projects.setdefault(item["project"], []).append(item)

        row = 0
        self.grid.attach(self._focus(replies, unpushed, mine, data), 0, row, COLUMNS, 1)
        row += 1
        new_today = [item for item in mine if item.get("today")]
        side = self._side(replies, unpushed, data.get("doneToday", []))
        main = self._tasks_block(new_today, mine)
        if side is None:
            self.grid.attach(main, 0, row, COLUMNS, 1)
        else:
            split = NARROW_SIDE_SPLIT if self.narrow else SIDE_SPLIT
            self.grid.attach(main, 0, row, split, 1)
            self.grid.attach(side, split, row, COLUMNS - split, 1)
        row += 1
        if self._projects:
            self.grid.attach(self._projects_block(), 0, row, COLUMNS, 1)
            row += 1
        closed = data.get("closedToday", [])
        if closed:
            self.grid.attach(self._resolved_block(closed), 0, row, COLUMNS, 1)

    def _focus_block(self, tone: str, tag: str, title: str, supporting: str, primary: tuple | None,
                     lines: int = 2) -> Gtk.Widget:
        block = Block(classes=("ml-focus",))
        content = box(True, 10)
        heading = box(False, 8)
        heading.append(dot(tone))
        heading.append(label(tag, "ml-focus-label"))
        content.append(heading)
        content.append(label(title, "ml-focus-title", lines=2, wrap=True))
        content.append(label(supporting, "ml-focus-supporting", lines=lines, wrap=True))
        buttons = box(False, 10, margin_top=4)
        if primary:
            buttons.append(button(primary[0], None, BUTTON, FILLED, on_click=primary[1]))
        if self._configured:
            buttons.append(button("Ler as conversas agora", "restart", BUTTON, on_click=self.read_now,
                                  hint="A IA local lê as rodadas novas das conversas do Claude", icon_size=16))
        buttons.append(button("Ajustes", "settings", BUTTON, on_click=self.open_settings,
                              hint="Pastas dos projetos e a IA local", icon_size=16))
        content.append(buttons)
        block.append(content)
        return block

    def _welcome(self) -> Gtk.Widget:
        return self._focus_block(
            "", "Para começar", "Escolha as pastas dos seus projetos",
            "O Hoje lê as conversas do Claude Code nessas pastas, pede a uma IA local (Ollama) o que ainda falta fazer "
            "e mostra os commits que esperam o push.",
            ("Escolher pastas", self.open_settings),
        )

    def _ai_notice(self) -> Gtk.Widget:
        return self._focus_block(WARNING, availability.TAG, availability.TITLE,
                                 f"{self._ai_problem} {availability.STILL_WORKS}", None, lines=4)

    def _focus(self, replies: list[dict], unpushed: list[dict], mine: list[dict], data: dict) -> Gtk.Widget:
        if self._ai_problem:
            return self._ai_notice()
        read_at = f"Lido às {_clock(data.get('updated', time.time()))}"
        if replies:
            newest = replies[0]
            return self._focus_block(
                WARNING, "Esperando você",
                f"{_plural(len(replies), 'pergunta', 'perguntas')} do Claude esperando resposta",
                f"A mais nova, em {newest['project']}: {newest['text']}",
                ("Ver as sessões", lambda: self._window.show_page("claude")),
            )
        if unpushed:
            return self._focus_block(
                WARNING, "Esperando o seu ok",
                f"Push esperando em {_plural(len(unpushed), 'projeto', 'projetos')}",
                ", ".join(f"{repo['project']} ({repo['commits']})" for repo in unpushed[:6]),
                None,
            )
        if mine:
            supporting = (f"{_plural(len(mine), 'tarefa aberta', 'tarefas abertas')} em "
                          f"{_plural(len(self._projects), 'projeto', 'projetos')}. {read_at}.")
        else:
            supporting = f"Nenhuma tarefa aberta. {read_at}."
        return self._focus_block("", "Em dia", "Nada esperando você", supporting, None)

    def _task_row(self, item: dict, with_project: bool = True) -> Gtk.Widget:
        waiting = item.get("type") == AWAITING
        parts = [item["project"] if with_project else "", "esperando outra pessoa" if waiting else "",
                 _clock(item["created"])]
        actions = box(False, 2)
        if item.get("command"):
            actions.append(button(None, "clip", ICON_BUTTON, SMALL, on_click=lambda command=item["command"]: self._copy(command),
                                  hint=f"Copiar: {item['command']}"))
        actions.append(button(None, "x", ICON_BUTTON, SMALL, hint="Dispensar (não precisa)",
                              on_click=lambda item_id=item["id"]: self._mark([item_id], DISMISSED, "Dispensada")))
        actions.append(button(None, "verify", ICON_BUTTON, SMALL, hint="Feita",
                              on_click=lambda item_id=item["id"]: self._mark([item_id], DONE, "Feita")))
        return ListRow(item["text"], " · ".join(part for part in parts if part), actions, WARNING if waiting else None)

    def _more(self, key: str, total: int, showing: int) -> Gtk.Widget:
        text = "Mostrar menos" if key in self._expanded else f"Ver mais {total - showing}"
        return ListRow(text, on_tap=lambda: self._toggle(key))

    def _shown(self, key: str, items: list, limit: int) -> tuple[int, bool]:
        if len(items) <= limit or key in self._expanded:
            return len(items), len(items) > limit
        return limit - 1, True

    def _tasks_block(self, new_today: list[dict], mine: list[dict]) -> Gtk.Widget:
        if new_today:
            title, items = f"Novas hoje · {len(new_today)}", new_today
        else:
            title, items = "Nada novo hoje · as mais recentes", mine
        block = Block(title, "calendar", None, "O que as conversas do Claude deixaram para você fazer. Feita e "
                                               "dispensar tiram da lista; o que tem comando, copie.")
        if not items:
            block.append(label(EMPTY_WITHOUT_AI if self._ai_problem else EMPTY, "ml-row-subtitle", lines=3, wrap=True))
            return block
        count, more = self._shown("tasks", items, TASKS_SHOWN)
        rows = [self._task_row(item) for item in items[:count]]
        if more:
            rows.append(self._more("tasks", len(items), count))
        block.append(list_box(rows))
        return block

    def _replies_block(self, replies: list[dict]) -> Gtk.Widget:
        sessions = ("Sessões", lambda: self._window.show_page("claude"))
        block = Block(f"Responder ao Claude · {len(replies)}", "chat", sessions)
        count, more = self._shown("replies", replies, SIDE_SHOWN)
        rows = [ListRow(item["text"], item["project"], arrow=True, on_tap=lambda: self._window.show_page("claude"))
                for item in replies[:count]]
        if more:
            rows.append(self._more("replies", len(replies), count))
        block.append(list_box(rows))
        return block

    def _unpushed_block(self, unpushed: list[dict]) -> Gtk.Widget:
        block = Block("Push esperando o seu ok", "send")
        block.append(list_box([ListRow(repo["project"], "", _plural(repo["commits"], "commit", "commits"))
                               for repo in unpushed[:6]]))
        return block

    def _done_block(self, done: list[dict]) -> Gtk.Widget:
        block = Block(f"Feito hoje · {len(done)}", "check")
        count, more = self._shown("done", done, SIDE_SHOWN)
        rows = [ListRow(run["done"], f"{run['project']} · {_clock(run['time'])}") for run in done[:count]]
        if more:
            rows.append(self._more("done", len(done), count))
        block.append(list_box(rows))
        return block

    def _side(self, replies: list[dict], unpushed: list[dict], done: list[dict]) -> Gtk.Widget | None:
        blocks = []
        if replies:
            blocks.append(self._replies_block(replies))
        if unpushed:
            blocks.append(self._unpushed_block(unpushed))
        if done:
            blocks.append(self._done_block(done))
        if not blocks:
            return None
        column = box(True, 16, valign=Gtk.Align.START)
        for block in blocks:
            column.append(block)
        return column

    def _project_button(self, name: str, items: list[dict]) -> Gtk.Widget:
        waiting = sum(1 for item in items if item.get("type") == AWAITING)
        mine = len(items) - waiting
        parts = (_plural(mine, "tarefa", "tarefas") if mine else "", f"{waiting} esperando" if waiting else "")
        project = Gtk.Button(css_classes=["ml-project"], tooltip_text=f"Ver as tarefas de {name}")
        inner = box(True, 3)
        top = box(False, 6)
        if any(item.get("today") for item in items):
            top.append(dot())
        top.append(label(name, "ml-project-name", hexpand=True))
        inner.append(top)
        inner.append(label(" · ".join(part for part in parts if part), "ml-project-subtitle"))
        project.set_child(inner)
        project.connect("clicked", lambda _button: self.open_project(name))
        return project

    def _projects_block(self) -> Gtk.Widget:
        projects = list(self._projects.items())
        expanded = "projects" in self._expanded
        action = None
        if len(projects) > PROJECTS_SHOWN:
            text = "Mostrar menos" if expanded else f"Ver todos ({len(projects)})"
            action = (text, lambda: self._toggle("projects"))
        block = Block(f"Projetos · {len(projects)}", "grid", action,
                      "As tarefas abertas de cada projeto. Clique num projeto para ver e fechar as dele.")
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, column_spacing=10, row_spacing=10,
                           min_children_per_line=2, max_children_per_line=4)
        for name, items in projects if expanded else projects[:PROJECTS_SHOWN]:
            flow.append(self._project_button(name, items))
        block.append(flow)
        return block

    def _dismiss_all(self, items: list[dict]) -> Gtk.Widget:
        dismiss = button(f"Dispensar as {len(items)}", None, BUTTON, DANGER)
        dismiss.set_hexpand(True)
        asked = {"once": False}

        def clicked(*_args) -> None:
            if not asked["once"]:
                asked["once"] = True
                dismiss.set_label("Clique de novo para dispensar todas")
                return
            self._mark([item["id"] for item in items], DISMISSED,
                       _plural(len(items), "tarefa dispensada", "tarefas dispensadas"))
            self._window.panel.close()

        dismiss.connect("clicked", clicked)
        footer = box(False, 10)
        footer.append(dismiss)
        return footer

    def open_project(self, name: str) -> None:
        items = self._projects.get(name, [])
        self._open_project = name
        if not items:
            self._window.panel.close()
            return
        mine = [item for item in items if item.get("type") != AWAITING]
        waiting = [item for item in items if item.get("type") == AWAITING]
        body = box(True, 16)
        for title, group in ((f"Para você · {len(mine)}", mine), (f"Esperando outra pessoa · {len(waiting)}", waiting)):
            if group:
                body.append(label(title, "ml-block-title"))
                body.append(list_box([self._task_row(item, with_project=False) for item in group[:PANEL_ROWS]]))
        if len(items) > 2 * PANEL_ROWS:
            body.append(label(f"Mostrando {2 * PANEL_ROWS} de {len(items)}.", "ml-row-subtitle"))
        self._window.panel.open(PROJECT_PANEL + name, name, body, self._dismiss_all(items))

    def _resolved_block(self, closed: list[dict]) -> Gtk.Widget:
        expanded = "resolved" in self._expanded
        block = Block(f"Resolvidos hoje · {len(closed)}", "verify",
                      ("Esconder" if expanded else "Mostrar", lambda: self._toggle("resolved")))
        if expanded:
            rows = []
            for item in closed[:RESOLVED_SHOWN]:
                back = button(None, "restart", ICON_BUTTON, SMALL, hint="Voltar para a lista",
                              on_click=lambda item_id=item["id"]: self._mark([item_id], OPEN, "Voltou para a lista"))
                state = STATE_NAMES.get(item["state"], item["state"])
                rows.append(ListRow(item["text"], f"{item['project']} · {state}", back))
            block.append(list_box(rows))
        return block
