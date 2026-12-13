from __future__ import annotations

from urllib.parse import urlencode

from mylinux.downloads.base import (COMPLETED, FAILED, NAME_FIELD, PASSWORD_FIELD, PAUSED, QUEUED, RUNNING, USER_FIELD,
                                    Connector, Download, DownloadsError, Response, integer, number, send, url_field)

INFINITE_ETA = 8_640_000
SEEDING = "Semeando"

STATES = {
    "downloading": RUNNING, "forcedDL": RUNNING, "metaDL": RUNNING, "forcedMetaDL": RUNNING, "stalledDL": RUNNING,
    "allocating": RUNNING, "checkingDL": RUNNING, "moving": RUNNING,
    "queuedDL": QUEUED, "checkingResumeData": QUEUED,
    "pausedDL": PAUSED, "stoppedDL": PAUSED,
    "uploading": COMPLETED, "forcedUP": COMPLETED, "stalledUP": COMPLETED, "queuedUP": COMPLETED,
    "checkingUP": COMPLETED, "pausedUP": COMPLETED, "stoppedUP": COMPLETED,
    "error": FAILED, "missingFiles": FAILED,
}
SEEDING_STATES = frozenset({"uploading", "forcedUP", "stalledUP"})
MESSAGES = {"error": "O qBittorrent deu erro neste torrent.", "missingFiles": "Os arquivos sumiram da pasta."}
DENIED = (401, 403)


def _check(response: Response) -> Response:
    if response.status != 200:
        raise DownloadsError(f"O qBittorrent respondeu {response.status}.")
    return response


class QBittorrent(Connector):
    kind = "qbittorrent"
    title = "qBittorrent"
    fields = (NAME_FIELD, url_field("http://127.0.0.1:8080"), USER_FIELD, PASSWORD_FIELD)

    def __init__(self, source_id: str, values: dict) -> None:
        super().__init__(source_id, values)
        self._cookie = ""

    def _send(self, path: str, form: dict | None = None) -> Response:
        headers = {"Referer": self.url}
        if self._cookie:
            headers["Cookie"] = self._cookie
        data = None
        if form is not None:
            data = urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        return send(self.url + path, data, headers)

    def _login(self) -> None:
        response = self._send("/api/v2/auth/login",
                              {"username": self.values.get("user", ""), "password": self.values.get("password", "")})
        if response.status == 403:
            raise DownloadsError("O qBittorrent bloqueou este PC depois de muitas tentativas. Espere um pouco.", 403)
        if response.status != 200 or response.body.strip() != b"Ok.":
            raise DownloadsError("O qBittorrent recusou o usuário ou a senha.", 401)
        self._cookie = response.headers.get("set-cookie", "").split(";", 1)[0]

    def _call(self, path: str, form: dict | None = None) -> Response:
        response = self._send(path, form)
        if response.status in DENIED:
            self._login()
            response = self._send(path, form)
        if response.status in DENIED:
            raise DownloadsError("O qBittorrent recusou o acesso. Confira o usuário e a senha.", 401)
        return response

    def transfers(self) -> list[Download]:
        torrents = _check(self._call("/api/v2/torrents/info")).json()
        if not isinstance(torrents, list):
            raise DownloadsError("O qBittorrent respondeu num formato inesperado.")
        return [self._download(torrent) for torrent in torrents if isinstance(torrent, dict) and torrent.get("hash")]

    def _download(self, torrent: dict) -> Download:
        raw_state = str(torrent.get("state") or "")
        native_id = str(torrent["hash"])
        download = self.download(native_id, str(torrent.get("name") or native_id), STATES.get(raw_state, QUEUED))
        progress = number(torrent.get("progress"))
        download.fraction = min(progress, 1.0) if progress is not None else None
        download.total = integer(torrent.get("size")) or integer(torrent.get("total_size"))
        download.downloaded = integer(torrent.get("completed"))
        if download.state == RUNNING:
            download.speed = number(torrent.get("dlspeed"))
            eta = integer(torrent.get("eta"))
            download.eta = eta if eta is not None and eta < INFINITE_ETA else None
        download.message = MESSAGES.get(raw_state) or (SEEDING if raw_state in SEEDING_STATES else None)
        download.folder = str(torrent.get("save_path") or "") or None
        download.path = str(torrent.get("content_path") or "") or None
        return download

    def _command(self, names: tuple[str, ...], native_id: str) -> None:
        for name in names:
            response = self._call(f"/api/v2/torrents/{name}", {"hashes": native_id})
            if response.status != 404:
                _check(response)
                return
        raise DownloadsError("Esta versão do qBittorrent não aceitou o pedido.")

    def pause(self, native_id: str) -> None:
        self._command(("stop", "pause"), native_id)

    def resume(self, native_id: str) -> None:
        self._command(("start", "resume"), native_id)

    def remove(self, native_id: str) -> None:
        _check(self._call("/api/v2/torrents/delete", {"hashes": native_id, "deleteFiles": "false"}))
