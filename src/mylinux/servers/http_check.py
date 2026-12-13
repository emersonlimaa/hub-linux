from __future__ import annotations

import http.client
import time
import urllib.error
import urllib.request
from typing import Callable

from mylinux.servers.health import FAILED, ON, ServerStatus, down, network_failure_text
from mylinux.servers.registry import HttpServer

TIMEOUT_S = 5
USER_AGENT = "MyLinux"


class _KeepRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def opener_for(expected_status: int) -> urllib.request.OpenerDirector:
    if 300 <= expected_status < 400:
        return urllib.request.build_opener(_KeepRedirect)
    return urllib.request.build_opener()


def fetch_status(server: HttpServer) -> int:
    request = urllib.request.Request(server.url, headers={"User-Agent": USER_AGENT})
    try:
        with opener_for(server.expected_status).open(request, timeout=TIMEOUT_S) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code


def check_http(server: HttpServer, clock: Callable[[], float] = time.monotonic) -> ServerStatus:
    started = clock()
    try:
        status = fetch_status(server)
    except (OSError, http.client.HTTPException, ValueError) as exc:
        return down(network_failure_text(exc, TIMEOUT_S))
    elapsed = round((clock() - started) * 1000)
    if status != server.expected_status:
        return ServerStatus(FAILED, f"Respondeu {status} (esperava {server.expected_status})",
                            response_ms=elapsed, http_status=status)
    return ServerStatus(ON, f"Respondeu em {elapsed} ms", response_ms=elapsed, http_status=status)
