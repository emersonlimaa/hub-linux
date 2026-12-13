from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from mylinux.servers import http_check, peer, ssh_check
from mylinux.servers.health import ServerStatus, down
from mylinux.servers.registry import HttpServer, MyLinuxServer, ServerEntry, SshServer

log = logging.getLogger("mylinux")

MAX_PARALLEL = 8
CHECKERS = {MyLinuxServer: peer.check_peer, SshServer: ssh_check.check_ssh, HttpServer: http_check.check_http}


def check(server: ServerEntry) -> ServerStatus:
    try:
        return CHECKERS[type(server)](server)
    except Exception as exc:  # noqa: BLE001
        log.exception("servidores: falha ao conferir %s", server.name)
        return down(f"Erro ao conferir: {exc}")


def check_all(servers: list[ServerEntry]) -> dict[str, ServerStatus]:
    if not servers:
        return {}
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(servers)), thread_name_prefix="servers") as pool:
        return dict(zip((s.id for s in servers), pool.map(check, servers)))
