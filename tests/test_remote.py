import hashlib
import http.client
import json
import ssl

import pytest

from mylinux.remote import config as remote_config
from mylinux.remote import pairing, pending, server, tls
from mylinux.remote.api import ApiError


def test_proof_vector():
    assert pairing.proof("123456", "ab" * 32, "pedido1") == (
        "544e20780ecbc375682b37ee3942aa0ff3d16eae0e59664e5ba98a9521b7fe3a"
    )


def test_pairing_counts_wrong_codes_and_expires(monkeypatch):
    fp = "cd" * 32
    flow = pairing.Pairing(fp)
    request = flow.start("Pixel")
    assert len(request.code) == 6 and request.code.isdigit()
    with pytest.raises(pairing.PairingError) as wrong:
        flow.confirm(request.id, pairing.proof("000000" if request.code != "000000" else "111111", fp, request.id))
    assert wrong.value.remaining == 4
    with pytest.raises(pairing.PairingError):
        flow.confirm(request.id, pairing.proof(request.code, "ef" * 32, request.id))
    assert flow.confirm(request.id, pairing.proof(request.code, fp, request.id)).device == "Pixel"
    with pytest.raises(pairing.PairingError):
        flow.confirm(request.id, pairing.proof(request.code, fp, request.id))

    other = flow.start("Tablet")
    for _ in range(4):
        with pytest.raises(pairing.PairingError):
            flow.confirm(other.id, "00")
    with pytest.raises(pairing.PairingError) as last:
        flow.confirm(other.id, "00")
    assert last.value.remaining == 0
    with pytest.raises(pairing.PairingError):
        flow.confirm(other.id, pairing.proof(other.code, fp, other.id))

    monkeypatch.setattr(pairing, "MAX_PENDING", 2)
    flow.start("a")
    flow.start("b")
    with pytest.raises(pairing.PairingError):
        flow.start("c")


@pytest.mark.parametrize("header, host", [
    ("192.0.2.13:47380", "192.0.2.13"),
    ("pc.local", "pc.local"),
    ("[fe80::1]:47380", "[fe80::1]"),
    ("", None),
])
def test_host_without_port(header, host):
    assert server.host_without_port(header) == host


class FakeApi:
    def __init__(self):
        self.tasks_list = []
        self.powered = []

    def hello(self, fp):
        return {"app": "mylinux", "name": "test", "fp": fp}

    def state(self):
        return {"pc": {"name": "test"}}

    def add_task(self, text):
        if not text:
            raise ApiError(400, "tarefa vazia")
        self.tasks_list.append(text)
        return self.tasks_list

    def tasks(self):
        return self.tasks_list

    def upload_wallpaper(self, name, data):
        return {"name": name, "bytes": len(data)}

    def power(self, action, body):
        self.powered.append((action, body))
        return {"action": action, "message": "ok"}

    def __getattr__(self, name):
        raise AssertionError(f"chamada inesperada: {name}")


@pytest.fixture()
def running(tmp_path, monkeypatch):
    folder = tmp_path / "remote"
    monkeypatch.setattr(remote_config, "DIR", folder)
    monkeypatch.setattr(remote_config, "CONFIG_FILE", folder / "remote.json")
    monkeypatch.setattr(tls, "CERT", folder / "certificate.pem")
    monkeypatch.setattr(tls, "KEY", folder / "key.pem")
    monkeypatch.setattr(tls, "DIR", folder)
    monkeypatch.setattr(pending, "PENDING_FILE", tmp_path / "pairing.json")
    notes = []
    monkeypatch.setattr(server, "notify", lambda title, body: notes.append(body))
    remote = server.RemoteServer(0, FakeApi())
    remote.start()
    yield remote, notes
    remote.stop()


def _connection(remote):
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return http.client.HTTPSConnection("127.0.0.1", remote.port, context=context, timeout=10)


def call(remote, method, path, body=None, token=None, raw=None, headers=None):
    connection = _connection(remote)
    all_headers = dict(headers or {})
    if token:
        all_headers["Authorization"] = f"Bearer {token}"
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    if data is not None:
        all_headers.setdefault("Content-Type", "application/json")
    connection.request(method, path, body=data, headers=all_headers)
    response = connection.getresponse()
    payload = response.read()
    seen_fp = hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
    connection.close()
    return response.status, (json.loads(payload) if payload else None), seen_fp


def too_big(remote, path, length, token):
    connection = _connection(remote)
    connection.putrequest("POST", path)
    connection.putheader("Authorization", f"Bearer {token}")
    connection.putheader("Content-Type", "application/json")
    connection.putheader("Content-Length", str(length))
    connection.endheaders()
    status = connection.getresponse().status
    connection.close()
    return status


def pair(remote, notes, device="Pixel"):
    status, started, seen = call(remote, "POST", "/pair/request", {"device": device})
    assert status == 200 and started["fp"] == seen == remote.fingerprint
    assert started["iterations"] == pairing.ITERATIONS
    code = notes[-1].split("Código: ")[1][:7].replace(" ", "")
    proof = pairing.proof(code, seen, started["request"])
    status, paired, _ = call(remote, "POST", "/pair/confirm", {"request": started["request"], "proof": proof})
    assert status == 200 and paired["name"] == remote.api.hello(seen)["name"]
    return paired["token"]


def test_pending_code_is_shown_until_paired(running):
    remote, notes = running
    call(remote, "POST", "/pair/request", {"device": "Pixel"})
    shown = pending.load_fresh()
    assert shown["device"] == "Pixel" and shown["code"].replace(" ", "") in notes[-1].replace(" ", "")
    assert pending.PENDING_FILE.stat().st_mode & 0o777 == 0o600
    pair(remote, notes, "Tablet")
    assert pending.load_fresh() is None


def test_server_pairs_and_requires_token(running):
    remote, notes = running
    status, hello, fp = call(remote, "GET", "/hello")
    assert status == 200 and hello["fp"] == fp == remote.fingerprint

    assert call(remote, "GET", "/state")[0] == 401
    assert call(remote, "GET", "/state", token="made-up")[0] == 401

    token = pair(remote, notes)
    status, state, _ = call(remote, "GET", "/state", token=token)
    assert status == 200 and state == {"pc": {"name": "test"}}

    saved = remote_config.RemoteConfig.load()
    assert [d.name for d in saved.devices] == ["Pixel"]
    assert token not in remote_config.CONFIG_FILE.read_text()
    assert remote_config.CONFIG_FILE.stat().st_mode & 0o777 == 0o600

    saved.devices = []
    saved.save()
    assert call(remote, "GET", "/state", token=token)[0] == 401


def test_server_routes_and_errors(running):
    remote, notes = running
    token = pair(remote, notes)
    assert call(remote, "POST", "/tasks", {"text": "café"}, token=token)[1] == ["café"]
    status, error, _ = call(remote, "POST", "/tasks", {"text": ""}, token=token)
    assert status == 400 and error["error"] == "tarefa vazia"
    assert call(remote, "POST", "/tasks", raw=b"{broken", token=token)[0] == 400
    assert call(remote, "POST", "/tasks", raw=b"[1, 2]", token=token)[0] == 400
    assert call(remote, "GET", "/does-not-exist", token=token)[0] == 404
    status, upload, _ = call(
        remote, "POST", "/wallpapers/upload?name=f%C3%A9rias.jpg", raw=b"\xff\xd8abc", token=token,
        headers={"Content-Type": "image/jpeg"},
    )
    assert status == 200 and upload == {"name": "férias.jpg", "bytes": 5}
    assert too_big(remote, "/tasks", server.MAX_JSON + 1, token) == 413


def test_wrong_code_reports_remaining(running):
    remote, _notes = running
    _, started, _ = call(remote, "POST", "/pair/request", {"device": "Pixel"})
    status, error, _ = call(remote, "POST", "/pair/confirm", {"request": started["request"], "proof": "00"})
    assert status == 403 and error["remaining"] == 4


def test_power_needs_the_paired_token(running):
    remote, notes = running
    assert call(remote, "POST", "/pc/turn_off", {"confirmed": True})[0] == 401
    assert call(remote, "POST", "/pc/turn_off", {"confirmed": True}, token="made-up")[0] == 401
    assert remote.api.powered == []
    token = pair(remote, notes)
    status, out, _ = call(remote, "POST", "/pc/turn_off", {"confirmed": True}, token=token)
    assert status == 200 and out["action"] == "turn_off"
    assert remote.api.powered == [("turn_off", {"confirmed": True})]
    assert call(remote, "GET", "/pc/turn_off", token=token)[0] == 404


def test_every_route_is_english():
    from mylinux.remote.server import ROUTES

    patterns = " ".join(r.pattern.pattern for r in ROUTES)
    for old in ("estado", "parear", "tarefas", "papeis", "rotinas", "transferencia", "casa", "hoje", "pedidos"):
        assert f"/{old}" not in patterns
