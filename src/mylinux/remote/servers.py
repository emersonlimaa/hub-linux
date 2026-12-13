from __future__ import annotations

import re
import threading
import time
from dataclasses import asdict
from typing import Callable

from mylinux.servers import online, peer
from mylinux.servers.health import ServerStatus, Usage
from mylinux.servers.registry import KIND_TITLES, HttpServer, MyLinuxServer, Registry, RegistryError, ServerEntry

MAX_AGE_S = 10
LOCAL_URL = re.compile(r"^(https?://)(localhost|127\.0\.0\.1)(?=[:/]|$)")

CheckAll = Callable[[list[ServerEntry]], dict[str, ServerStatus]]


class Unavailable(Exception):
    pass


class Refused(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def phone_url(url: str | None, host: str | None) -> str | None:
    if not url or not host:
        return url
    return LOCAL_URL.sub(lambda m: m.group(1) + host, url, count=1)


def _usage(usage: Usage | None) -> dict | None:
    return {"used": usage.used, "total": usage.total} if usage else None


def item(server: ServerEntry, status: ServerStatus, host: str | None = None) -> dict:
    return {
        "key": server.id,
        "name": server.name,
        "type": server.kind,
        "state": status.state,
        "text": status.text,
        "detail": server.address,
        "url": phone_url(server.url, host) if isinstance(server, HttpServer) else None,
        "canControl": bool(status.actions),
        "actions": list(status.actions),
        "cpu": status.cpu,
        "memory": _usage(status.memory),
        "disk": _usage(status.disk),
        "uptime": status.uptime,
        "load": status.load,
        "responseMs": status.response_ms,
        "httpStatus": status.http_status,
        "containers": [asdict(c) for c in status.containers],
    }


def snapshot_of(servers: list[ServerEntry], statuses: dict[str, ServerStatus], host: str | None = None) -> dict:
    groups = []
    for kind, title in KIND_TITLES.items():
        items = [item(s, statuses[s.id], host) for s in servers if s.kind == kind and s.id in statuses]
        if items:
            groups.append({"type": kind, "title": title, "items": items})
    return {"groups": groups}


class Servers:
    def __init__(self, registry: Registry | None = None, check_all: CheckAll = online.check_all,
                 clock: Callable[[], float] = time.monotonic, max_age: float = MAX_AGE_S) -> None:
        self._registry = registry or Registry()
        self._check_all = check_all
        self._clock = clock
        self._max_age = max_age
        self._lock = threading.Lock()
        self._last: tuple[float, tuple[ServerEntry, ...], dict[str, ServerStatus]] | None = None

    def _servers(self) -> list[ServerEntry]:
        try:
            return self._registry.load()
        except RegistryError as exc:
            raise Unavailable(str(exc)) from exc

    def _statuses(self, servers: list[ServerEntry]) -> dict[str, ServerStatus]:
        with self._lock:
            if self._last is not None:
                checked_at, checked, statuses = self._last
                if checked == tuple(servers) and self._clock() - checked_at < self._max_age:
                    return statuses
            statuses = self._check_all(servers)
            self._last = (self._clock(), tuple(servers), statuses)
            return statuses

    def snapshot(self, host: str | None = None) -> dict:
        servers = self._servers()
        return snapshot_of(servers, self._statuses(servers), host)

    def act(self, key: str, action: str, confirmed: bool) -> dict:
        server = next((s for s in self._servers() if s.id == key), None)
        if server is None:
            raise Refused(404, "Servidor não encontrado.")
        if not isinstance(server, MyLinuxServer):
            raise Refused(400, "Esse servidor só mostra o estado: não aceita ações.")
        if action not in peer.ACTIONS:
            raise Refused(400, "Ação desconhecida.")
        if action in peer.POWER_ACTIONS and not confirmed:
            label = peer.ACTION_LABELS[action]
            return {"question": {"text": f"{label} {server.name}?", "button": label}}
        try:
            message = peer.run_action(server, action)
        except peer.PeerError as exc:
            raise Refused(502, str(exc)) from exc
        with self._lock:
            self._last = None
        return {"message": message}
