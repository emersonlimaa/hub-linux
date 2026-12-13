import json

import pytest

from mylinux.servers.registry import (
    REGISTRY_FILE,
    HttpServer,
    InvalidServer,
    MyLinuxServer,
    Registry,
    RegistryError,
    SshServer,
    http_server,
    split_address,
    ssh_server,
)


def test_servers_round_trip_in_a_private_file(tmp_path):
    registry = Registry(tmp_path / "config" / "servers.json")
    assert registry.load() == []
    pc = MyLinuxServer("a1", "Escritório", "10.0.0.5", 47380, "ab" * 32, "secret-token")
    storage = SshServer("b2", "NAS", "nas.lan", 2222, "admin", "")
    site = HttpServer("c3", "Wiki", "http://wiki.lan", 200)
    for server in (pc, storage, site):
        registry.add(server)
    assert registry.load() == [pc, storage, site]
    assert registry.path.stat().st_mode & 0o777 == 0o600
    assert json.loads(registry.path.read_text())["servers"][0]["kind"] == "mylinux"
    assert registry.find("b2") == storage
    registry.remove("a1")
    assert registry.load() == [storage, site]
    assert registry.find("a1") is None


def test_a_corrupt_file_is_reported_and_never_overwritten(tmp_path):
    path = tmp_path / "servers.json"
    path.write_text("{not json")
    registry = Registry(path)
    with pytest.raises(RegistryError):
        registry.load()
    with pytest.raises(RegistryError):
        registry.add(HttpServer("x", "X", "http://x.lan"))
    assert path.read_text() == "{not json"


def test_unknown_kinds_and_broken_entries_are_skipped(tmp_path):
    path = tmp_path / "servers.json"
    path.write_text(json.dumps({"servers": [
        {"kind": "ftp", "id": "1", "name": "?"},
        {"kind": "ssh", "id": "2"},
        {"kind": "http", "id": "3", "name": "Site", "url": "https://site.lan", "extra": True},
    ]}))
    assert Registry(path).load() == [HttpServer("3", "Site", "https://site.lan")]


def test_ssh_servers_are_validated(tmp_path):
    key = tmp_path / "id_ed25519"
    key.write_text("key")
    server = ssh_server("", "nas.lan", "2222", "admin", str(key))
    assert (server.name, server.host, server.port, server.user, server.key_path) == (
        "nas.lan", "nas.lan", 2222, "admin", str(key))
    assert server.address == "admin@nas.lan:2222"
    assert ssh_server("Pi", "10.0.0.9").address == "10.0.0.9"
    for host in ("", "-oProxyCommand=sh", "nas lan", "nas;rm"):
        with pytest.raises(InvalidServer):
            ssh_server("x", host)
    with pytest.raises(InvalidServer):
        ssh_server("x", "nas.lan", 0)
    with pytest.raises(InvalidServer):
        ssh_server("x", "nas.lan", 22, "-l root")
    with pytest.raises(InvalidServer):
        ssh_server("x", "nas.lan", 22, "admin", str(tmp_path / "missing"))


def test_http_servers_are_validated():
    server = http_server("", "https://jellyfin.lan:8096/web", "200")
    assert (server.name, server.expected_status) == ("jellyfin.lan:8096", 200)
    for url in ("jellyfin.lan", "ftp://x.lan", "http://"):
        with pytest.raises(InvalidServer):
            http_server("x", url)
    with pytest.raises(InvalidServer):
        http_server("x", "http://x.lan", 700)


def test_addresses_with_and_without_port():
    assert split_address("10.0.0.5", 47380) == ("10.0.0.5", 47380)
    assert split_address(" pc.local:5000 ", 47380) == ("pc.local", 5000)
    assert split_address("[fe80::1]:5000", 47380) == ("[fe80::1]", 5000)
    assert split_address("fe80::1", 47380) == ("fe80::1", 47380)
    with pytest.raises(InvalidServer):
        split_address("pc.local:http", 47380)
    with pytest.raises(InvalidServer):
        split_address("", 47380)


def test_the_registry_lives_in_the_config_folder():
    assert (REGISTRY_FILE.parent.name, REGISTRY_FILE.name) == ("mylinux", "servers.json")
