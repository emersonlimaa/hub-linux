from __future__ import annotations

import json
import urllib.error
import urllib.request
from urllib.parse import urlparse

PING_TIMEOUT_S = 3
CHAT_TIMEOUT_S = 300
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class OllamaUnavailable(Exception):
    pass


def is_local(url: str) -> bool:
    return (urlparse(url).hostname or "") in LOCAL_HOSTS


class Ollama:
    def __init__(self, url: str) -> None:
        self.url = url.rstrip("/")
        self._reachable = False

    def _request(self, path: str, body: dict | None, timeout: float) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.url + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with _opener.open(request, timeout=timeout) as response:
                answer = json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as exc:
            raise OllamaUnavailable(f"o Ollama em {self.url} respondeu {exc.code}: {_error_text(exc)}") from exc
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise OllamaUnavailable(f"sem resposta do Ollama em {self.url}") from exc
        return answer if isinstance(answer, dict) else {}

    def ping(self) -> None:
        if not self._reachable:
            self._request("/api/version", None, PING_TIMEOUT_S)
            self._reachable = True

    def models(self) -> list[str]:
        answer = self._request("/api/tags", None, PING_TIMEOUT_S)
        return [str(model.get("name")) for model in answer.get("models") or [] if isinstance(model, dict)]

    def __call__(self, path: str, body: dict) -> dict:
        self.ping()
        return self._request(path, body, CHAT_TIMEOUT_S)


def _error_text(error: urllib.error.HTTPError) -> str:
    try:
        return str(json.loads(error.read() or b"{}").get("error") or error.reason)
    except (ValueError, OSError, AttributeError):
        return str(error.reason)
