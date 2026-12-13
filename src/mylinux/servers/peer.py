from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import re
import ssl
from dataclasses import dataclass

from mylinux.remote import pairing
from mylinux.servers.health import ON, ServerStatus, Usage, down, network_failure_text, percent_text, uptime_text
from mylinux.servers.registry import MYLINUX_PORT, MyLinuxServer, new_id, split_address

TIMEOUT_S = 5
MAX_REPLY = 256 * 1024
POWER_ACTIONS = ("suspend", "restart", "turn_off")
ACTIONS = ("lock", *POWER_ACTIONS)
ACTION_PATHS = {"lock": "/lock", "suspend": "/pc/suspend", "restart": "/pc/restart", "turn_off": "/pc/turn_off"}
ACTION_LABELS = {"lock": "Bloquear", "suspend": "Suspender", "restart": "Reiniciar", "turn_off": "Desligar"}
ACTION_DONE = {
    "lock": "{name}: tela bloqueada",
    "suspend": "{name} vai suspender",
    "restart": "{name} vai reiniciar",
    "turn_off": "{name} vai desligar",
}
CERTIFICATE_CHANGED = "O certificado do outro PC mudou. Se o MyLinux foi reinstalado nele, remova e pareie de novo."
CERTIFICATE_MISMATCH = "O certificado não confere: pode haver alguém no meio da conexão. Pareamento cancelado."
FORGOTTEN = "O outro PC esqueceu este pareamento: remova e pareie de novo."
NOT_PAIRED = "Não pareado"
NOT_MYLINUX = "Esse endereço não é um PC com MyLinux e o controle remoto ligado."
OTHER_VERSION = "O outro PC usa outra versão do pareamento: atualize o MyLinux nos dois."
CODE_DIGITS = 6


class PeerError(Exception):
    def __init__(self, message: str, remaining: int | None = None) -> None:
        super().__init__(message)
        self.remaining = remaining


@dataclass(frozen=True)
class Reply:
    status: int
    data: dict
    fingerprint: str

    @property
    def error(self) -> str:
        return str(self.data.get("error") or f"O outro PC respondeu {self.status}")


@dataclass(frozen=True)
class PendingPairing:
    host: str
    port: int
    fingerprint: str
    request_id: str
    peer_name: str


def _tls_context() -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def _decode(raw: bytes) -> dict:
    try:
        data = json.loads(raw.decode("utf-8")) if raw else {}
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _headers(body: dict | None, token: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def call(host: str, port: int, method: str, path: str, body: dict | None = None, token: str = "",
         pinned: str = "") -> Reply:
    connection = http.client.HTTPSConnection(host, port, context=_tls_context(), timeout=TIMEOUT_S)
    try:
        connection.connect()
        seen = hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
        if pinned and not hmac.compare_digest(seen, pinned):
            raise PeerError(CERTIFICATE_CHANGED)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        connection.request(method, path, body=data, headers=_headers(body, token))
        response = connection.getresponse()
        return Reply(response.status, _decode(response.read(MAX_REPLY)), seen)
    except (OSError, http.client.HTTPException) as exc:
        raise PeerError(network_failure_text(exc, TIMEOUT_S)) from exc
    finally:
        connection.close()


def start_pairing(address: str, device: str) -> PendingPairing:
    host, port = split_address(address, MYLINUX_PORT)
    hello = call(host, port, "GET", "/hello")
    if hello.status != 200 or hello.data.get("app") != "mylinux":
        raise PeerError(NOT_MYLINUX)
    started = call(host, port, "POST", "/pair/request", {"device": device}, pinned=hello.fingerprint)
    if started.status != 200:
        raise PeerError(started.error)
    if started.data.get("fp") != hello.fingerprint:
        raise PeerError(CERTIFICATE_MISMATCH)
    if started.data.get("iterations") != pairing.ITERATIONS:
        raise PeerError(OTHER_VERSION)
    peer_name = str(hello.data.get("name") or host)
    return PendingPairing(host, port, hello.fingerprint, str(started.data.get("request", "")), peer_name)


def finish_pairing(pending: PendingPairing, code: str, name: str = "") -> MyLinuxServer:
    digits = re.sub(r"\D", "", code or "")
    if len(digits) != CODE_DIGITS:
        raise PeerError("Digite os 6 números que aparecem no outro PC.")
    proof = pairing.proof(digits, pending.fingerprint, pending.request_id)
    reply = call(pending.host, pending.port, "POST", "/pair/confirm",
                 {"request": pending.request_id, "proof": proof}, pinned=pending.fingerprint)
    if reply.status != 200 or not reply.data.get("token"):
        raise PeerError(reply.error, reply.data.get("remaining"))
    final_name = name.strip() or str(reply.data.get("name") or pending.peer_name)
    return MyLinuxServer(new_id(), final_name, pending.host, pending.port, pending.fingerprint,
                         str(reply.data["token"]))


def _number(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _usage(value: object) -> Usage | None:
    if not isinstance(value, dict):
        return None
    used, total = _number(value.get("used")), _number(value.get("total"))
    return Usage(used, total) if used is not None and total else None


def status_text(uptime: int | None, cpu: int | None, memory: Usage | None) -> str:
    parts = []
    if uptime is not None:
        parts.append(f"Ligado há {uptime_text(uptime)}")
    if cpu is not None:
        parts.append(f"CPU {cpu}%")
    if memory is not None:
        parts.append(f"memória {percent_text(memory.fraction)}")
    return " · ".join(parts) or "No ar"


def status_from_state(state: dict) -> ServerStatus:
    system = state.get("system") if isinstance(state.get("system"), dict) else {}
    allowed = state.get("power") if isinstance(state.get("power"), list) else []
    cpu, uptime, memory = _number(system.get("cpu")), _number(system.get("uptime")), _usage(system.get("memory"))
    actions = ("lock", *(action for action in POWER_ACTIONS if action in allowed))
    return ServerStatus(ON, status_text(uptime, cpu, memory), cpu=cpu, memory=memory,
                        disk=_usage(system.get("disk")), uptime=uptime, actions=actions)


def _authorized_call(server: MyLinuxServer, method: str, path: str, body: dict | None = None) -> Reply:
    if not (server.token and server.fingerprint):
        raise PeerError(NOT_PAIRED)
    reply = call(server.host, server.port, method, path, body, token=server.token, pinned=server.fingerprint)
    if reply.status == 401:
        raise PeerError(FORGOTTEN)
    if reply.status != 200:
        raise PeerError(reply.error)
    return reply


def check_peer(server: MyLinuxServer) -> ServerStatus:
    try:
        return status_from_state(_authorized_call(server, "GET", "/state").data)
    except PeerError as exc:
        return down(str(exc))


def run_action(server: MyLinuxServer, action: str) -> str:
    if action not in ACTION_PATHS:
        raise PeerError("Ação desconhecida.")
    body = {"confirmed": True} if action in POWER_ACTIONS else None
    reply = _authorized_call(server, "POST", ACTION_PATHS[action], body)
    return str(reply.data.get("message") or ACTION_DONE[action].format(name=server.name))
