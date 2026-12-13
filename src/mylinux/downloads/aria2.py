from __future__ import annotations

import json
import os

from mylinux.downloads.base import (CANCELED, COMPLETED, FAILED, NAME_FIELD, PAUSED, QUEUED, RUNNING, Connector, Download,
                                    DownloadsError, Field, eta_from, integer, number, send, url_field)

STATES = {"active": RUNNING, "waiting": QUEUED, "paused": PAUSED, "complete": COMPLETED, "error": FAILED,
          "removed": CANCELED}
STOPPED_STATUSES = frozenset({"complete", "error", "removed"})
KEYS = ["gid", "status", "totalLength", "completedLength", "downloadSpeed", "dir", "files", "errorMessage", "bittorrent"]
LIST_LIMIT = 100


def _first_file(entry: dict) -> dict:
    files = entry.get("files")
    return files[0] if isinstance(files, list) and files and isinstance(files[0], dict) else {}


def _title(entry: dict) -> str:
    torrent_name = ((entry.get("bittorrent") or {}).get("info") or {}).get("name")
    if torrent_name:
        return str(torrent_name)
    first = _first_file(entry)
    if first.get("path"):
        return os.path.basename(str(first["path"]))
    uris = first.get("uris") or []
    if uris and isinstance(uris[0], dict) and uris[0].get("uri"):
        return os.path.basename(str(uris[0]["uri"]).rstrip("/")) or str(uris[0]["uri"])
    return str(entry["gid"])


class Aria2(Connector):
    kind = "aria2"
    title = "aria2"
    fields = (NAME_FIELD, url_field("http://127.0.0.1:6800/jsonrpc"), Field("secret", "Segredo (rpc-secret)", secret=True))
    default_path = "/jsonrpc"

    def _call(self, method: str, *params):
        token = [f"token:{self.values['secret']}"] if self.values.get("secret") else []
        body = json.dumps({"jsonrpc": "2.0", "id": "mylinux", "method": method, "params": [*token, *params]}).encode()
        response = send(self.url, body, {"Content-Type": "application/json"})
        answer = response.json() if response.body else None
        error = answer.get("error") if isinstance(answer, dict) else None
        if isinstance(error, dict):
            message = str(error.get("message") or "")
            if message == "Unauthorized":
                raise DownloadsError("O aria2 recusou o segredo (rpc-secret).", 401)
            raise DownloadsError(f"O aria2 recusou o pedido: {message or 'sem detalhe'}.")
        if response.status != 200 or not isinstance(answer, dict):
            raise DownloadsError(f"O aria2 respondeu {response.status}.")
        return answer.get("result")

    def transfers(self) -> list[Download]:
        found = []
        for method, params in (("aria2.tellActive", (KEYS,)), ("aria2.tellWaiting", (0, LIST_LIMIT, KEYS)),
                               ("aria2.tellStopped", (0, LIST_LIMIT, KEYS))):
            entries = self._call(method, *params)
            found.extend(self._download(entry) for entry in entries or [] if isinstance(entry, dict) and entry.get("gid"))
        return found

    def _download(self, entry: dict) -> Download:
        state = STATES.get(str(entry.get("status") or ""), QUEUED)
        download = self.download(str(entry["gid"]), _title(entry), state)
        total, done = integer(entry.get("totalLength")), integer(entry.get("completedLength"))
        download.total = total or None
        download.downloaded = done
        if total and done is not None:
            download.fraction = min(done / total, 1.0)
        elif state == COMPLETED:
            download.fraction = 1.0
        if state == RUNNING:
            download.speed = number(integer(entry.get("downloadSpeed")))
            download.eta = eta_from(total, done, download.speed)
        if state == FAILED:
            download.message = str(entry.get("errorMessage") or "") or "O aria2 deu erro neste download."
        download.folder = str(entry.get("dir") or "") or None
        download.path = str(_first_file(entry).get("path") or "") or None
        return download

    def pause(self, native_id: str) -> None:
        self._call("aria2.pause", native_id)

    def resume(self, native_id: str) -> None:
        self._call("aria2.unpause", native_id)

    def remove(self, native_id: str) -> None:
        status = (self._call("aria2.tellStatus", native_id, ["status"]) or {}).get("status")
        self._call("aria2.removeDownloadResult" if status in STOPPED_STATUSES else "aria2.remove", native_id)
