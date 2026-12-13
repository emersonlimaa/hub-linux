from __future__ import annotations

import json
import os
import re
import secrets
import threading
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import ClassVar, Union
from urllib.parse import urlsplit

from mylinux.paths import CONFIG_DIR

REGISTRY_FILE = CONFIG_DIR / "servers.json"
MYLINUX_PORT = 47380
SSH_PORT = 22
HOST_PATTERN = re.compile(r"^[A-Za-z0-9_.:\[\]%-]+$")
USER_PATTERN = re.compile(r"^[A-Za-z0-9_.][A-Za-z0-9_.@-]*$")
KIND_TITLES = {"mylinux": "PCs com MyLinux", "ssh": "Servidores SSH", "http": "Sites e serviços web"}
KIND_LABELS = {"mylinux": "PC com MyLinux", "ssh": "Servidor SSH", "http": "Site ou serviço web"}


class RegistryError(Exception):
    pass


class InvalidServer(ValueError):
    pass


@dataclass(frozen=True)
class MyLinuxServer:
    id: str
    name: str
    host: str
    port: int = MYLINUX_PORT
    fingerprint: str = ""
    token: str = ""
    kind: ClassVar[str] = "mylinux"

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"


@dataclass(frozen=True)
class SshServer:
    id: str
    name: str
    host: str
    port: int = SSH_PORT
    user: str = ""
    key_path: str = ""
    kind: ClassVar[str] = "ssh"

    @property
    def address(self) -> str:
        target = f"{self.user}@{self.host}" if self.user else self.host
        return target if self.port == SSH_PORT else f"{target}:{self.port}"


@dataclass(frozen=True)
class HttpServer:
    id: str
    name: str
    url: str
    expected_status: int = 200
    kind: ClassVar[str] = "http"

    @property
    def address(self) -> str:
        return self.url


ServerEntry = Union[MyLinuxServer, SshServer, HttpServer]
KINDS: dict[str, type] = {cls.kind: cls for cls in (MyLinuxServer, SshServer, HttpServer)}


def new_id() -> str:
    return secrets.token_hex(4)


def valid_host(host: str) -> str:
    host = (host or "").strip()
    if not host or host.startswith("-") or not HOST_PATTERN.match(host):
        raise InvalidServer("Endereço inválido: use o nome ou o IP do servidor.")
    return host


def valid_port(port: object) -> int:
    try:
        number = int(port)
    except (TypeError, ValueError):
        number = 0
    if not 0 < number < 65536:
        raise InvalidServer("A porta vai de 1 a 65535.")
    return number


def valid_user(user: str) -> str:
    user = (user or "").strip()
    if user and not USER_PATTERN.match(user):
        raise InvalidServer("Usuário inválido.")
    return user


def valid_key_path(path: str) -> str:
    path = (path or "").strip()
    if path and not Path(path).expanduser().is_file():
        raise InvalidServer("A chave SSH não foi encontrada nesse caminho.")
    return path


def valid_url(url: str) -> str:
    url = (url or "").strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise InvalidServer("O endereço precisa começar com http:// ou https://.")
    return url


def valid_status(status: object) -> int:
    try:
        number = int(status)
    except (TypeError, ValueError):
        number = 0
    if not 100 <= number <= 599:
        raise InvalidServer("O status esperado vai de 100 a 599.")
    return number


def split_address(address: str, default_port: int) -> tuple[str, int]:
    address = (address or "").strip()
    host, port = address, default_port
    if address.count(":") == 1:
        host, _, given = address.partition(":")
        port = valid_port(given)
    elif address.startswith("[") and "]:" in address:
        host, _, given = address.rpartition(":")
        port = valid_port(given)
    return valid_host(host), port


def ssh_server(name: str, host: str, port: object = SSH_PORT, user: str = "", key_path: str = "") -> SshServer:
    host = valid_host(host)
    return SshServer(new_id(), (name or "").strip() or host, host, valid_port(port), valid_user(user),
                     valid_key_path(key_path))


def http_server(name: str, url: str, expected_status: object = 200) -> HttpServer:
    url = valid_url(url)
    return HttpServer(new_id(), (name or "").strip() or urlsplit(url).netloc, url, valid_status(expected_status))


def to_dict(server: ServerEntry) -> dict:
    return {"kind": server.kind, **asdict(server)}


def from_dict(data: dict) -> ServerEntry | None:
    cls = KINDS.get(data.get("kind")) if isinstance(data, dict) else None
    if cls is None:
        return None
    known = {f.name for f in fields(cls)}
    try:
        return cls(**{k: v for k, v in data.items() if k in known})
    except TypeError:
        return None


class Registry:
    def __init__(self, path: Path = REGISTRY_FILE) -> None:
        self.path = path
        self._lock = threading.Lock()

    def load(self) -> list[ServerEntry]:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        except OSError as exc:
            raise RegistryError(f"Não deu para ler {self.path}: {exc.strerror}") from exc
        try:
            items = json.loads(raw).get("servers")
        except (ValueError, AttributeError) as exc:
            raise RegistryError(f"O arquivo {self.path} está corrompido.") from exc
        return [server for server in map(from_dict, items or []) if server is not None]

    def save(self, servers: list[ServerEntry]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temp = self.path.with_suffix(".tmp")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump({"servers": [to_dict(s) for s in servers]}, handle, ensure_ascii=False, indent=2)
        os.replace(temp, self.path)

    def find(self, server_id: str) -> ServerEntry | None:
        return next((s for s in self.load() if s.id == server_id), None)

    def add(self, server: ServerEntry) -> None:
        with self._lock:
            self.save([*self.load(), server])

    def remove(self, server_id: str) -> None:
        with self._lock:
            self.save([s for s in self.load() if s.id != server_id])
