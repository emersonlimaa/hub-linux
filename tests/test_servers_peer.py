import datetime
import hashlib
import json
import secrets
import socket
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from mylinux.remote import pairing
from mylinux.servers import peer
from mylinux.servers.health import Usage
from mylinux.servers.registry import InvalidServer, MyLinuxServer

STATE = {
    "pc": {"name": "escritorio", "version": "1.0"},
    "system": {"cpu": 12, "ram": 40, "memory": {"used": 4_000, "total": 10_000}, "disk": {"used": 50, "total": 200},
               "uptime": 7200},
    "power": ["turn_off", "restart"],
}


def write_certificate(folder) -> tuple[str, str, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MyLinux test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1)).sign(key, hashes.SHA256()))
    cert_path, key_path = folder / "cert.pem", folder / "key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    fingerprint = hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()
    return str(cert_path), str(key_path), fingerprint


class QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address) -> None:
        pass


class FakePeer:
    def __init__(self, folder, app="mylinux", iterations=pairing.ITERATIONS) -> None:
        cert, key, self.fingerprint = write_certificate(folder)
        self.app = app
        self.iterations = iterations
        self.pairing = pairing.Pairing(self.fingerprint)
        self.codes: list[str] = []
        self.tokens: set[str] = set()
        self.seen: list[tuple[str, str, dict]] = []
        self.httpd = QuietServer(("127.0.0.1", 0), type("Handler", (PeerHandler,), {"peer": self}))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        self.httpd.socket = context.wrap_socket(self.httpd.socket, server_side=True)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.httpd.server_address[1]}"

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    def reply(self, method: str, path: str, body: dict, authorization: str) -> tuple[int, dict]:
        self.seen.append((method, path, body))
        if path == "/hello":
            return 200, {"app": self.app, "version": "1.0", "name": "escritorio", "fp": self.fingerprint}
        if path == "/pair/request":
            request = self.pairing.start(body.get("device", ""))
            self.codes.append(request.code)
            return 200, {"request": request.id, "iterations": self.iterations, "fp": self.fingerprint}
        if path == "/pair/confirm":
            try:
                self.pairing.confirm(body.get("request", ""), body.get("proof", ""))
            except pairing.PairingError as exc:
                return 403, {"error": str(exc), "remaining": exc.remaining}
            token = secrets.token_urlsafe(16)
            self.tokens.add(token)
            return 200, {"token": token, "id": "d1", "name": "escritorio"}
        if authorization.removeprefix("Bearer ") not in self.tokens:
            return 401, {"error": "aparelho não pareado"}
        if path == "/state":
            return 200, STATE
        if path == "/lock":
            return 200, {}
        if path.startswith("/pc/") and body.get("confirmed") is True:
            return 200, {"action": path[4:], "message": "escritorio desliga em 1 minuto"}
        return 400, {"error": "confirme antes"}


class PeerHandler(BaseHTTPRequestHandler):
    peer: FakePeer

    def _answer(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length)) if length else {}
        status, payload = self.peer.reply(self.command, self.path, body, self.headers.get("Authorization", ""))
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _answer

    def log_message(self, *_args) -> None:
        pass


@pytest.fixture()
def other_pc(tmp_path):
    fake = FakePeer(tmp_path)
    yield fake
    fake.stop()


def pair(fake: FakePeer, name: str = "") -> MyLinuxServer:
    pending = peer.start_pairing(fake.address, "meu-pc")
    return peer.finish_pairing(pending, f"{fake.codes[-1][:3]} {fake.codes[-1][3:]}", name)


def test_pairing_pins_the_certificate_and_keeps_the_token(other_pc):
    server = pair(other_pc)
    assert server.name == "escritorio"
    assert server.fingerprint == other_pc.fingerprint
    assert server.token in other_pc.tokens
    assert (server.host, server.port) == ("127.0.0.1", int(other_pc.address.split(":")[1]))
    assert other_pc.seen[1] == ("POST", "/pair/request", {"device": "meu-pc"})
    assert pair(other_pc, "Sala").name == "Sala"


def test_a_wrong_code_reports_what_is_left(other_pc):
    pending = peer.start_pairing(other_pc.address, "meu-pc")
    wrong = "000000" if other_pc.codes[-1] != "000000" else "111111"
    with pytest.raises(peer.PeerError) as error:
        peer.finish_pairing(pending, wrong)
    assert error.value.remaining == pairing.MAX_FAILS - 1
    with pytest.raises(peer.PeerError):
        peer.finish_pairing(pending, "12 34")


def test_only_a_mylinux_peer_with_the_same_protocol_is_paired(tmp_path):
    for fake, message in ((FakePeer(tmp_path, app="other"), peer.NOT_MYLINUX),
                          (FakePeer(tmp_path, iterations=1000), peer.OTHER_VERSION)):
        try:
            with pytest.raises(peer.PeerError) as error:
                peer.start_pairing(fake.address, "meu-pc")
            assert str(error.value) == message
        finally:
            fake.stop()
    with pytest.raises(InvalidServer):
        peer.start_pairing("-oProxyCommand=x", "meu-pc")


def test_the_state_of_a_paired_pc(other_pc):
    status = peer.check_peer(pair(other_pc))
    assert status.is_on
    assert (status.cpu, status.uptime) == (12, 7200)
    assert status.memory == Usage(4_000, 10_000) and status.disk == Usage(50, 200)
    assert status.actions == ("lock", "restart", "turn_off")
    assert status.text == "Ligado há 2 h · CPU 12% · memória 40%"


def test_a_changed_certificate_never_receives_the_token(other_pc):
    server = pair(other_pc)
    other_pc.seen.clear()
    impostor = MyLinuxServer(server.id, server.name, server.host, server.port, "00" * 32, server.token)
    status = peer.check_peer(impostor)
    assert not status.is_on and status.text == peer.CERTIFICATE_CHANGED
    assert other_pc.seen == []


def test_a_forgotten_or_unpaired_pc(other_pc):
    server = pair(other_pc)
    other_pc.tokens.clear()
    assert peer.check_peer(server).text == peer.FORGOTTEN
    other_pc.seen.clear()
    for unpaired in (MyLinuxServer("x", "X", server.host, server.port),
                     MyLinuxServer("x", "X", server.host, server.port, "", server.token)):
        assert peer.check_peer(unpaired).text == peer.NOT_PAIRED
    assert other_pc.seen == []


def test_a_pc_that_is_off():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    status = peer.check_peer(MyLinuxServer("x", "X", "127.0.0.1", port, "ab" * 32, "token"))
    assert not status.is_on and status.text == "Conexão recusada"


def test_actions_reach_the_other_pc_confirmed(other_pc):
    server = pair(other_pc)
    assert peer.run_action(server, "turn_off") == "escritorio desliga em 1 minuto"
    assert other_pc.seen[-1] == ("POST", "/pc/turn_off", {"confirmed": True})
    assert peer.run_action(server, "lock") == "escritorio: tela bloqueada"
    assert other_pc.seen[-1] == ("POST", "/lock", {})
    with pytest.raises(peer.PeerError):
        peer.run_action(server, "format")


def test_state_with_missing_or_odd_fields():
    status = peer.status_from_state({"system": {"cpu": True, "memory": {"used": 1, "total": 0}}, "power": "all"})
    assert status.is_on and status.cpu is None and status.memory is None and status.actions == ("lock",)
    assert status.text == "No ar"
