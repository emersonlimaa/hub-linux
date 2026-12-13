from __future__ import annotations

import socket
import ssl
import urllib.error
from dataclasses import dataclass

ON = "on"
FAILED = "failed"


@dataclass(frozen=True)
class Usage:
    used: int
    total: int

    @property
    def fraction(self) -> float:
        return self.used / self.total if self.total else 0.0


@dataclass(frozen=True)
class Container:
    name: str
    image: str
    status: str


@dataclass(frozen=True)
class ServerStatus:
    state: str
    text: str
    cpu: int | None = None
    memory: Usage | None = None
    disk: Usage | None = None
    uptime: int | None = None
    load: float | None = None
    response_ms: int | None = None
    http_status: int | None = None
    containers: tuple[Container, ...] = ()
    actions: tuple[str, ...] = ()

    @property
    def is_on(self) -> bool:
        return self.state == ON


def down(text: str) -> ServerStatus:
    return ServerStatus(FAILED, text)


def uptime_text(seconds: int) -> str:
    minutes = seconds // 60
    if minutes < 60:
        return f"{max(minutes, 1)} min"
    hours = minutes // 60
    if hours < 48:
        return f"{hours} h"
    return f"{hours // 24} dias"


def percent_text(fraction: float) -> str:
    return f"{round(fraction * 100)}%"


def decimal_text(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def network_failure_text(error: BaseException, timeout_s: float) -> str:
    reason = error.reason if isinstance(error, urllib.error.URLError) else error
    if isinstance(reason, TimeoutError):
        return f"Sem resposta em {timeout_s:g} s"
    if isinstance(reason, ConnectionRefusedError):
        return "Conexão recusada"
    if isinstance(reason, socket.gaierror):
        return "Endereço não encontrado"
    if isinstance(reason, ssl.SSLCertVerificationError):
        return "Certificado HTTPS não confiável"
    return f"Sem resposta: {reason}"
