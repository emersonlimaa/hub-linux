from mylinux.servers.details import detail_rows, state_tag, summary_text, usage_text
from mylinux.servers.health import Container, ServerStatus, Usage, down
from mylinux.servers.registry import HttpServer, MyLinuxServer, SshServer

GIB = 1024 ** 3


def test_the_detail_panel_lists_only_what_the_server_reported():
    pc = MyLinuxServer("1", "Escritório", "10.0.0.5")
    status = ServerStatus("on", "Ligado há 2 h", cpu=12, memory=Usage(4 * GIB, 16 * GIB), disk=Usage(GIB, 4 * GIB),
                          uptime=7200, actions=("lock",))
    assert detail_rows(pc, status) == [
        ("Endereço", "10.0.0.5:47380"),
        ("Agora", "Ligado há 2 h"),
        ("Processador", "12%"),
        ("Memória", "4,0 GB de 16,0 GB (25%)"),
        ("Disco", "1,0 GB de 4,0 GB (25%)"),
        ("Ligado há", "2 h"),
    ]
    storage = SshServer("2", "NAS", "nas.lan", 2222, "admin")
    ssh_status = ServerStatus("on", "carga 0,42", load=0.42, containers=(Container("a", "b", "Up"),))
    assert detail_rows(storage, ssh_status) == [("Endereço", "admin@nas.lan:2222"), ("Agora", "carga 0,42"),
                                            ("Carga", "0,42")]
    site = HttpServer("3", "Wiki", "https://wiki.lan")
    web = ServerStatus("on", "Respondeu em 80 ms", response_ms=80, http_status=200)
    assert detail_rows(site, web)[-2:] == [("Status HTTP", "200"), ("Resposta", "80 ms")]
    assert detail_rows(site, None) == [("Endereço", "https://wiki.lan")]


def test_state_tags_and_summary():
    assert state_tag(None) == ("Conferindo…", "")
    assert state_tag(ServerStatus("on", "")) == ("No ar", "good")
    assert state_tag(down("x")) == ("Fora do ar", "danger")
    servers = [HttpServer(str(i), "S", "http://s.lan") for i in range(3)]
    assert summary_text([], {}) == "Nenhum servidor"
    assert summary_text(servers, {}) == "0 de 3 no ar"
    assert summary_text(servers, {"0": ServerStatus("on", ""), "1": down("x")}) == "1 de 3 no ar · 1 fora do ar"
    assert usage_text(Usage(512, 1024)) == "512 B de 1,0 KB (50%)"
