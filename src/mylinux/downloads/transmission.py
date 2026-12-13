from __future__ import annotations

import base64
import json
import os

from mylinux.downloads.base import (COMPLETED, FAILED, NAME_FIELD, PASSWORD_FIELD, PAUSED, QUEUED, RUNNING, USER_FIELD,
                                    Connector, Download, DownloadsError, integer, number, send, url_field)

RPC_PATH = "/transmission/rpc"
SESSION_HEADER = "X-Transmission-Session-Id"
FIELDS = ["hashString", "name", "status", "percentDone", "rateDownload", "eta", "sizeWhenDone", "leftUntilDone",
          "downloadDir", "error", "errorString"]
STOPPED, CHECK_WAIT, CHECKING, DOWNLOAD_WAIT, DOWNLOADING, SEED_WAIT, SEEDING = range(7)
LOCAL_ERROR = 3


def _state(status: int | None, fraction: float | None, error: int | None) -> str:
    if error == LOCAL_ERROR:
        return FAILED
    if status in (SEED_WAIT, SEEDING):
        return COMPLETED
    if status in (DOWNLOADING, CHECKING):
        return RUNNING
    if status in (CHECK_WAIT, DOWNLOAD_WAIT):
        return QUEUED
    return COMPLETED if fraction is not None and fraction >= 1 else PAUSED


def _message(state: str, status: int | None, torrent: dict) -> str | None:
    if state == FAILED:
        return str(torrent.get("errorString") or "") or "O Transmission deu erro neste torrent."
    if status == SEEDING:
        return "Semeando"
    if status == CHECKING:
        return "Conferindo os arquivos"
    return None


class Transmission(Connector):
    kind = "transmission"
    title = "Transmission"
    fields = (NAME_FIELD, url_field("http://127.0.0.1:9091"), USER_FIELD, PASSWORD_FIELD)
    default_path = RPC_PATH

    def __init__(self, source_id: str, values: dict) -> None:
        super().__init__(source_id, values)
        self._session = ""

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        user = self.values.get("user")
        if user:
            token = base64.b64encode(f"{user}:{self.values.get('password', '')}".encode()).decode()
            headers["Authorization"] = f"Basic {token}"
        if self._session:
            headers[SESSION_HEADER] = self._session
        return headers

    def _rpc(self, method: str, arguments: dict) -> dict:
        body = json.dumps({"method": method, "arguments": arguments}).encode()
        response = send(self.url, body, self._headers())
        if response.status == 409:
            self._session = response.headers.get(SESSION_HEADER.lower(), "")
            response = send(self.url, body, self._headers())
        if response.status == 401:
            raise DownloadsError("O Transmission recusou o usuário ou a senha.", 401)
        if response.status == 403:
            raise DownloadsError("O Transmission não aceita pedidos deste PC. Confira a lista de endereços permitidos.", 403)
        if response.status != 200:
            raise DownloadsError(f"O Transmission respondeu {response.status}.")
        answer = response.json()
        if not isinstance(answer, dict) or answer.get("result") != "success":
            result = answer.get("result") if isinstance(answer, dict) else None
            raise DownloadsError(f"O Transmission recusou o pedido: {result or 'sem detalhe'}.")
        arguments = answer.get("arguments")
        return arguments if isinstance(arguments, dict) else {}

    def transfers(self) -> list[Download]:
        torrents = self._rpc("torrent-get", {"fields": FIELDS}).get("torrents") or []
        return [self._download(torrent) for torrent in torrents if isinstance(torrent, dict) and torrent.get("hashString")]

    def _download(self, torrent: dict) -> Download:
        status = integer(torrent.get("status"))
        fraction = number(torrent.get("percentDone"))
        state = _state(status, fraction, integer(torrent.get("error")))
        native_id = str(torrent["hashString"])
        name = str(torrent.get("name") or native_id)
        download = self.download(native_id, name, state)
        total, left = integer(torrent.get("sizeWhenDone")), integer(torrent.get("leftUntilDone"))
        download.fraction = min(fraction, 1.0) if fraction is not None else None
        download.total = total or None
        download.downloaded = max(total - left, 0) if total is not None and left is not None else None
        if state == RUNNING:
            download.speed = number(torrent.get("rateDownload"))
            download.eta = integer(torrent.get("eta"))
        download.message = _message(state, status, torrent)
        download.folder = str(torrent.get("downloadDir") or "") or None
        download.path = os.path.join(download.folder, name) if download.folder else None
        return download

    def pause(self, native_id: str) -> None:
        self._rpc("torrent-stop", {"ids": [native_id]})

    def resume(self, native_id: str) -> None:
        self._rpc("torrent-start", {"ids": [native_id]})

    def remove(self, native_id: str) -> None:
        self._rpc("torrent-remove", {"ids": [native_id], "delete-local-data": False})
