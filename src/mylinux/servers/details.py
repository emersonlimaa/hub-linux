from __future__ import annotations

from mylinux.monitor.resources.util import fmt_bytes
from mylinux.servers.health import ServerStatus, Usage, decimal_text, percent_text, uptime_text
from mylinux.servers.registry import ServerEntry

CHECKING = ("Conferindo…", "")
STATE_TAGS = {"on": ("No ar", "good"), "failed": ("Fora do ar", "danger")}
CONFIRM_BODIES = {
    "suspend": "O outro PC vai suspender agora.",
    "restart": "O outro PC reinicia em 1 minuto. Dá para cancelar na tela dele.",
    "turn_off": "O outro PC desliga em 1 minuto. Dá para cancelar na tela dele.",
}
REMOVE_BODY = "O MyLinux para de acompanhar este servidor. Nada muda nele."


def state_tag(status: ServerStatus | None) -> tuple[str, str]:
    if status is None:
        return CHECKING
    return STATE_TAGS.get(status.state, (status.state, ""))


def usage_text(usage: Usage) -> str:
    return f"{fmt_bytes(usage.used)} de {fmt_bytes(usage.total)} ({percent_text(usage.fraction)})"


def detail_rows(server: ServerEntry, status: ServerStatus | None) -> list[tuple[str, str]]:
    rows = [("Endereço", server.address)]
    if status is None:
        return rows
    rows.append(("Agora", status.text))
    if status.cpu is not None:
        rows.append(("Processador", f"{status.cpu}%"))
    if status.memory is not None:
        rows.append(("Memória", usage_text(status.memory)))
    if status.disk is not None:
        rows.append(("Disco", usage_text(status.disk)))
    if status.uptime is not None:
        rows.append(("Ligado há", uptime_text(status.uptime)))
    if status.load is not None:
        rows.append(("Carga", decimal_text(status.load)))
    if status.http_status is not None:
        rows.append(("Status HTTP", str(status.http_status)))
    if status.response_ms is not None:
        rows.append(("Resposta", f"{status.response_ms} ms"))
    return rows


def summary_text(servers: list[ServerEntry], statuses: dict[str, ServerStatus]) -> str:
    if not servers:
        return "Nenhum servidor"
    known = [statuses[s.id] for s in servers if s.id in statuses]
    online = sum(1 for status in known if status.is_on)
    offline = len(known) - online
    text = f"{online} de {len(servers)} no ar"
    return text + (f" · {offline} fora do ar" if offline else "")
