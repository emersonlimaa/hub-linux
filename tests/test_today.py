import json
import logging
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from mylinux.today import availability, collect, settings, sources, summary, watch
from mylinux.today.ollama import Ollama, OllamaUnavailable, is_local
from mylinux.today.settings import TodaySettings
from mylinux.today.store import (ANSWERED, AWAITING, DONE, OPEN, REPLACED, REPLY, TASK, Reading, Store, install_key,
                                 is_secret)

NOW = 1_794_844_800.0
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "PATH": "/usr/bin:/bin"}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "config" / "today.json")
    monkeypatch.setattr(settings, "_hidden_cache", None)
    monkeypatch.setattr("mylinux.today.store.store_path", lambda: tmp_path / "data" / "today.json")
    monkeypatch.setattr(watch, "cache", lambda: tmp_path / "cache" / "today.json")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(watch, "game_running", lambda: False)
    monkeypatch.setattr(availability, "checker", availability.Checker(check=lambda url: ""))


def write_run(file, session, cwd, text, when="2026-11-16T12:00:00Z", uuid="u"):
    line = {
        "type": "assistant", "isSidechain": False, "sessionId": session, "uuid": uuid, "timestamp": when, "cwd": cwd,
        "message": {"role": "assistant", "stop_reason": "end_turn", "content": [{"type": "text", "text": text}]},
    }
    with file.open("a", encoding="utf-8") as out:
        out.write(json.dumps(line, ensure_ascii=False) + "\n")


class FakeModel:
    def __init__(self, replies):
        self.replies = replies
        self.requests = []

    def __call__(self, path, body):
        self.requests.append(body)
        prompt = body["messages"][1]["content"]
        for key, reply in self.replies.items():
            if key in prompt:
                return {"message": {"content": json.dumps(reply)}}
        return {"message": {"content": json.dumps({"done": "", "todo": [], "resolved": []})}}


def reply(done="", tasks=(), resolved=()):
    return {"done": done, "todo": list(tasks), "resolved": list(resolved)}


def task(text, kind=TASK, command="", open_index=0):
    return {"text": text, "command": command, "type": kind, "open": open_index}


def project(tmp_path, name="notes-app"):
    folder = tmp_path / "code" / name
    folder.mkdir(parents=True, exist_ok=True)
    transcripts = tmp_path / "claude" / "projects" / collect.transcript_folder(folder.resolve())
    transcripts.mkdir(parents=True, exist_ok=True)
    return folder, transcripts / "session-1.jsonl"


def run_collect(store, model, folders):
    return collect.collect(store, model, "m", folders, now=NOW)


def save_settings(**values):
    TodaySettings(**values).save()


def test_reads_each_run_and_the_next_turn_answers_the_question(tmp_path):
    folder, file = project(tmp_path)
    write_run(file, "s1", str(folder / "src"), "Pronto. Rode o firewall e me diga se prefere A ou B.", "2026-11-16T10:00:00Z", "a")
    model = FakeModel({"Rode o firewall": reply("Fez a sincronização", [
        task("Rodar o comando do firewall", command="sudo ufw allow 8794"),
        task("Responder se prefere A ou B", REPLY),
    ])})
    store = Store()
    assert run_collect(store, model, [folder]) == 2
    assert [item.project for item in store.open_items()] == ["notes-app", "notes-app"]
    assert store.sessions["s1"].done == "Fez a sincronização"

    write_run(file, "s1", str(folder), "Fiz com A. Também falta instalar o app.", "2026-11-16T11:00:00Z", "b")
    model.replies = {"Fiz com A": reply("Usou A", [task("Rodar o comando do firewall de novo", command="sudo ufw allow 8794")])}
    assert run_collect(store, model, [folder]) == 0
    assert [item.text for item in store.open_items()] == ["Rodar o comando do firewall"]
    assert "1. Rodar o comando do firewall" in model.requests[-1]["messages"][1]["content"]
    assert any(item.state == ANSWERED for item in store.items)

    write_run(file, "s1", str(folder), "Você já abriu o firewall, então está tudo pronto.", "2026-11-16T12:00:00Z", "c")
    model.replies = {"já abriu o firewall": reply(resolved=[{"number": 1, "proof": "Você já abriu o firewall"}])}
    run_collect(store, model, [folder])
    assert store.open_items() == []
    asked = len(model.requests)
    run_collect(store, model, [folder])
    assert len(model.requests) == asked


def test_half_written_line_waits_and_old_runs_stay_out(tmp_path):
    folder, file = project(tmp_path)
    write_run(file, "s1", str(folder), "Antiga: rode isto.", "2026-11-01T10:00:00Z", "old")
    with file.open("a") as out:
        out.write('{"type": "assistant", "message": {"stop_reason": "end_turn"')
    runs, until = collect.new_runs(file, Reading())
    assert [run.uuid for run in runs] == ["old"]
    assert until < file.stat().st_size
    model = FakeModel({})
    run_collect(Store(), model, [folder])
    assert model.requests == []


def test_runs_outside_the_chosen_folders_are_ignored(tmp_path):
    folder, file = project(tmp_path, "app")
    sibling = tmp_path / "code" / "app-old"
    sibling.mkdir()
    write_run(file, "s1", str(sibling), "Falta publicar.", uuid="a")
    model = FakeModel({})
    run_collect(Store(), model, [folder])
    assert model.requests == []


def test_nested_folders_use_the_deepest_project(tmp_path):
    workspace = tmp_path / "code"
    api = workspace / "api"
    api.mkdir(parents=True)
    folders = collect.resolved_folders([workspace, api])
    assert collect.project_of(str(api / "src"), folders) == "api"
    assert collect.project_of(str(workspace / "other"), folders) == "code"
    assert collect.project_of("/elsewhere", folders) == ""


def test_hidden_words_never_enter(tmp_path):
    save_settings(hidden=["surpresa", "Projeto X"])
    folder, file = project(tmp_path)
    hidden_folder, hidden_file = project(tmp_path, "projeto-x")
    write_run(hidden_file, "s0", str(hidden_folder), "Teste a página.", uuid="z")
    write_run(file, "s2", str(folder), "Teste a surpresa no celular e instale o app.", uuid="b")
    model = FakeModel({"surpresa": reply("A página da surpresa", [
        task("Testar a surpresa no celular"),
        task("Instalar o notes-app 0.11.0 no celular"),
    ])})
    store = Store()
    run_collect(store, model, [folder, hidden_folder])
    assert [item.text for item in store.open_items()] == ["Instalar o notes-app 0.11.0 no celular"]
    assert "s2" not in store.sessions
    assert len(model.requests) == 1
    assert is_secret("projeto-x") and is_secret("app", "uma SURPRESA") and not is_secret("app", "nada")


def test_nothing_is_hidden_by_default():
    assert not is_secret("site", "surpresa")
    store = Store()
    assert store.add("site", "Testar a surpresa", "", "s", NOW)


def test_newer_version_replaces_and_same_command_does_not_repeat():
    store = Store()
    old = store.add("notes", "Instalar o notes 0.10.0 no celular.", "", "s", 1.0)
    store.add("player", "Instalar o player 13.1.1.18.", "", "s", 2.0)
    store.add("notes", "Instalar notes 0.11.0 no celular.", "", "s", 3.0)
    assert old.state == REPLACED
    assert len(store.open_items()) == 2
    assert store.add("tools", "Rodar a atualização", "~/x.sh", "s", 4.0)
    assert store.add("web", "Rodar o comando de atualizar projetos", "~/x.sh", "s", 5.0) is None
    assert store.add("notes", "instalar o notes 0.11.0 no celular", "", "s", 6.0) is None


def test_newer_install_in_the_same_project_replaces_the_older():
    store = Store()
    old = store.add("player", "Instalar o player 13.1.1.15 no celular", "", "s", NOW - 7200)
    store.add("player", "Instalar a versão 13.1.1.16 no celular", "", "s", NOW - 3600)
    assert old.state == REPLACED
    assert [item.text for item in store.open_items()] == ["Instalar a versão 13.1.1.16 no celular"]
    assert install_key("Install notes 2.0 on the phone") == "install notes"


def test_mark_reopen_and_day_summary(tmp_path):
    store = Store()
    today = store.add("site", "Sair e entrar na sessão", "", "s", NOW - 3600)
    store.add("site", "Testar o painel", "", "s", NOW - 3 * 86400, item_type=REPLY)
    store.close(today.id, DONE, NOW - 60)
    store.save(tmp_path / "store.json")
    loaded = Store.load(tmp_path / "store.json")
    data = summary.build(loaded, [sources.Unpushed("site", 3)], NOW)
    assert [item["text"] for item in data["todo"]] == ["Testar o painel"]
    assert data["todo"][0]["today"] is False and data["todo"][0]["type"] == REPLY
    assert set(data["todo"][0]) == {"id", "project", "text", "command", "session", "created", "today", "type"}
    assert data["closedToday"][0] == {"id": today.id, "project": "site", "text": "Sair e entrar na sessão",
                                      "state": DONE, "time": round(NOW - 60)}
    assert data["unpushed"] == [{"project": "site", "commits": 3}]
    assert data["total"] == 1
    assert loaded.reopen(today.id) and loaded.open_items()[0].state == OPEN


def test_closed_items_leave_after_two_weeks():
    store = Store()
    item = store.add("site", "Publicar", "", "s", NOW - 30 * 86400)
    store.close(item.id, DONE, NOW - 15 * 86400)
    kept = store.add("site", "Revisar", "", "s", NOW - 30 * 86400)
    store.prune(NOW)
    assert [entry.id for entry in store.items] == [kept.id]


def test_unpushed_commits(tmp_path):
    def git(repo, *args):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=GIT_ENV)

    save_settings(hidden=["private"])
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    folders = []
    for name in ("pushed", "unpushed", "local-only", "private-notes"):
        repo = tmp_path / "code" / name
        repo.mkdir(parents=True)
        git(repo, "init", "-q", "-b", "main")
        git(repo, "commit", "-q", "--allow-empty", "-m", "one")
        if name != "local-only":
            git(repo, "remote", "add", "origin", str(remote))
            git(repo, "push", "-q", "origin", f"main:{name}")
        if name in ("unpushed", "private-notes"):
            git(repo, "commit", "-q", "--allow-empty", "-m", "two")
            git(repo, "commit", "-q", "--allow-empty", "-m", "three")
        folders.append(repo)
    (tmp_path / "code" / "unpushed" / "src").mkdir()
    folders.append(tmp_path / "code" / "unpushed" / "src")
    folders.append(tmp_path / "missing")
    assert sources.unpushed(folders) == [sources.Unpushed("unpushed", 2)]


def test_tasks_awaiting_other_people_and_questions(tmp_path):
    folder, file = project(tmp_path, "billing")
    write_run(file, "t1", str(folder), "Falta: merge do PR #102. A tag depende do time de dados. Apago o zip?", uuid="a")
    model = FakeModel({"PR #102": reply("Status dos PRs", [
        task("Fazer o merge do PR #102"),
        task("Aguardar o time de dados liberar o acesso", AWAITING),
        task("Responder se apaga o zip", REPLY),
    ])})
    store = Store()
    assert run_collect(store, model, [folder]) == 3
    assert {(item.project, item.type) for item in store.open_items()} == {("billing", TASK), ("billing", AWAITING),
                                                                          ("billing", REPLY)}
    assert "PROJETO: billing" in model.requests[0]["messages"][1]["content"]


def test_a_new_conversation_reads_only_its_last_runs(tmp_path):
    folder, file = project(tmp_path)
    for number in range(5):
        write_run(file, "s1", str(folder), f"Rodada {number}", f"2026-11-16T1{number}:00:00Z", f"r{number}")
    model = FakeModel({})
    store = Store()
    run_collect(store, model, [folder])
    read = [request["messages"][1]["content"].rsplit("\n", 1)[-1] for request in model.requests]
    assert read == ["Rodada 3", "Rodada 4"]
    run_collect(store, model, [folder])
    assert len(model.requests) == 2


def test_task_given_as_done_and_listed_again_stays_open(tmp_path):
    folder, file = project(tmp_path)
    store = Store()
    merge = store.add("notes-app", "Fazer o merge do PR #102", "", "s", NOW - 3600)
    sync = store.add("notes-app", "Testar a sincronização no celular", "", "s", NOW - 3600)
    write_run(file, "s1", str(folder), "PR #102 aberto e pronto para merge. Falta o merge. Sincronização testada.", uuid="a")
    model = FakeModel({"PR #102": reply(tasks=[task("Merge do #102", open_index=1)], resolved=[
        {"number": 1, "proof": "PR #102 aberto e pronto para merge"},
        {"number": 2, "proof": "Sincronização testada"},
    ])})
    run_collect(store, model, [folder])
    assert [item.id for item in store.open_items()] == [merge.id]
    assert next(item for item in store.items if item.id == sync.id).state == DONE


def test_resolved_without_a_real_proof_stays_open(tmp_path):
    folder, file = project(tmp_path)
    store = Store()
    deploy = store.add("notes-app", "Fazer o deploy da API em staging", "", "s", NOW - 3600)
    review = store.add("notes-app", "Testar com o cliente", "", "s", NOW - 3600)
    release = store.add("notes-app", "Gerar a release", "", "s", NOW - 3600)
    write_run(file, "s1", str(folder), "O que falta: deploy em staging pela main. Teste com o cliente. "
                                       "The release was published yesterday.", uuid="a")
    model = FakeModel({"O que falta": reply(resolved=[
        {"number": 1, "proof": "deploy em staging pela main"},
        {"number": 2, "proof": "O teste com o cliente foi feito"},
        {"number": 3, "proof": "The release was published yesterday"},
    ])})
    run_collect(store, model, [folder])
    assert {item.id for item in store.open_items()} == {deploy.id, review.id}
    assert next(item for item in store.items if item.id == release.id).state == DONE


def test_schema_limits_the_lists():
    schema = collect.response_schema(0)
    assert schema["properties"]["resolved"]["maxItems"] == 0
    assert schema["properties"]["todo"]["maxItems"] == collect.MAX_TASKS
    three = collect.response_schema(3)
    assert three["properties"]["resolved"]["items"]["properties"]["number"]["maximum"] == 3
    assert three["properties"]["todo"]["items"]["properties"]["open"]["maximum"] == 3
    assert set(schema["properties"]["todo"]["items"]["properties"]["type"]["enum"]) == {TASK, AWAITING, REPLY}


def test_push_of_commits_is_not_a_task_but_push_to_another_server_is():
    store = Store()
    assert store.add("site", "Fazer o push dos commits do site", "", "s", NOW) is None
    assert store.add("site", "Fazer o push da branch feat/x para o servidor do cliente", "", "s", NOW)


def test_settings_defaults_and_round_trip(tmp_path):
    loaded = TodaySettings.load()
    assert loaded == TodaySettings([], settings.DEFAULT_OLLAMA_URL, settings.DEFAULT_MODEL, [])
    save_settings(folders=["~/code/app"], ollama_url="http://192.0.2.10:11434/", model="qwen3:8b", hidden=["x"])
    raw = json.loads(settings.settings_path().read_text())
    assert set(raw) == {"folders", "ollama_url", "model", "hidden"}
    again = TodaySettings.load()
    assert again.ollama_url == "http://192.0.2.10:11434" and again.model == "qwen3:8b"
    assert again.folder_paths()[0].is_absolute()
    settings.settings_path().write_text("[1, 2]")
    assert TodaySettings.load() == TodaySettings()


class OllamaHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/version":
            self._send({"version": "0.0.0"})
        elif self.path == "/api/tags":
            self._send({"models": [{"name": "m:latest"}, {"name": "qwen3:8b"}]})
        else:
            self._send({"error": "not found"}, 404)

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(request)
        if request["model"] == "missing":
            self._send({"error": "model 'missing' not found"}, 404)
            return
        self._send({"message": {"content": json.dumps(reply("Fez a tela", [task("Publicar a versão 1.2")]))}})


@pytest.fixture
def fake_ollama():
    server = ThreadingHTTPServer(("127.0.0.1", 0), OllamaHandler)
    server.requests = []
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    yield server, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def closed_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_ollama_client(fake_ollama):
    server, url = fake_ollama
    ollama = Ollama(url + "/")
    assert ollama.models() == ["m:latest", "qwen3:8b"]
    answer = ollama("/api/chat", {"model": "m"})
    assert json.loads(answer["message"]["content"])["done"] == "Fez a tela"
    with pytest.raises(OllamaUnavailable, match="not found"):
        ollama("/api/chat", {"model": "missing"})
    with pytest.raises(OllamaUnavailable):
        Ollama(f"http://127.0.0.1:{closed_port()}")("/api/chat", {})
    assert is_local(url) and not is_local("http://192.0.2.10:11434")


def test_sweep_reads_through_the_configured_ollama(tmp_path, fake_ollama):
    server, url = fake_ollama
    folder, file = project(tmp_path)
    write_run(file, "s1", str(folder), "Tela pronta. Falta publicar a versão 1.2.", uuid="a")
    save_settings(folders=[str(folder)], ollama_url=url, model="m")
    data = watch.sweep(with_ai=True, now=NOW)
    assert server.requests[0]["model"] == "m"
    assert [item["text"] for item in data["todo"]] == ["Publicar a versão 1.2"]
    assert json.loads(watch.cache().read_text()) == data
    assert watch.read_summary() == data


def test_sweep_with_ollama_down_keeps_the_list_and_warns_once(tmp_path, caplog, monkeypatch):
    monkeypatch.setattr(watch, "_unavailable_logged", False)
    folder, file = project(tmp_path)
    write_run(file, "s1", str(folder), "Falta publicar.", uuid="a")
    save_settings(folders=[str(folder)], ollama_url=f"http://127.0.0.1:{closed_port()}")
    with caplog.at_level(logging.WARNING, logger="mylinux"):
        first = watch.sweep(with_ai=True, now=NOW)
        watch.sweep(with_ai=True, now=NOW)
    assert first["todo"] == [] and first["total"] == 0
    assert len([record for record in caplog.records if "Ollama" in record.getMessage()]) == 1
    assert Store.load().readings == {}


def test_sweep_without_folders_never_calls_the_model():
    def refuse(*_args):
        raise AssertionError("chamou a IA sem pastas")

    data = watch.sweep(call=refuse, with_ai=True, now=NOW)
    assert data["todo"] == [] and data["unpushed"] == []
    assert watch.cache().exists()


def test_watcher_rereads_unpushed_every_five_minutes_or_when_folders_change(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(sources, "unpushed", lambda folders: calls.append(list(folders)) or [])
    watcher = watch.Watcher()
    first, second = [tmp_path / "a"], [tmp_path / "a", tmp_path / "b"]
    watcher.unpushed_for(first, NOW)
    watcher.unpushed_for(first, NOW + 60)
    watcher.unpushed_for(second, NOW + 61)
    watcher.unpushed_for(second, NOW + 61 + watch.UNPUSHED_EVERY_S)
    assert calls == [first, second, second]


def test_the_model_waits_while_a_local_game_runs(monkeypatch):
    monkeypatch.setattr(watch, "game_running", lambda: True)
    assert not watch.ai_allowed(TodaySettings(ollama_url="http://127.0.0.1:11434"))
    assert watch.ai_allowed(TodaySettings(ollama_url="http://192.0.2.10:11434"))


def test_mark_updates_the_cache_and_keeps_unpushed():
    store = Store()
    item = store.add("site", "Publicar", "", "s", NOW)
    store.save()
    watch.write_cache(summary.build(store, [sources.Unpushed("site", 2)], NOW))
    assert watch.mark(item.id, DONE)
    data = json.loads(watch.cache().read_text())
    assert data["todo"] == [] and data["unpushed"] == [{"project": "site", "commits": 2}]
    assert not watch.mark(item.id, DONE)
    assert watch.mark(item.id, OPEN)
    assert [entry["id"] for entry in json.loads(watch.cache().read_text())["todo"]] == [item.id]


def test_phone_api():
    from mylinux.remote.api import Api, ApiError

    store = Store()
    item = store.add("site", "Sair e entrar na sessão", "", "s", NOW)
    store.save()
    watch.write_cache(summary.build(store, [], NOW))
    api = Api.__new__(Api)
    assert api.today()["todo"][0]["id"] == item.id
    after = api.today_mark(item.id, {"state": "done"})
    assert after["todo"] == []
    with pytest.raises(ApiError) as refused:
        api.today_mark(item.id, {"state": "done"})
    assert refused.value.status == 404


def gtk_ready():
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk

    Adw.init()
    if Gdk.Display.get_default() is None:
        pytest.skip("sem tela")


def test_settings_form_saves_each_change(tmp_path):
    gtk_ready()
    from mylinux.today.settings_form import SettingsForm, model_installed

    toasts, changes = [], []
    form = SettingsForm(toasts.append, lambda: changes.append(1))
    form.add_folder(str(tmp_path / "code"))
    form.add_folder(str(tmp_path / "code"))
    assert TodaySettings.load().folders == [str(tmp_path / "code")]
    assert toasts[-1] == "Essa pasta já está na lista" and len(changes) == 1
    form.url_row.set_text("192.0.2.10:11434")
    form.apply_url()
    assert TodaySettings.load().ollama_url == settings.DEFAULT_OLLAMA_URL
    form.url_row.set_text("http://192.0.2.10:11434/")
    form.apply_url()
    form.hidden_row.set_text("surpresa, , festa ")
    form.apply_hidden()
    saved = TodaySettings.load()
    assert saved.ollama_url == "http://192.0.2.10:11434" and saved.hidden == ["surpresa", "festa"]
    form.remove_folder(str(tmp_path / "code"))
    assert TodaySettings.load().folders == []
    assert model_installed("m", ["m:latest"]) and not model_installed("m", ["other"])


class FakePanel:
    def __init__(self):
        self.name = None
        self.body = None

    def open(self, name, title, body, footer=None):
        self.name, self.body = name, body

    def close(self):
        self.name = None


class FakeWindow:
    def __init__(self):
        self.panel = FakePanel()
        self.toasts = []
        self.pages = []

    def toast(self, text):
        self.toasts.append(text)

    def show_page(self, page_id):
        self.pages.append(page_id)


def test_today_page_builds_from_the_summary(tmp_path):
    gtk_ready()
    from mylinux.today.page import TodayPage
    from mylinux.today.settings_form import SettingsForm

    window = FakeWindow()
    page = TodayPage(window)
    page.refresh()
    assert page.grid.get_first_child() is not None and page._projects == {}

    save_settings(folders=[str(tmp_path)])
    store = Store()
    store.add("site", "Publicar a versão", "", "s", NOW)
    store.add("site", "Aguardar o cliente", "", "s", NOW, item_type=AWAITING)
    store.add("api", "Responder se apaga o zip", "", "s", NOW, item_type=REPLY)
    store.save()
    watch.write_cache(summary.build(store, [sources.Unpushed("site", 2)], NOW))
    page.refresh()
    assert set(page._projects) == {"site"} and len(page._projects["site"]) == 2
    page.open_project("site")
    assert window.panel.name == "project:site"
    page.open_settings()
    assert isinstance(window.panel.body, SettingsForm)
    page.set_narrow(True)
    assert page.narrow

    for number in range(9):
        store.add(f"app-{number}", f"Revisar a tela {number}", f"make check-{number}", "s", NOW + number)
    closed = store.add("site", "Trocar o ícone", "", "s", NOW)
    store.close(closed.id, DONE, NOW + 60)
    store.save()
    watch.write_cache(summary.build(store, [], NOW + 120))
    page.refresh()
    assert len(page._projects) == 10
    for key in ("tasks", "replies", "resolved", "projects"):
        page._toggle(key)
    assert page._expanded == {"tasks", "replies", "resolved", "projects"}


class Answering:
    def __init__(self, url):
        pass

    def ping(self):
        pass


class Silent(Answering):
    def ping(self):
        raise OllamaUnavailable()


def test_availability_explains_why_the_list_is_not_read():
    here, elsewhere = "http://127.0.0.1:11434", "http://192.0.2.10:11434"
    assert availability.probe(here, client=Answering, installed=lambda: False) == ""
    missing = availability.probe(here, client=Silent, installed=lambda: False)
    assert "não está instalado" in missing and "ollama.com" in missing and "Endereço do Ollama" in missing
    stopped = availability.probe(here, client=Silent, installed=lambda: True)
    assert "sudo systemctl start ollama" in stopped
    away = availability.probe(elsewhere, client=Silent, installed=lambda: False)
    assert elsewhere in away and "Endereço do Ollama" in away and "não está instalado" not in away


def test_availability_asks_the_real_ollama(fake_ollama):
    _server, url = fake_ollama
    assert availability.probe(url) == ""
    assert "não está respondendo" in availability.probe(f"http://127.0.0.1:{closed_port()}", installed=lambda: True)


def test_availability_is_checked_again_after_a_minute():
    calls, now = [], [0.0]
    checker = availability.Checker(check=lambda url: calls.append(url) or "fora", clock=lambda: now[0])
    assert checker.cached("u") is None
    assert checker.problem("u") == "fora" and checker.cached("u") == "fora" and calls == ["u"]
    now[0] = availability.RECHECK_S
    assert checker.cached("u") is None
    checker.problem("u")
    checker.problem("v")
    assert calls == ["u", "u", "v"]


def test_availability_only_matters_with_project_folders(monkeypatch):
    monkeypatch.setattr(availability, "checker", availability.Checker(check=lambda url: f"sem {url}"))
    assert availability.current_problem() == ""
    save_settings(folders=["/projetos"], ollama_url="http://192.0.2.10:11434")
    assert availability.current_problem() == "sem http://192.0.2.10:11434"


def label_texts(widget):
    from gi.repository import Gtk

    texts = []
    child = widget.get_first_child()
    while child is not None:
        if isinstance(child, Gtk.Label):
            texts.append(child.get_label())
        texts.extend(label_texts(child))
        child = child.get_next_sibling()
    return texts


def test_today_page_warns_while_ollama_is_unavailable(tmp_path, monkeypatch):
    gtk_ready()
    from gi.repository import GLib

    from mylinux.today.page import EMPTY_WITHOUT_AI, NOT_READ, TodayPage

    url = f"http://127.0.0.1:{closed_port()}"
    save_settings(folders=[str(tmp_path)], ollama_url=url)
    silent = availability.Checker(check=lambda checked: f"Sem Ollama em {checked}.")
    monkeypatch.setattr(availability, "checker", silent)
    availability.checker.check(url)
    watch.write_cache(summary.build(Store(), [sources.Unpushed("site", 2)], NOW))
    window = FakeWindow()
    page = TodayPage(window)
    page.refresh()
    texts = label_texts(page.grid)
    assert availability.TITLE in texts and f"Sem Ollama em {url}. {availability.STILL_WORKS}" in texts
    assert "Push esperando o seu ok" in texts and EMPTY_WITHOUT_AI in texts

    sweeps = []
    monkeypatch.setattr(watch, "sweep", lambda **options: sweeps.append(options) or {})
    page.read_now()
    deadline = time.monotonic() + 5
    while NOT_READ not in window.toasts and time.monotonic() < deadline:
        GLib.MainContext.default().iteration(False)
    assert sweeps == [{"with_ai": False}] and NOT_READ in window.toasts

    monkeypatch.setattr(availability, "checker", availability.Checker(check=lambda checked: ""))
    availability.checker.check(url)
    page.refresh()
    assert availability.TITLE not in label_texts(page.grid)


def test_connection_report_tells_when_ollama_is_missing_here():
    from mylinux.today.ollama import OllamaUnavailable
    from mylinux.today.settings_form import connection_report

    class Down:
        def __init__(self, url):
            pass

        def models(self):
            raise OllamaUnavailable()

    missing = connection_report("http://127.0.0.1:11434", "gemma4:12b-it-qat", client=Down, ollama_here=lambda: False)
    assert "não está instalado" in missing and "ollama pull gemma4:12b-it-qat" in missing
    stopped = connection_report("http://127.0.0.1:11434", "m", client=Down, ollama_here=lambda: True)
    assert stopped == "Sem resposta do Ollama em http://127.0.0.1:11434."
    remote = connection_report("http://192.0.2.10:11434", "m", client=Down, ollama_here=lambda: False)
    assert remote == "Sem resposta do Ollama em http://192.0.2.10:11434."
