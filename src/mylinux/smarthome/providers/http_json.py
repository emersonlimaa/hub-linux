from __future__ import annotations

import http.client
import json
import ssl
import urllib.error
import urllib.request

from mylinux.smarthome.providers.base import SmartHomeError

TIMEOUT_S = 5.0


class HttpStatusError(SmartHomeError):
    def __init__(self, code: int, source: str) -> None:
        super().__init__(f"Erro HTTP {code} {source}.")
        self.code = code


def unreachable_message(source: str) -> str:
    return f"Sem resposta {source}. Confira o endereço e a rede."


def unexpected_message(source: str) -> str:
    return f"Resposta inesperada {source}."


def request(method: str, url: str, *, source: str, body: bytes | None = None,
            headers: dict[str, str] | None = None) -> bytes:
    prepared = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(prepared, timeout=TIMEOUT_S) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise HttpStatusError(error.code, source) from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, ssl.SSLCertVerificationError):
            raise SmartHomeError(f"Certificado não confiável {source}.") from None
        raise SmartHomeError(unreachable_message(source)) from None
    except (OSError, ValueError, http.client.HTTPException):
        raise SmartHomeError(unreachable_message(source)) from None


def request_json(method: str, url: str, *, source: str, payload: object = None,
                 headers: dict[str, str] | None = None) -> object:
    body = None if payload is None else json.dumps(payload).encode()
    sent = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        sent["Content-Type"] = "application/json"
    return parsed_json(request(method, url, source=source, body=body, headers=sent), source)


def parsed_json(raw: bytes, source: str) -> object:
    if not raw.strip():
        return None
    try:
        return json.loads(raw)
    except ValueError:
        raise SmartHomeError(unexpected_message(source)) from None
