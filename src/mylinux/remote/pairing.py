from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from dataclasses import dataclass

CODE_SECONDS = 180
MAX_FAILS = 5
MAX_PENDING = 3
ITERATIONS = 200_000
DEFAULT_DEVICE = "Aparelho"
MAX_DEVICE_NAME = 40


def proof(code: str, fingerprint_hex: str, request_id: str) -> str:
    salt = bytes.fromhex(fingerprint_hex) + request_id.encode()
    return hashlib.pbkdf2_hmac("sha256", code.encode(), salt, ITERATIONS).hex()


class PairingError(Exception):
    def __init__(self, message: str, remaining: int | None = None) -> None:
        super().__init__(message)
        self.remaining = remaining


@dataclass
class Request:
    id: str
    device: str
    code: str
    until: float
    fails: int = 0


class Pairing:
    def __init__(self, fingerprint_hex: str) -> None:
        self._fingerprint = fingerprint_hex
        self._requests: dict[str, Request] = {}
        self._lock = threading.Lock()

    def start(self, device: str) -> Request:
        device = (device or DEFAULT_DEVICE).strip()[:MAX_DEVICE_NAME] or DEFAULT_DEVICE
        now = time.time()
        with self._lock:
            self._requests = {k: r for k, r in self._requests.items() if r.until > now and r.device != device}
            if len(self._requests) >= MAX_PENDING:
                raise PairingError("muitos pedidos de pareamento abertos; espere uns minutos")
            request = Request(
                id=secrets.token_hex(8),
                device=device,
                code=f"{secrets.randbelow(1_000_000):06d}",
                until=now + CODE_SECONDS,
            )
            self._requests[request.id] = request
            return request

    def confirm(self, request_id: str, given_proof: str) -> Request:
        with self._lock:
            request = self._requests.get(request_id)
            if request is None or request.until < time.time():
                self._requests.pop(request_id, None)
                raise PairingError("o pedido expirou; peça de novo")
            expected = proof(request.code, self._fingerprint, request.id)
            if hmac.compare_digest(expected, (given_proof or "").lower()):
                del self._requests[request_id]
                return request
            return self._count_failure(request)

    def _count_failure(self, request: Request) -> Request:
        request.fails += 1
        remaining = MAX_FAILS - request.fails
        if remaining <= 0:
            del self._requests[request.id]
            raise PairingError("código errado demais; peça de novo", 0)
        raise PairingError("código errado", remaining)
