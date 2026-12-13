from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

from mylinux.claude.reader import BUSY_STATES, STOPPED
from mylinux.claude.times import ago
from mylinux.design.components import Block, ListRow, box, button, clear, dot, label, list_box, tag

COLLAPSE_AFTER = 7
SHOW_COLLAPSED = 6
WARNING = "warning"
ACCENT = "accent"


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


class SessionList(Gtk.ScrolledWindow):
    def __init__(self, on_open, on_alerts) -> None:
        self._body = box(True, 16, "ml-content")
        view = Gtk.Viewport(child=Adw.Clamp(maximum_size=100_000, tightening_threshold=100_000, child=self._body),
                            vscroll_policy=Gtk.ScrollablePolicy.NATURAL)
        super().__init__(child=view, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self._on_open = on_open
        self._on_alerts = on_alerts
        self._signature: tuple = ()
        self._expanded: set[str] = set()
        self.cards: list[dict] = []

    def show(self, cards: list[dict]) -> None:
        signature = tuple((c["id"], c["state"], c.get("activity"), c.get("summary"), c.get("waiting"), c["name"])
                          for c in cards) + (tuple(sorted(self._expanded)),)
        if signature == self._signature:
            return
        self._signature = signature
        self.cards = cards
        self._build()

    def _build(self) -> None:
        clear(self._body)
        waiting = [c for c in self.cards if c["state"] == STOPPED]
        working = [c for c in self.cards if c["state"] in BUSY_STATES]
        finished = [c for c in self.cards if c["state"] != STOPPED and c["state"] not in BUSY_STATES]
        self._body.append(self._focus(waiting, working))
        self._group("waiting", "Esperando você", "chat", waiting, WARNING,
                    "Sessões paradas no fim de uma rodada: o Claude terminou e espera a sua resposta. "
                    "Clique para ler e responder.")
        self._group("working", "Trabalhando agora", "bolt", working, ACCENT)
        self._group("finished", "Rodadas que terminaram", "verify", finished, "",
                    "As rodadas sem janela (claude -p) ficam aqui por 24 horas.")

    def _focus(self, waiting: list[dict], working: list[dict]) -> Gtk.Widget:
        focus = Block(classes=("ml-focus",))
        inside = box(True, 10)
        heading = box(False, 8)
        heading.append(dot(WARNING if waiting else ""))
        heading.append(label("Esperando você" if waiting else "Em dia", "ml-focus-label"))
        inside.append(heading)
        title = (_plural(len(waiting), "sessão espera", "sessões esperam") + " você"
                 if waiting else "Nenhuma sessão esperando você")
        inside.append(label(title, "ml-focus-title", lines=2, wrap=True))
        supporting = f"{len(working)} trabalhando agora"
        if waiting:
            latest = waiting[0]
            supporting += f" · a última parou {ago(latest.get('activity')) or 'agora'}, em {latest['folder']}"
        inside.append(label(supporting, "ml-focus-supporting", lines=2, wrap=True))
        inside.append(self._focus_buttons(waiting))
        focus.append(inside)
        return focus

    def _focus_buttons(self, waiting: list[dict]) -> Gtk.Widget:
        buttons = box(False, 10, margin_top=4)
        if waiting:
            buttons.append(button("Abrir a mais recente", None, "ml-button", "primary",
                                  on_click=lambda card=waiting[0]: self._on_open(card)))
        buttons.append(button("Avisos", "light", "ml-button", on_click=self._on_alerts,
                              hint="Luz âmbar e celular quando o Claude espera você", icon_size=16))
        return buttons

    def _row(self, card: dict, stripe: str) -> Gtk.Widget:
        sub = " · ".join(p for p in (card["folder"], ago(card.get("activity"))) if p)
        waiting = card.get("waiting") or 0
        tone = WARNING if card["state"] == STOPPED else ACCENT if stripe == ACCENT else ""
        status = tag(f"{waiting} na fila" if waiting else card["state_text"].split(",")[0], tone)
        row = ListRow(card["name"], sub, data=status, stripe=stripe, arrow=True,
                      on_tap=lambda c=card: self._on_open(c))
        if card.get("summary"):
            row.set_tooltip_text(card["summary"])
        return row

    def _group(self, key: str, title: str, icon: str, cards: list[dict], stripe: str, explanation: str = "") -> None:
        if not cards:
            return
        expanded = key in self._expanded or len(cards) <= COLLAPSE_AFTER
        rows = [self._row(card, stripe) for card in (cards if expanded else cards[:SHOW_COLLAPSED])]
        if len(cards) > COLLAPSE_AFTER:
            text = "Mostrar menos" if key in self._expanded else f"Ver mais {len(cards) - SHOW_COLLAPSED}"
            rows.append(ListRow(text, on_tap=lambda k=key: self._toggle_group(k)))
        block = Block(f"{title} · {len(cards)}", icon, explains=explanation)
        block.append(list_box(rows))
        self._body.append(block)

    def _toggle_group(self, key: str) -> None:
        if key in self._expanded:
            self._expanded.discard(key)
        else:
            self._expanded.add(key)
        self._signature = ()
        self.show(self.cards)
