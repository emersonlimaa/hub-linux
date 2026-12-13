import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from mylinux.servers import http_check, online, ssh_check
from mylinux.servers.health import Container, ServerStatus, Usage, down, uptime_text
from mylinux.servers.registry import HttpServer, MyLinuxServer, SshServer

REPORT = """0.42 0.30 0.25 1/345 6789
@@
MemTotal:        8000000 kB
MemFree:         1000000 kB
MemAvailable:    6000000 kB
@@
Filesystem     1024-blocks     Used Available Capacity Mounted on
/dev/sda1        100000000 25000000  75000000      25% /
@@
273600.55 1000000.00
@@
jellyfin\tjellyfin/jellyfin:latest\tUp 3 days
pihole\tpihole/pihole\tUp 3 days (healthy)
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeRun:
    def __init__(self, returncode=0, stdout="", stderr="", error: Exception | None = None) -> None:
        self.result = subprocess.CompletedProcess([], returncode, stdout, stderr)
        self.error = error
        self.calls = []

    def __call__(self, argv, **options):
        self.calls.append((argv, options))
        if self.error is not None:
            raise self.error
        return self.result


def test_the_ssh_command_is_fixed_and_cannot_take_options_from_the_host():
    server = SshServer("1", "NAS", "nas.lan", 2222, "admin", "~/.ssh/id_ed25519")
    argv = ssh_check.ssh_command(server)
    assert argv[:7] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-p", "2222"]
    assert argv[7:9] == ["-l", "admin"]
    assert argv[9] == "-i" and argv[10].endswith("/.ssh/id_ed25519") and not argv[10].startswith("~")
    assert argv[11:] == ["--", "nas.lan", ssh_check.REMOTE_SCRIPT]
    assert ssh_check.ssh_command(SshServer("2", "Pi", "[fe80::1]"))[-2] == "fe80::1"


def test_the_ssh_report_becomes_a_status():
    run = FakeRun(stdout=REPORT)
    status = ssh_check.check_ssh(SshServer("1", "NAS", "nas.lan"), run=run)
    assert status.is_on
    assert status.load == 0.42
    assert status.memory == Usage((8000000 - 6000000) * 1024, 8000000 * 1024)
    assert status.disk == Usage(25000000 * 1024, 100000000 * 1024)
    assert status.uptime == 273600
    assert status.containers == (
        Container("jellyfin", "jellyfin/jellyfin:latest", "Up 3 days"),
        Container("pihole", "pihole/pihole", "Up 3 days (healthy)"),
    )
    assert status.text == "Ligado há 3 dias · carga 0,42 · 2 contêineres"
    assert run.calls[0][1]["stdin"] == subprocess.DEVNULL and run.calls[0][1]["timeout"] == ssh_check.TIMEOUT_S


def test_a_partial_ssh_report_still_shows_what_it_has():
    status = ssh_check.status_from_report("1.50 1.00 0.50 1/2 3\n@@\n")
    assert status.is_on and status.load == 1.5
    assert status.memory is None and status.disk is None and status.uptime is None and status.containers == ()
    assert ssh_check.status_from_report("").text == "No ar"


@pytest.mark.parametrize(("stderr", "text"), [
    ("Host key verification failed.\n", "Chave do servidor desconhecida"),
    ("admin@nas.lan: Permission denied (publickey).\n", "Acesso negado"),
    ("ssh: connect to host nas.lan port 22: Connection timed out\n", "Sem resposta"),
    ("ssh: Could not resolve hostname nas.lan: Name or service not known\n", "Endereço não encontrado"),
    ("kex_exchange_identification: read: Connection reset by peer\n", "kex_exchange_identification"),
    ("", "O ssh saiu com o código 255"),
])
def test_ssh_failures_are_explained(stderr, text):
    status = ssh_check.check_ssh(SshServer("1", "NAS", "nas.lan"), run=FakeRun(255, "", stderr))
    assert not status.is_on
    assert status.text.startswith(text)


def test_ssh_missing_or_hanging():
    server = SshServer("1", "NAS", "nas.lan")
    assert "não está instalado" in ssh_check.check_ssh(server, run=FakeRun(error=FileNotFoundError())).text
    hanging = FakeRun(error=subprocess.TimeoutExpired("ssh", ssh_check.TIMEOUT_S))
    assert ssh_check.check_ssh(server, run=hanging).text == f"Sem resposta em {ssh_check.TIMEOUT_S} s"


class Site(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/moved":
            self.send_response(302)
            self.send_header("Location", "/ok")
        else:
            self.send_response({"/ok": 200, "/broken": 503}.get(self.path, 404))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_args) -> None:
        pass


@pytest.fixture()
def site():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def test_http_up_down_and_response_time(site):
    ticks = iter([10.0, 10.12])
    status = http_check.check_http(HttpServer("1", "Site", f"{site}/ok"), clock=lambda: next(ticks))
    assert status == ServerStatus("on", "Respondeu em 120 ms", response_ms=120, http_status=200)
    broken = http_check.check_http(HttpServer("2", "Site", f"{site}/broken"))
    assert not broken.is_on and broken.http_status == 503
    assert broken.text == "Respondeu 503 (esperava 200)"


def test_http_redirects_are_followed_unless_a_redirect_is_expected(site):
    assert http_check.check_http(HttpServer("1", "Site", f"{site}/moved")).http_status == 200
    kept = http_check.check_http(HttpServer("2", "Site", f"{site}/moved", expected_status=302))
    assert kept.is_on and kept.http_status == 302


def test_http_without_a_server():
    status = http_check.check_http(HttpServer("1", "Site", f"http://127.0.0.1:{free_port()}/"))
    assert status == down("Conexão recusada")


def test_check_all_runs_each_kind_and_survives_a_crash(monkeypatch):
    def boom(server):
        raise RuntimeError("quebrou")

    monkeypatch.setattr(online, "CHECKERS", {
        HttpServer: lambda server: ServerStatus("on", "ok"),
        SshServer: lambda server: down("fora"),
        MyLinuxServer: boom,
    })
    servers = [HttpServer("h", "H", "http://h.lan"), SshServer("s", "S", "s.lan"), MyLinuxServer("m", "M", "m.lan")]
    statuses = online.check_all(servers)
    assert [statuses[k].state for k in ("h", "s", "m")] == ["on", "failed", "failed"]
    assert statuses["m"].text == "Erro ao conferir: quebrou"
    assert online.check_all([]) == {}


def test_uptime_reads_coarsely():
    assert [uptime_text(s) for s in (20, 600, 7200, 3 * 86400)] == ["1 min", "10 min", "2 h", "3 dias"]
