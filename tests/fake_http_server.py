from __future__ import annotations

import json
import socket
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Union


@dataclass
class Received:
    method: str
    path: str
    headers: dict[str, str]
    body: bytes

    def json(self) -> object:
        return json.loads(self.body)


POLL_INTERVAL_S = 0.02

Reply = tuple[int, object]
Route = Union[Reply, Callable[[Received], Reply]]


class FakeService:
    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], Route] = {}
        self.received: list[Received] = []
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler_class())
        self._thread = threading.Thread(target=self._serve, daemon=True)

    @property
    def host(self) -> str:
        return f"127.0.0.1:{self._server.server_port}"

    @property
    def url(self) -> str:
        return f"http://{self.host}"

    def reply(self, method: str, path: str, payload: object = None, status: int = 200) -> None:
        self.routes[(method, path)] = (status, payload)

    def answer_with(self, method: str, path: str, handler: Callable[[Received], Reply]) -> None:
        self.routes[(method, path)] = handler

    def requests_to(self, method: str, path: str) -> list[Received]:
        return [item for item in self.received if item.method == method and item.path == path]

    def __enter__(self) -> FakeService:
        self._thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()

    def _serve(self) -> None:
        self._server.serve_forever(poll_interval=POLL_INTERVAL_S)

    def _answer(self, received: Received) -> Reply:
        self.received.append(received)
        route = self.routes.get((received.method, received.path))
        if route is None:
            return 404, {"message": "not found"}
        return route(received) if callable(route) else route

    def _handler_class(self) -> type[BaseHTTPRequestHandler]:
        service = self

        class Handler(BaseHTTPRequestHandler):
            def respond(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                headers = {key.lower(): value for key, value in self.headers.items()}
                received = Received(self.command, self.path, headers, self.rfile.read(length))
                status, payload = service._answer(received)
                body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = respond

            def log_message(self, *_args: object) -> None:
                return None

        return Handler


def closed_port_url() -> str:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    return f"http://127.0.0.1:{port}"
