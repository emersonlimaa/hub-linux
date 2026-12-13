from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import ClassVar
from urllib.parse import urlparse

RUNNING, QUEUED, PAUSED, COMPLETED, FAILED, CANCELED = "running", "queued", "paused", "completed", "failed", "canceled"
STATES = (RUNNING, QUEUED, PAUSED, COMPLETED, FAILED, CANCELED)
FINISHED = (COMPLETED, FAILED, CANCELED)

PAUSE, RESUME, REMOVE = "pause", "resume", "remove"
ACTIONS = (PAUSE, RESUME, REMOVE)

TIMEOUT_S = 5.0
URL_SCHEMES = ("http://", "https://")

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class DownloadsError(Exception):
    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass
class Download:
    id: str
    title: str
    state: str
    source: str = ""
    source_name: str = ""
    fraction: float | None = None
    downloaded: int | None = None
    total: int | None = None
    speed: float | None = None
    eta: int | None = None
    message: str | None = None
    folder: str | None = None
    path: str | None = None

    @property
    def native_id(self) -> str:
        return self.id.partition(":")[2]

    @property
    def actions(self) -> tuple[str, ...]:
        if self.state in (RUNNING, QUEUED):
            return PAUSE, REMOVE
        if self.state == PAUSED:
            return RESUME, REMOVE
        return (REMOVE,)


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    required: bool = False
    secret: bool = False
    placeholder: str = ""


NAME_FIELD = Field("name", "Nome", placeholder="Como aparece na lista")
USER_FIELD = Field("user", "Usuário")
PASSWORD_FIELD = Field("password", "Senha", secret=True)


def url_field(placeholder: str) -> Field:
    return Field("url", "Endereço", required=True, placeholder=placeholder)


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    body: bytes

    def json(self):
        try:
            return json.loads(self.body or b"null")
        except ValueError as exc:
            raise DownloadsError("A resposta veio num formato inesperado.") from exc


def _lower_keys(headers) -> dict[str, str]:
    return {key.lower(): value for key, value in headers.items()} if headers else {}


def send(url: str, data: bytes | None = None, headers: dict[str, str] | None = None) -> Response:
    request = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with _opener.open(request, timeout=TIMEOUT_S) as answer:
            return Response(answer.status, _lower_keys(answer.headers), answer.read())
    except urllib.error.HTTPError as exc:
        return Response(exc.code, _lower_keys(exc.headers), exc.read() or b"")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        host = urlparse(url).netloc or url
        raise DownloadsError(f"Sem resposta de {host}.", 503) from exc


def number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if value >= 0 else None


def integer(value) -> int | None:
    found = number(value)
    if found is None and isinstance(value, str) and value.isdigit():
        return int(value)
    return int(found) if found is not None else None


def eta_from(total: int | None, downloaded: int | None, speed: float | None) -> int | None:
    if not total or downloaded is None or not speed:
        return None
    return int(max(total - downloaded, 0) / speed)


def normal_url(value: str, default_path: str = "") -> str:
    url = (value or "").strip().rstrip("/")
    if not url.startswith(URL_SCHEMES):
        raise DownloadsError("O endereço começa com http:// ou https://", 400)
    if default_path and not urlparse(url).path:
        url += default_path
    return url


class Connector:
    kind: ClassVar[str] = ""
    title: ClassVar[str] = ""
    fields: ClassVar[tuple[Field, ...]] = ()
    default_path: ClassVar[str] = ""

    def __init__(self, source_id: str, values: dict) -> None:
        self.id = source_id
        self.values = {field.name: str(values.get(field.name) or "").strip() for field in self.fields}
        self.values["url"] = normal_url(self.values.get("url", ""), self.default_path)
        self.name = self.values.get("name") or self.title

    @property
    def url(self) -> str:
        return self.values["url"]

    @classmethod
    def validate(cls, values: dict) -> None:
        for field in cls.fields:
            if field.required and not str(values.get(field.name) or "").strip():
                raise DownloadsError(f"Preencha o campo {field.label}.", 400)

    @classmethod
    def from_values(cls, source_id: str, values: dict) -> Connector:
        cls.validate(values)
        return cls(source_id, values)

    @classmethod
    def create(cls, source_id: str, values: dict) -> Connector:
        connector = cls.from_values(source_id, values)
        connector.transfers()
        return connector

    @classmethod
    def from_config(cls, data: dict) -> Connector:
        return cls(str(data["id"]), data)

    def to_config(self) -> dict:
        return {"id": self.id, "kind": self.kind, **{key: value for key, value in self.values.items() if value}}

    def download(self, native_id: str, title: str, state: str) -> Download:
        return Download(id=f"{self.id}:{native_id}", title=title, state=state, source=self.id, source_name=self.name)

    def transfers(self) -> list[Download]:
        raise NotImplementedError

    def pause(self, native_id: str) -> None:
        raise NotImplementedError

    def resume(self, native_id: str) -> None:
        raise NotImplementedError

    def remove(self, native_id: str) -> None:
        raise NotImplementedError
