import base64
import json
import os
import socket
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import pytest

from mylinux.downloads import config, control, source, text, watch
from mylinux.downloads.aria2 import Aria2
from mylinux.downloads.base import (CANCELED, COMPLETED, FAILED, PAUSE, PAUSED, QUEUED, REMOVE, RESUME, RUNNING,
                                    Download, DownloadsError)
from mylinux.downloads.qbittorrent import QBittorrent
from mylinux.downloads.transmission import Transmission


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        status, headers, payload = self.server.respond(self.command, self.path, self.headers, body)
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = _answer
    do_POST = _answer


@pytest.fixture
def serve():
    servers = []

    def start(respond):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.respond = respond
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_address[1]}"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def closed_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class FakeQBittorrent:
    def __init__(self, legacy=False):
        self.legacy = legacy
        self.sid = "first"
        self.logins = 0
        self.commands = []
        self.torrents = [
            {"hash": "aaa", "name": "Ubuntu ISO", "state": "downloading", "progress": 0.3075, "size": 40_000_000,
             "completed": 12_300_000, "dlspeed": 2_100_000, "eta": 14, "save_path": "/data/isos",
             "content_path": "/data/isos/ubuntu.iso"},
            {"hash": "bbb", "name": "Paused", "state": "stoppedDL", "progress": 0.5, "size": 10, "completed": 5,
             "dlspeed": 0, "eta": 8640000},
            {"hash": "ccc", "name": "Seeding", "state": "stalledUP", "progress": 1, "size": 1000, "completed": 1000},
            {"hash": "ddd", "name": "Broken", "state": "missingFiles", "progress": 0.1, "size": 1000},
            {"hash": "eee", "name": "Waiting", "state": "queuedDL", "progress": 0, "size": 5_000_000, "completed": 0},
        ]

    def __call__(self, method, path, headers, body):
        form = {key: values[0] for key, values in parse_qs(body.decode()).items()}
        if path == "/api/v2/auth/login":
            self.logins += 1
            if form == {"username": "admin", "password": "secret"}:
                return 200, {"Set-Cookie": f"SID={self.sid}; HttpOnly; path=/"}, b"Ok."
            return 200, {}, b"Fails."
        if headers.get("Cookie") != f"SID={self.sid}":
            return 403, {}, b"Forbidden"
        if path == "/api/v2/torrents/info":
            return 200, {"Content-Type": "application/json"}, self.torrents
        name = path.rsplit("/", 1)[-1]
        if self.legacy and name in ("stop", "start"):
            return 404, {}, b"Not Found"
        self.commands.append((name, form))
        return 200, {}, b""


def test_qbittorrent_logs_in_lists_and_controls(serve):
    fake = FakeQBittorrent()
    url = serve(fake)
    qbit = QBittorrent.create("qb", {"url": url + "/", "user": "admin", "password": "secret", "name": "NAS"})
    found = {download.title: download for download in qbit.transfers()}
    assert fake.logins == 1
    ubuntu = found["Ubuntu ISO"]
    assert (ubuntu.id, ubuntu.state, ubuntu.source, ubuntu.source_name) == ("qb:aaa", RUNNING, "qb", "NAS")
    assert ubuntu.total == 40_000_000 and ubuntu.downloaded == 12_300_000 and ubuntu.eta == 14
    assert ubuntu.folder == "/data/isos" and ubuntu.path == "/data/isos/ubuntu.iso"
    assert ubuntu.actions == (PAUSE, REMOVE)
    assert found["Paused"].state == PAUSED and found["Paused"].eta is None and found["Paused"].actions == (RESUME, REMOVE)
    assert found["Seeding"].state == COMPLETED and found["Seeding"].message == "Semeando"
    assert found["Broken"].state == FAILED and found["Waiting"].state == QUEUED

    fake.sid = "second"
    qbit.pause("aaa")
    assert fake.logins == 2
    qbit.resume("bbb")
    qbit.remove("ccc")
    assert fake.commands == [("stop", {"hashes": "aaa"}), ("start", {"hashes": "bbb"}),
                             ("delete", {"hashes": "ccc", "deleteFiles": "false"})]


def test_qbittorrent_before_version_5_pauses_and_resumes(serve):
    fake = FakeQBittorrent(legacy=True)
    qbit = QBittorrent.from_values("qb", {"url": serve(fake), "user": "admin", "password": "secret"})
    qbit.pause("aaa")
    qbit.resume("aaa")
    assert [name for name, _ in fake.commands] == ["pause", "resume"]


def test_qbittorrent_wrong_password(serve):
    qbit = QBittorrent.from_values("qb", {"url": serve(FakeQBittorrent()), "user": "admin", "password": "nope"})
    with pytest.raises(DownloadsError) as refused:
        qbit.transfers()
    assert refused.value.status == 401 and "senha" in refused.value.message


class FakeTransmission:
    def __init__(self):
        self.calls = []
        self.handshakes = 0

    def __call__(self, method, path, headers, body):
        if path != "/transmission/rpc":
            return 404, {}, b""
        expected = "Basic " + base64.b64encode(b"tr:pw").decode()
        if headers.get("Authorization") != expected:
            return 401, {}, b"Unauthorized"
        if headers.get("X-Transmission-Session-Id") != "session-1":
            self.handshakes += 1
            return 409, {"X-Transmission-Session-Id": "session-1"}, b""
        request = json.loads(body)
        self.calls.append(request)
        if request["method"] != "torrent-get":
            return 200, {}, {"result": "success", "arguments": {}}
        torrents = [
            {"hashString": "h1", "name": "Movie", "status": 4, "percentDone": 0.5, "rateDownload": 1000, "eta": 60,
             "sizeWhenDone": 2000, "leftUntilDone": 1000, "downloadDir": "/srv", "error": 0, "errorString": ""},
            {"hashString": "h2", "name": "Stopped", "status": 0, "percentDone": 0.2, "eta": -1, "sizeWhenDone": 10,
             "leftUntilDone": 8, "error": 0},
            {"hashString": "h3", "name": "Done", "status": 0, "percentDone": 1.0, "sizeWhenDone": 10, "leftUntilDone": 0},
            {"hashString": "h4", "name": "Seed", "status": 6, "percentDone": 1.0, "sizeWhenDone": 10, "leftUntilDone": 0},
            {"hashString": "h5", "name": "Disk", "status": 0, "percentDone": 0.3, "error": 3, "errorString": "No space"},
            {"hashString": "h6", "name": "Next", "status": 3, "percentDone": 0.0, "sizeWhenDone": 10, "leftUntilDone": 10},
        ]
        return 200, {}, {"result": "success", "arguments": {"torrents": torrents}}


def test_transmission_session_handshake_and_mapping(serve):
    fake = FakeTransmission()
    url = serve(fake)
    transmission = Transmission.create("tr", {"url": url, "user": "tr", "password": "pw"})
    assert transmission.url == url + "/transmission/rpc"
    found = {download.title: download for download in transmission.transfers()}
    assert fake.handshakes == 1
    movie = found["Movie"]
    assert (movie.state, movie.downloaded, movie.total, movie.speed, movie.eta) == (RUNNING, 1000, 2000, 1000.0, 60)
    assert movie.path == "/srv/Movie"
    assert found["Stopped"].state == PAUSED and found["Stopped"].eta is None
    assert found["Done"].state == COMPLETED
    assert found["Seed"].state == COMPLETED and found["Seed"].message == "Semeando"
    assert found["Disk"].state == FAILED and found["Disk"].message == "No space"
    assert found["Next"].state == QUEUED
    transmission.pause("h1")
    transmission.resume("h2")
    transmission.remove("h3")
    assert [(call["method"], call["arguments"]) for call in fake.calls[-3:]] == [
        ("torrent-stop", {"ids": ["h1"]}),
        ("torrent-start", {"ids": ["h2"]}),
        ("torrent-remove", {"ids": ["h3"], "delete-local-data": False}),
    ]


def test_transmission_wrong_credentials(serve):
    transmission = Transmission.from_values("tr", {"url": serve(FakeTransmission()), "user": "tr", "password": "x"})
    with pytest.raises(DownloadsError) as refused:
        transmission.transfers()
    assert refused.value.status == 401


class FakeAria2:
    def __init__(self):
        self.calls = []
        self.status = {"g1": "active", "g4": "complete"}

    def __call__(self, method, path, headers, body):
        request = json.loads(body)
        params = request["params"]
        if not params or params[0] != "token:tok":
            return 400, {}, {"jsonrpc": "2.0", "id": request["id"], "error": {"code": 1, "message": "Unauthorized"}}
        name, args = request["method"], params[1:]
        self.calls.append((name, args))
        results = {
            "aria2.tellActive": [{"gid": "g1", "status": "active", "totalLength": "1000", "completedLength": "250",
                                  "downloadSpeed": "50", "dir": "/dl", "files": [{"path": "/dl/file.zip"}]}],
            "aria2.tellWaiting": [
                {"gid": "g2", "status": "waiting", "totalLength": "0", "completedLength": "0", "downloadSpeed": "0",
                 "files": [{"path": "", "uris": [{"uri": "https://example.com/files/big.iso"}]}]},
                {"gid": "g3", "status": "paused", "totalLength": "10", "completedLength": "5",
                 "bittorrent": {"info": {"name": "Torrent name"}}},
            ],
            "aria2.tellStopped": [
                {"gid": "g4", "status": "complete", "totalLength": "0", "completedLength": "0"},
                {"gid": "g5", "status": "error", "errorMessage": "Not found", "totalLength": "0", "completedLength": "0"},
                {"gid": "g6", "status": "removed", "totalLength": "0", "completedLength": "0"},
            ],
        }
        if name == "aria2.tellStatus":
            results[name] = {"status": self.status.get(args[0], "complete")}
        return 200, {}, {"jsonrpc": "2.0", "id": request["id"], "result": results.get(name, "OK")}


def test_aria2_lists_and_controls(serve):
    fake = FakeAria2()
    url = serve(fake)
    aria2 = Aria2.create("ar", {"url": url, "secret": "tok"})
    assert aria2.url == url + "/jsonrpc"
    found = {download.native_id: download for download in aria2.transfers()}
    first = found["g1"]
    assert (first.title, first.state, first.fraction, first.speed, first.eta) == ("file.zip", RUNNING, 0.25, 50.0, 15)
    assert first.path == "/dl/file.zip"
    assert found["g2"].title == "big.iso" and found["g2"].state == QUEUED and found["g2"].total is None
    assert found["g3"].title == "Torrent name" and found["g3"].state == PAUSED
    assert found["g4"].state == COMPLETED and found["g4"].fraction == 1.0
    assert found["g5"].state == FAILED and found["g5"].message == "Not found"
    assert found["g6"].state == CANCELED and found["g6"].actions == (REMOVE,)
    aria2.pause("g1")
    aria2.resume("g3")
    aria2.remove("g1")
    aria2.remove("g4")
    controls = [call for call in fake.calls if not call[0].startswith("aria2.tell")]
    assert controls == [("aria2.pause", ["g1"]), ("aria2.unpause", ["g3"]), ("aria2.remove", ["g1"]),
                        ("aria2.removeDownloadResult", ["g4"])]


def test_aria2_wrong_secret(serve):
    aria2 = Aria2.from_values("ar", {"url": serve(FakeAria2()), "secret": "wrong"})
    with pytest.raises(DownloadsError) as refused:
        aria2.transfers()
    assert refused.value.status == 401 and "rpc-secret" in refused.value.message


def test_fields_are_checked_before_connecting():
    with pytest.raises(DownloadsError) as missing:
        QBittorrent.from_values("qb", {"user": "x"})
    assert missing.value.status == 400
    with pytest.raises(DownloadsError, match="http"):
        Aria2.from_values("ar", {"url": "192.0.2.4:6800"})
    with pytest.raises(DownloadsError) as unknown:
        config.connector_class("unknown")
    assert unknown.value.status == 400


def test_config_add_check_and_remove_in_a_private_file(tmp_path, serve):
    path = tmp_path / "config" / "downloads.json"
    url = serve(FakeQBittorrent())
    values = {"url": url, "user": "admin", "password": "secret", "name": "NAS"}
    assert config.check("qbittorrent", values) == 5
    with pytest.raises(DownloadsError):
        config.add("qbittorrent", {**values, "password": "nope"}, path)
    assert not path.exists()
    added = config.add("qbittorrent", values, path)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    saved = json.loads(path.read_text())
    assert saved == {"sources": [{"id": added.id, "kind": "qbittorrent", "name": "NAS", "url": url, "user": "admin",
                                  "password": "secret"}]}
    loaded = config.load(path)
    assert [(connector.id, connector.name) for connector in loaded] == [(added.id, "NAS")]
    assert config.remove(added.id, path) and not config.remove(added.id, path)
    assert config.load(path) == [] and stat.S_IMODE(os.stat(path).st_mode) == 0o600


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_reader_merges_sources_and_waits_before_retrying_one_that_is_down(tmp_path, serve):
    path = tmp_path / "downloads.json"
    qbit = QBittorrent.from_values("qb", {"url": serve(FakeQBittorrent()), "user": "admin", "password": "secret"})
    aria2 = Aria2.from_values("ar", {"url": serve(FakeAria2()), "secret": "tok"})
    down = Transmission.from_values("tr", {"url": f"http://127.0.0.1:{closed_port()}", "name": "Servidor"})
    config.save([qbit, aria2, down], path)
    clock = Clock()
    reader = source.Reader(path, clock=clock)
    snapshot = reader.read()
    assert snapshot.configured
    assert [status.online for status in snapshot.sources] == [True, True, False]
    assert snapshot.sources[2].error.startswith("Sem resposta de 127.0.0.1")
    assert snapshot.sources[0].count == 5 and snapshot.sources[2].name == "Servidor"
    states = [download.state for download in snapshot.downloads]
    assert states == sorted(states, key=lambda state: source.ORDER.get(state, 3))
    assert {download.source for download in snapshot.running} == {"qb", "ar"}

    calls = []
    connector = reader.connector("tr")
    original = connector.transfers
    connector.transfers = lambda: calls.append(1) or original()
    clock.now = source.RETRY_AFTER_S - 1
    reader.read()
    assert calls == []
    clock.now = source.RETRY_AFTER_S + 1
    reader.read()
    assert calls == [1]

    same = reader.connector("qb")
    reader.reload()
    assert reader.connector("qb") is same
    assert reader.connector("nope") is None


def test_reader_without_sources(tmp_path):
    snapshot = source.Reader(tmp_path / "none.json").read()
    assert not snapshot.configured and snapshot.downloads == []
    assert source.summary(snapshot) == {"running": 0, "queued": 0, "speed": 0, "fraction": None}


def download(native_id, state, **extra):
    return Download(id=f"qb:{native_id}", title=f"Arquivo {native_id}", state=state, source="qb",
                    source_name="qBittorrent", **extra)


RUNNING_ONE = download("1", RUNNING, fraction=0.3075, downloaded=12_300_000, total=40_000_000, speed=2_100_000.0, eta=14)


def test_summary_for_the_bar():
    two = download("2", RUNNING, fraction=0.5, downloaded=10_000_000, total=20_000_000, speed=1_000_000.0)
    snapshot = source.Snapshot([RUNNING_ONE, two, download("3", QUEUED), download("4", PAUSED)])
    assert source.summary(snapshot) == {"running": 2, "queued": 1, "speed": 3_100_000, "fraction": round(22.3 / 60, 3)}
    unsized = download("5", RUNNING, fraction=0.9, speed=1024.0)
    data = source.summary(source.Snapshot([RUNNING_ONE, two, unsized]))
    assert data["running"] == 3 and data["speed"] == 3_101_024
    assert data["fraction"] == round((0.3075 + 0.5 + 0.9) / 3, 3)


def test_numbers_in_portuguese():
    assert text.size_text(12_345_678) == "12,3 MB"
    assert text.size_text(999) == "999 B" and text.size_text(456_789) == "457 KB" and text.size_text(1.25e9) == "1,2 GB"
    assert text.speed_text(2_100_000) == "2,1 MB/s" and text.speed_text(0) == ""
    assert text.clock_text(14) == "0:14" and text.clock_text(3723) == "1:02:03"
    assert text.progress_line(RUNNING_ONE) == "12,3 MB de 40,0 MB · 2,1 MB/s · falta 0:14"
    assert text.progress_line(download("x", RUNNING)) == "Começando…"
    assert text.progress_line(download("x", RUNNING, fraction=0.42)) == "42%"
    assert text.progress_line(download("x", QUEUED, total=5_000_000)) == "Na fila · 5,0 MB"
    assert text.progress_line(download("x", PAUSED, downloaded=5, total=10)) == "Pausado · 5 B de 10 B"
    assert text.progress_line(download("x", COMPLETED, total=1000)) == "Concluído · 1 KB"
    assert text.progress_line(download("x", COMPLETED, message="Semeando")) == "Semeando"
    assert text.progress_line(download("x", FAILED)) == "Deu erro"
    assert text.progress_line(download("x", CANCELED)) == "Cancelado"


def test_phone_view_and_actions(tmp_path, serve):
    path = tmp_path / "downloads.json"
    fake = FakeQBittorrent()
    config.save([QBittorrent.from_values("qb", {"url": serve(fake), "user": "admin", "password": "secret"})], path)
    reader = source.Reader(path)
    view = control.view(reader.read())
    assert view["counts"] == {"downloading": 1, "queue": 1, "paused": 1, "failed": 1, "canceled": 0, "completed": 1}
    assert view["remaining"] == 27_700_000 + 5 + 5_000_000 and view["unsized"] == 0
    assert view["speed"] == 2_100_000
    assert [item["id"] for item in view["downloading_now"]] == ["qb:aaa"]
    assert [item["id"] for item in view["queue"]] == ["qb:eee", "qb:bbb"]
    assert [item["id"] for item in view["finished"]] == ["qb:ccc", "qb:ddd"]
    assert view["downloading"][0] == {
        "id": "qb:aaa", "title": "Ubuntu ISO", "source": "qb", "source_name": "qBittorrent", "state": RUNNING,
        "fraction": 0.3075, "downloaded": 12_300_000, "total": 40_000_000, "remaining": 27_700_000,
        "speed": 2_100_000.0, "eta": 14, "message": None, "actions": [PAUSE, REMOVE],
    }
    assert view["sources"] == [{"id": "qb", "name": "qBittorrent", "kind": "qbittorrent", "url": view["sources"][0]["url"],
                                "online": True, "error": None, "count": 5}]
    assert control.act(reader, PAUSE, "qb:aaa") == "Download pausado"
    assert fake.commands[-1] == ("stop", {"hashes": "aaa"})
    for action, item_id, status in (("cancel", "qb:aaa", 400), (PAUSE, "aaa", 400), (PAUSE, "gone:aaa", 404)):
        with pytest.raises(DownloadsError) as refused:
            control.act(reader, action, item_id)
        assert refused.value.status == status


def test_bar_cache_writes_on_change_and_beats_while_running(tmp_path):
    cache = watch.BarCache(tmp_path / "downloads.json")
    idle = {"running": 0, "queued": 0, "speed": 0, "fraction": None}
    busy = {**idle, "running": 1, "speed": 1000}
    assert cache.update(idle, 100.0)
    assert not cache.update(idle, 200.0)
    assert cache.update(busy, 201.0)
    assert not cache.update(busy, 205.0)
    assert cache.update(busy, 211.5)
    written = json.loads((tmp_path / "downloads.json").read_text(encoding="utf-8"))
    assert written == {**busy, "updated": 211.5}
    assert [p.name for p in tmp_path.iterdir()] == ["downloads.json"]


def test_watcher_writes_the_bar_summary(tmp_path):
    class FixedReader:
        def read(self):
            return source.Snapshot([RUNNING_ONE])

    watcher = watch.DownloadsWatcher(FixedReader(), watch.BarCache(tmp_path / "downloads.json"))
    watcher.update()
    written = json.loads((tmp_path / "downloads.json").read_text())
    assert written["running"] == 1 and written["speed"] == 2_100_000 and "updated" in written


def test_service_stays_on_with_the_bar_module(monkeypatch):
    import mylinux.downloads as downloads
    from mylinux.bar import model

    monkeypatch.setattr("mylinux.shell.installed_version", lambda: 6)
    saved = {"modules": [{"type": "downloads", "enabled": True, "box": "right", "options": {}}]}
    monkeypatch.setattr(model.shell, "read_json", lambda key, fallback: saved)
    assert downloads.needs_service()
    saved["modules"][0]["enabled"] = False
    assert not downloads.needs_service()
    monkeypatch.setattr("mylinux.shell.installed_version", lambda: None)
    saved["modules"][0]["enabled"] = True
    assert not downloads.needs_service()


def gtk_ready():
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk

    Adw.init()
    if Gdk.Display.get_default() is None:
        pytest.skip("sem tela")


def test_page_lists_the_groups_and_updates_in_place(tmp_path):
    gtk_ready()
    from mylinux.downloads.page import INTRO, DownloadsPage

    page = DownloadsPage(window=None, config_path=tmp_path / "downloads.json")
    page.show(source.Snapshot())
    assert page.page.get_description() == INTRO
    assert not page.running.group.get_visible() and not page.sources.group.get_visible()

    folder = tmp_path / "isos"
    folder.mkdir()
    online = source.SourceStatus("qb", "NAS", "qbittorrent", "http://192.0.2.4:8080", True, None, 3)
    offline = source.SourceStatus("ar", "aria2", "aria2", "http://192.0.2.5:6800/jsonrpc", False, "Sem resposta", 0)
    first = Download(**{**RUNNING_ONE.__dict__, "folder": str(folder)})
    snapshot = source.Snapshot([first, download("2", PAUSED), download("4", FAILED, message="Erro no disco")],
                               [online, offline])
    page.show(snapshot)
    assert page.page.get_description() == ""
    assert page.running.group.get_title() == "Baixando (1)"
    row = page.running.rows["qb:1"]
    assert row.line.get_label() == "qBittorrent · 12,3 MB de 40,0 MB · 2,1 MB/s · falta 0:14"
    assert row.bar.get_visible() and row.bar.get_fraction() == pytest.approx(0.3075)
    assert row.open.get_sensitive() and row.toggle.get_icon_name() == "media-playback-pause-symbolic"
    paused = page.queued.rows["qb:2"]
    assert page.queued.group.get_title() == "Na fila (1)"
    assert paused.toggle.get_icon_name() == "media-playback-start-symbolic"
    failed = page.finished.rows["qb:4"]
    assert failed.line.has_css_class("error") and not failed.bar.get_visible() and not failed.toggle.get_visible()
    assert list(page.sources.rows) == ["qb", "ar"]
    assert "Sem resposta" in page.sources.rows["ar"].get_subtitle()
    assert "3 downloads" in page.sources.rows["qb"].get_subtitle()

    moved = Download(**{**first.__dict__, "fraction": 0.5, "downloaded": 20_000_000})
    page.show(source.Snapshot([moved], [online]))
    assert page.running.rows["qb:1"] is row
    assert row.line.get_label().startswith("qBittorrent · 20,0 MB de 40,0 MB")
    assert list(page.sources.rows) == ["qb"] and not page.queued.group.get_visible()


def test_row_buttons_send_the_action():
    gtk_ready()
    from mylinux.downloads.page import DownloadRow

    asked = []
    row = DownloadRow(lambda action, item: asked.append((action, item.id)))
    row.update(RUNNING_ONE)
    row.toggle.emit("clicked")
    row.remove.emit("clicked")
    row.update(download("2", PAUSED))
    row.toggle.emit("clicked")
    assert asked == [(PAUSE, "qb:1"), (REMOVE, "qb:1"), (RESUME, "qb:2")]


def test_source_form_fields_follow_the_kind(tmp_path):
    gtk_ready()
    from gi.repository import Adw

    from mylinux.downloads.page import SourceForm

    form = SourceForm(lambda message: None, lambda: None, tmp_path / "downloads.json")
    assert form.kind == "qbittorrent" and list(form.entries) == ["name", "url", "user", "password"]
    assert form.entries["url"].get_text() == "http://127.0.0.1:8080"
    assert isinstance(form.entries["password"], Adw.PasswordEntryRow)
    form.kind_row.set_selected(list(config.KINDS).index("aria2"))
    assert form.kind == "aria2" and list(form.entries) == ["name", "url", "secret"]
    form.entries["secret"].set_text("tok")
    assert form.values() == {"name": "", "url": "http://127.0.0.1:6800/jsonrpc", "secret": "tok"}
