import builtins
import json
import os
import re
import stat
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from mylinux.claude import hook, locations, resume, sessions, settings, transcript
from mylinux.claude.inbox import Inbox
from mylinux.claude.reader import Reader, folder_label, slug

S_OPEN = "11111111-1111-4111-8111-111111111111"
S_RUN = "22222222-2222-4222-8222-222222222222"
S_RUNNING = "33333333-3333-4333-8333-333333333333"
S_OLD = "44444444-4444-4444-8444-444444444444"
S_CLOSED = "55555555-5555-4555-8555-555555555555"
S_OTHER = "66666666-6666-4666-8666-666666666666"
S_STALE = "77777777-7777-4777-8777-777777777777"
S_ELSEWHERE = "88888888-8888-4888-8888-888888888888"
S_WORK = "99999999-9999-4999-8999-999999999999"
S_WORK_RUN = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
S_PARKED = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
S_BUSY = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"


def line(kind, **fields):
    return json.dumps({"type": kind, **fields}, separators=(",", ":"))


def user(text, when="2026-11-08T10:00:00.000Z", **extra):
    return line("user", message={"role": "user", "content": text}, timestamp=when, isSidechain=False,
                cwd=extra.pop("cwd", ""), entrypoint=extra.pop("entrypoint", "claude-vscode"), **extra)


def assistant(blocks, when="2026-11-08T10:00:05.000Z", cwd="", entrypoint="claude-vscode"):
    return line("assistant", message={"role": "assistant", "content": blocks}, timestamp=when, isSidechain=False,
                cwd=cwd, entrypoint=entrypoint)


def write_lines(path, lines, mtime=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(item + "\n" for item in lines), encoding="utf-8")
    if mtime is not None:
        os.utime(path, (mtime, mtime))


def fake_proc(proc, pid, start, argv=None, cwd=None):
    folder = proc / str(pid)
    folder.mkdir(parents=True, exist_ok=True)
    fields = ["S"] + ["0"] * 18 + [str(start)] + ["0"] * 10
    (folder / "stat").write_text(f"{pid} (claude (x) y) " + " ".join(fields) + "\n")
    if argv is not None:
        (folder / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    if cwd is not None:
        (folder / "cwd").symlink_to(cwd)


@pytest.fixture(autouse=True)
def no_claude_env(monkeypatch):
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_ENTRYPOINT", raising=False)


@pytest.fixture()
def world(tmp_path):
    home = tmp_path / "home"
    proc = tmp_path / "proc"
    code = home / "code"
    app = code / "mylinux"
    app.mkdir(parents=True)
    claude = home / ".claude"
    folder = claude / "sessions"
    folder.mkdir(parents=True)
    projects = claude / "projects"
    now = time.time()

    def session_file(pid, session, cwd, status="idle", start="555", updated=1_000):
        (folder / f"{pid}.json").write_text(json.dumps({
            "pid": pid, "sessionId": session, "cwd": str(cwd), "procStart": start, "status": status,
            "name": f"session-{pid}", "updatedAt": updated, "kind": "interactive", "entrypoint": "claude-vscode",
        }))

    session_file(1001, S_OPEN, app, status="busy", updated=5_000)
    session_file(1005, S_OPEN, app, status="idle", updated=1_000)
    session_file(1002, S_CLOSED, code)
    session_file(1003, S_STALE, code, start="111")
    session_file(1004, S_OTHER, home / "elsewhere")
    (folder / "1001.abc123.key").write_text("secret")
    fake_proc(proc, 1001, 555)
    fake_proc(proc, 1005, 555)
    fake_proc(proc, 1003, 999)
    fake_proc(proc, 1004, 555)

    cwd = str(app)
    write_lines(projects / slug(cwd) / f"{S_OPEN}.jsonl", [
        line("ai-title", aiTitle="Arrumar a barra", sessionId=S_OPEN),
        user("Arrume a barra, por favor", cwd=cwd, sessionId=S_OPEN),
        user([{"type": "text", "text": "<system-reminder>lembrete</system-reminder>"}], cwd=cwd),
        user("contexto escondido", cwd=cwd, isMeta=True),
        assistant([{"type": "thinking", "thinking": "hmm"}], cwd=cwd),
        assistant([{"type": "text", "text": "Vou **olhar** o código."}], cwd=cwd),
        assistant([{"type": "tool_use", "id": "t1", "name": "Edit", "input": {"file_path": cwd + "/src/app.py"}}], cwd=cwd),
        user([{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}], cwd=cwd, toolUseResult={"ok": True}),
        assistant([{"type": "tool_use", "id": "t2", "name": "Bash",
                    "input": {"command": "pytest -q", "description": "Roda os testes"}}], cwd=cwd),
        user("<command-message>review</command-message>\n<command-name>/review</command-name>\n"
             "<command-args>3</command-args>", cwd=cwd),
        line("assistant", message={"content": [{"type": "text", "text": "from a subagent"}]}, isSidechain=True, cwd=cwd),
    ])

    code_slug = projects / slug(str(code))
    finished_run = [line("custom-title", customTitle="Relatório da noite", sessionId=S_RUN),
                    user("/report", cwd=str(code), entrypoint="sdk-cli", sessionId=S_RUN),
                    assistant([{"type": "text", "text": "Fiz o relatório."}], cwd=str(code), entrypoint="sdk-cli")]
    write_lines(code_slug / f"{S_RUN}.jsonl", finished_run, mtime=now - 600)
    write_lines(code_slug / f"{S_RUNNING}.jsonl", [
        line("custom-title", customTitle="Vídeo #4", sessionId=S_RUNNING),
        user("/video 4", cwd=str(code / "video"), entrypoint="sdk-cli"),
    ])
    write_lines(code_slug / f"{S_OLD}.jsonl", finished_run, mtime=now - 3 * 86400)
    write_lines(code_slug / f"{S_CLOSED}.jsonl", [user("hello", cwd=str(code))], mtime=now - 60)
    write_lines(projects / "-srv-jobs" / f"{S_ELSEWHERE}.jsonl",
                [user("faça o backup", cwd="/srv/jobs", entrypoint="sdk-cli")], mtime=now - 600)
    return {"home": home, "proc": proc, "code": code, "app": app, "projects": projects, "claude": claude,
            "tmp": tmp_path}


def reader(world, *extra):
    return Reader(configs=[world["claude"], *extra], proc=world["proc"], home=world["home"])


def test_lists_windows_and_headless_runs_from_any_folder(world, monkeypatch):
    opened = []
    real_open = builtins.open

    def spy(path, *args, **kwargs):
        opened.append(str(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy)
    found = reader(world).sessions()
    monkeypatch.setattr(builtins, "open", real_open)

    assert not [p for p in opened if p.endswith(".key")]
    by_id = {s.id: s for s in found}
    assert set(by_id) == {S_OPEN, S_OTHER, S_RUN, S_RUNNING, S_ELSEWHERE}
    assert {s.id for s in found[:2]} == {S_OPEN, S_RUNNING}

    window = by_id[S_OPEN]
    assert (window.kind, window.state, window.name, window.folder, window.pid) == (
        "window", "working", "Arrumar a barra", "~/code/mylinux", 1001)
    items = [(i.kind, i.text) for i in window.transcript.items]
    assert items == [
        ("you", "Arrume a barra, por favor"),
        ("claude", "Vou **olhar** o código."),
        ("step", "Editou src/app.py"),
        ("step", "Rodou: Roda os testes"),
        ("you", "/review 3"),
    ]
    assert window.summary() == "Você: /review 3"

    run = by_id[S_RUN]
    assert (run.kind, run.state, run.name, run.folder) == ("run", "finished", "Relatório da noite", "~/code")
    assert run.summary() == "Fiz o relatório."
    assert (by_id[S_RUNNING].state, by_id[S_RUNNING].folder) == ("running", "~/code/video")
    assert (by_id[S_OTHER].state, by_id[S_OTHER].name, by_id[S_OTHER].transcript) == ("stopped", "session-1004", None)
    assert (by_id[S_ELSEWHERE].state, by_id[S_ELSEWHERE].folder) == ("finished", "/srv/jobs")


def test_folder_label_is_relative_to_home():
    home = Path("/home/user")
    assert folder_label("/home/user", home) == "~"
    assert folder_label("/home/user/code/app", home) == "~/code/app"
    assert folder_label("/home/username/x", home) == "/home/username/x"
    assert folder_label("/srv", home) == "/srv"


def extra_account(world):
    home, proc = world["home"], world["proc"]
    project = home / "work" / "api"
    project.mkdir(parents=True)
    work = home / ".claude-work"
    (work / "sessions").mkdir(parents=True)
    for folder, pid, session, status in ((world["claude"], 2001, S_PARKED, "idle"), (work, 2002, S_WORK, "busy")):
        (folder / "sessions" / f"{pid}.json").write_text(json.dumps({
            "pid": pid, "sessionId": session, "cwd": str(project), "procStart": "555", "status": status,
            "updatedAt": 1}))
        fake_proc(proc, pid, 555)
    write_lines(work / "projects" / slug(str(project)) / f"{S_WORK}.jsonl",
                [user("Revise o PR", cwd=str(project), sessionId=S_WORK)])
    write_lines(work / "projects" / slug(str(project)) / f"{S_WORK_RUN}.jsonl",
                [user("/report", cwd=str(project), entrypoint="sdk-cli")], mtime=time.time() - 600)
    return project, work


def test_extra_config_dirs(world):
    project, work = extra_account(world)
    found = {s.id: s for s in reader(world, work).sessions()}
    assert (found[S_PARKED].folder, found[S_PARKED].config, found[S_PARKED].state) == ("~/work/api", "", "stopped")
    assert (found[S_WORK].config, found[S_WORK].state) == (str(work), "working")
    assert found[S_WORK].summary() == "Você: Revise o PR"
    assert (found[S_WORK_RUN].kind, found[S_WORK_RUN].state, found[S_WORK_RUN].config) == ("run", "finished", str(work))
    assert S_WORK not in {s.id for s in reader(world).sessions()}


def test_config_dirs_come_from_the_settings_file(tmp_path, monkeypatch):
    home = tmp_path / "home"
    work = home / ".claude-work"
    work.mkdir(parents=True)
    listing = tmp_path / "claude.json"
    assert locations.config_dirs(home, listing) == [home / ".claude"]
    listing.write_text(json.dumps({"config_dirs": [str(work), str(home / "missing"), str(work), 3]}))
    assert locations.config_dirs(home, listing) == [home / ".claude", work]
    listing.write_text("not json")
    assert locations.config_dirs(home, listing) == [home / ".claude"]
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(work))
    assert locations.config_dirs(home, listing) == [work]
    assert locations.config_key(work, home) == str(work)
    assert locations.config_key(home / ".claude", home) == ""
    assert locations.config_dir_for("", home) == home / ".claude"
    assert settings.settings_files([work]) == [work / "settings.json"]


def test_extra_account_hook_and_resume(world, tmp_path):
    project, work = extra_account(world)
    launched = []

    def launcher(session, cwd, prompt, folder, config=""):
        launched.append((session, cwd, config))
        return "mylinux-claude-test"

    settings_file = tmp_path / "settings.json"
    settings.install(settings_file, tmp_path / "share" / "claude-hook.py", tmp_path / "inbox")
    claude = sessions.Claude(reader(world, work), Inbox(tmp_path / "inbox"), settings_file, launcher)
    assert claude.sessions()["hook"] is False
    assert claude.reply(S_WORK, "olha", "pc")["message"].startswith("Na fila. O gancho do MyLinux está desligado")
    assert claude.reply(S_OPEN, "olha", "pc")["message"] == "Mandada: entra no próximo passo do Claude"
    claude.reply(S_WORK_RUN, "segue", "phone")
    assert launched == [(S_WORK_RUN, str(project), str(work))]


def test_shared_projects_folder_is_read_once(world):
    work = world["home"] / ".claude-work"
    (work / "sessions").mkdir(parents=True)
    (work / "projects").symlink_to(world["projects"])
    runs = [s for s in reader(world, work).sessions() if s.id == S_RUN]
    assert [(s.folder, s.config) for s in runs] == [("~/code", "")]


def test_hook_goes_to_every_config_dir(tmp_path):
    main, work = tmp_path / ".claude", tmp_path / ".claude-work"
    main.mkdir()
    (work / "projects").mkdir(parents=True)
    paths = [main / "settings.json", work / "settings.json"]
    results = settings.install_all([main, work], tmp_path / "claude-hook.py", tmp_path / "inbox")
    assert [r[0] for r in results] == paths and all(settings.installed(p) for p in paths)
    assert settings.installed_anywhere([main, work])
    assert [r[0] for r in settings.remove_all([main, work])] == paths
    assert not settings.installed_anywhere([main, work])


def test_headless_process_counts_as_running(world):
    path = world["projects"] / slug(str(world["code"])) / f"{S_RUN}.jsonl"
    assert {s.id: s for s in reader(world).sessions()}[S_RUN].state == "finished"
    fake_proc(world["proc"], 2001, 1, argv=["/x/native-binary/claude", "-p", "--resume", S_RUN, "hello"],
              cwd=world["code"])
    found = {s.id: s for s in reader(world).sessions()}
    assert found[S_RUN].state == "running" and found[S_RUN].pid == 2001
    os.utime(path, (time.time() - 600, time.time() - 600))
    (world["proc"] / "2001" / "cmdline").write_bytes(
        b"\0".join(a.encode() for a in ["claude", "-p", "x", "--name", "Relatório da noite"]) + b"\0")
    assert {s.id: s for s in reader(world).sessions()}[S_RUN].state == "running"


def test_reads_only_the_end_and_then_what_grew(world, monkeypatch):
    monkeypatch.setattr(transcript, "INITIAL_BYTES", 4000)
    path = world["projects"] / slug(str(world["app"])) / f"{S_OPEN}.jsonl"
    cwd = str(world["app"])
    write_lines(path, [user(f"request {n}", cwd=cwd) for n in range(200)])
    first = reader(world)
    session = next(s for s in first.sessions() if s.id == S_OPEN)
    texts = [i.text for i in session.transcript.items]
    assert texts[-1] == "request 199" and len(texts) < 60
    assert all(t.startswith("request ") for t in texts)
    generation = session.transcript.generation
    last = session.transcript.seq

    with path.open("a", encoding="utf-8") as handle:
        handle.write(assistant([{"type": "text", "text": "pronto"}], cwd=cwd) + "\n")
        handle.write('{"type":"user","message":{"content":"half')
    session = next(s for s in first.sessions() if s.id == S_OPEN)
    assert session.transcript.items[-1].text == "pronto"
    assert session.transcript.generation == generation and session.transcript.seq == last + 1
    assert len(session.transcript.items) <= transcript.MAX_ITEMS


def test_step_labels_and_prompts():
    root = "/code/app"
    assert transcript.step_label("Read", {"file_path": "/code/app/a.py"}, root) == "Leu a.py"
    assert transcript.step_label("Bash", {"command": "ls -la\nfoo"}, root) == "Rodou: ls -la"
    assert transcript.step_label("Skill", {"skill": "review"}, root) == "Usou /review"
    assert transcript.step_label("mcp__claude_ai_Linear__save_issue", {}, root) == "Usou save issue"
    assert transcript.step_label("NotebookEdit", {"notebook_path": "/code/app/n.ipynb"}, root) == "Editou n.ipynb"
    assert transcript.prompt_text("<local-command-stdout>x</local-command-stdout>") is None
    assert transcript.prompt_text([{"type": "image"}, {"type": "text", "text": "olha"}]) == "olha [1 imagem]"
    assert transcript.prompt_text([{"type": "image"}, {"type": "image"}]) == "[2 imagens]"
    assert transcript.prompt_text("<bash-input>ls</bash-input>") == "! ls"
    assert transcript.prompt_text("[Request interrupted by user]") is None


def test_the_reply_to_the_wake_ring_is_hidden(tmp_path):
    ring = "<task-notification>\n<summary>Mensagem pelo MyLinux</summary>\n</task-notification>\n<system-reminder>\n" \
           f"MyLinux: {hook.RING}\n</system-reminder>"
    task = {"kind": "task-notification", "producer": "session-task"}
    path = tmp_path / f"{S_OPEN}.jsonl"
    write_lines(path, [
        user("Responda só: pronto"),
        assistant([{"type": "text", "text": "pronto"}]),
        user(ring, origin=task),
        assistant([{"type": "thinking", "thinking": ""}]),
        assistant([{"type": "text", "text": "Vou ler a mensagem do MyLinux assim que esta resposta terminar."}]),
        user(f"Stop hook feedback:\n{hook.PREFIX}teste", isMeta=True),
        assistant([{"type": "text", "text": "recebido"}]),
        user("<task-notification>\n<summary>Build</summary>\n</task-notification>", origin=task),
        assistant([{"type": "text", "text": "o build terminou"}]),
        user(ring.replace(hook.RING, f"{hook.FALLBACK} faça isto"), origin=task),
        assistant([{"type": "text", "text": "feito"}]),
    ])
    read = transcript.Transcript(path)
    read.update(path.stat().st_size)
    assert [(i.kind, i.text) for i in read.items] == [
        ("you", "Responda só: pronto"), ("claude", "pronto"), ("claude", "recebido"),
        ("claude", "o build terminou"), ("claude", "feito"),
    ]
    assert hook.RING.startswith(hook.RING_MARK) and hook.RING_MARK not in hook.FALLBACK


def test_messages_sent_through_mylinux_are_marked(tmp_path):
    path = tmp_path / f"{S_OPEN}.jsonl"
    write_lines(path, [user(f"Stop hook feedback:\n{hook.PREFIX}faça o deploy")])
    read = transcript.Transcript(path)
    read.update(path.stat().st_size)
    assert [(i.kind, i.text) for i in read.items] == [("mylinux", "faça o deploy")]
    assert read.items[0].to_json() == {"n": 1, "type": "mylinux", "text": "faça o deploy", "time": "2026-11-08T10:00:00.000Z"}


def run_hook(inbox, data, raw=None):
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(Path(hook.__file__)), str(inbox)],
        input=raw if raw is not None else json.dumps(data), capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0 and result.stderr == ""
    return json.loads(result.stdout) if result.stdout else None


def test_inbox_and_hook_deliver_once(tmp_path):
    inbox = Inbox(tmp_path / "inbox")
    assert run_hook(inbox.root, {"hook_event_name": "Stop", "session_id": S_OPEN}) is None

    first = inbox.add(S_OPEN, "  primeiro  ", "phone")
    inbox.add(S_OPEN, "segundo", "pc")
    folder = inbox.root / S_OPEN
    assert folder.stat().st_mode & 0o777 == 0o700 and inbox.root.stat().st_mode & 0o777 == 0o700
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in folder.glob("*.json"))
    assert json.loads(sorted(folder.glob("*.json"))[0].read_text()) == {"text": "primeiro", "created": first.created,
                                                                   "source": "phone"}
    assert [m.text for m in inbox.messages(S_OPEN)] == ["primeiro", "segundo"]
    assert first.to_json()["state"] == "waiting"

    assert run_hook(inbox.root, {"hook_event_name": "PostToolUse", "session_id": S_OPEN, "agent_id": "a1"}) is None
    assert run_hook(inbox.root, {"hook_event_name": "PostToolUse", "session_id": "../" + S_OPEN}) is None
    assert run_hook(inbox.root, {}, raw="not json") is None

    out = run_hook(inbox.root, {"hook_event_name": "PostToolUse", "session_id": S_OPEN, "tool_name": "Bash"})
    assert out == {"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": f"{hook.PREFIX}primeiro\n\n{hook.PREFIX}segundo",
    }}
    messages = inbox.messages(S_OPEN)
    assert [(m.text, m.via) for m in messages] == [("primeiro", "hook"), ("segundo", "hook")]
    assert all(m.to_json()["state"] == "delivered" for m in messages)
    assert all(re.search(r"T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$", m.delivered) for m in messages)
    assert datetime.fromisoformat(messages[0].delivered)
    assert run_hook(inbox.root, {"hook_event_name": "Stop", "session_id": S_OPEN}) is None

    inbox.add(S_OPEN, "pare e faça outra coisa", "phone")
    out = run_hook(inbox.root, {"hook_event_name": "Stop", "session_id": S_OPEN, "stop_hook_active": True})
    assert out == {"decision": "block", "reason": hook.PREFIX + "pare e faça outra coisa"}
    inbox.add(S_RUN, "para a rodada", "pc")
    assert run_hook(inbox.root, {"hook_event_name": "Stop", "session_id": S_OPEN}) is None
    assert len(inbox.pending(S_RUN)) == 1


def test_inbox_claim_release_and_prune(tmp_path):
    inbox = Inbox(tmp_path / "inbox")
    inbox.add(S_RUN, "um", "pc")
    taken = inbox.claim(S_RUN)
    assert [m.text for _p, m in taken] == ["um"] and not inbox.pending(S_RUN)
    assert inbox.messages(S_RUN)[0].via == "resumed"
    inbox.release(S_RUN, taken)
    assert [m.text for m in inbox.messages(S_RUN)] == ["um"] and len(inbox.pending(S_RUN)) == 1
    with pytest.raises(ValueError):
        inbox.add("../../etc", "x", "pc")
    with pytest.raises(ValueError):
        inbox.add(S_RUN, "   ", "pc")

    taken = inbox.claim(S_RUN)
    inbox.mark_resumed(S_RUN)
    (inbox.root / S_RUN / resume.LOG_NAME).write_text("log")
    old = time.time() - 8 * 86400
    for path in (taken[0][0], inbox.root / S_RUN / ".resumed", inbox.root / S_RUN / resume.LOG_NAME):
        os.utime(path, (old, old))
    inbox.prune()
    assert not (inbox.root / S_RUN).exists()


COUCOU = {"hooks": [{"type": "command", "command": "'/home/x/.local/share/coucou/bin/coucou-hook' Stop", "timeout": 10}]}


def test_settings_merge_keeps_everything(tmp_path):
    path = tmp_path / ".claude" / "settings.json"
    path.parent.mkdir()
    original = {
        "model": "opus",
        "env": {"A": "1"},
        "hooks": {event: [json.loads(json.dumps(COUCOU))] for event in ("SessionStart", "PostToolUse", "Stop")},
        "permissions": {"allow": ["Bash(ls:*)"]},
    }
    path.write_text(json.dumps(original, indent=2))
    os.chmod(path, 0o644)
    script = tmp_path / "share" / "claude-hook.py"
    inbox = tmp_path / "share" / "claude-inbox"
    assert not settings.installed(path)

    message, backup = settings.install(path, script, inbox)
    assert "ligado" in message and backup is not None and ".before-mylinux-" in backup.name
    assert json.loads(backup.read_text()) == original and backup.stat().st_mode & 0o777 == 0o600
    assert script.read_bytes() == Path(hook.__file__).read_bytes()
    assert stat.S_IMODE(script.stat().st_mode) == 0o700
    data = json.loads(path.read_text())
    assert path.stat().st_mode & 0o777 == 0o644
    command = settings.hook_command(script, inbox)
    ours = {"hooks": [{"type": "command", "command": command, "timeout": 5}]}
    watch = settings.watch_command(script, inbox)
    assert hook.WATCH_FLAG in watch and watch.endswith(str(inbox))
    watcher = {"hooks": [{"type": "command", "command": watch, "timeout": 7 * 24 * 3600, "asyncRewake": True,
                          "rewakeMessage": settings.WAKE_MESSAGE, "rewakeSummary": settings.WAKE_SUMMARY}]}
    assert data["hooks"]["PostToolUse"] == [COUCOU, ours]
    assert data["hooks"]["Stop"] == [COUCOU, ours, watcher]
    assert data["hooks"]["SessionStart"] == [COUCOU, watcher]
    assert {k: v for k, v in data.items() if k != "hooks"} == {k: v for k, v in original.items() if k != "hooks"}
    assert settings.installed(path)

    assert settings.install(path, script, inbox) == ("o gancho do MyLinux já estava ligado", None)
    assert json.loads(path.read_text()) == data

    message, backup = settings.remove(path)
    assert message == "gancho do MyLinux desligado" and json.loads(backup.read_text()) == data
    assert json.loads(path.read_text()) == original
    assert settings.remove(path) == ("o gancho do MyLinux não estava ligado", None)

    Inbox(inbox).add(S_OPEN, "teste", "pc")
    result = subprocess.run(command, shell=True, input=json.dumps({"hook_event_name": "Stop", "session_id": S_OPEN}),
                            capture_output=True, text=True, timeout=10)
    assert json.loads(result.stdout)["decision"] == "block"


def test_settings_merge_refuses_broken_file(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{broken")
    with pytest.raises(settings.SettingsError):
        settings.install(path, tmp_path / "claude-hook.py", tmp_path / "inbox")
    assert path.read_text() == "{broken"
    assert list(tmp_path.glob("settings.json.*")) == []

    missing = tmp_path / "new" / "settings.json"
    message, backup = settings.install(missing, tmp_path / "claude-hook.py", tmp_path / "inbox")
    assert backup is None
    assert set(json.loads(missing.read_text())["hooks"]) == set(settings.ALL_EVENTS)


def test_partial_hooks_are_not_installed(tmp_path):
    path = tmp_path / "settings.json"
    script, inbox = tmp_path / "claude-hook.py", tmp_path / "inbox"
    full = settings.merged({"hooks": {"Stop": [COUCOU]}}, settings.hook_command(script, inbox),
                           settings.watch_command(script, inbox))
    without_watcher = json.loads(json.dumps(full))
    without_watcher["hooks"]["SessionStart"] = []
    path.write_text(json.dumps(without_watcher))
    assert not settings.installed(path)
    settings.install(path, script, inbox)
    assert settings.installed(path)
    data = json.loads(path.read_text())
    assert sum(1 for e in data["hooks"]["Stop"] if settings.is_ours(e)) == 2 and data["hooks"]["Stop"][0] == COUCOU


@pytest.fixture()
def claude(world, tmp_path):
    launched = []

    def launcher(session, cwd, prompt, folder, config=""):
        launched.append((session, cwd, prompt))
        return "mylinux-claude-test"

    settings_file = tmp_path / "settings.json"
    settings.install(settings_file, tmp_path / "share" / "claude-hook.py", tmp_path / "inbox")
    found = sessions.Claude(reader(world), Inbox(tmp_path / "inbox"), settings_file, launcher)
    found.launched = launched
    return found


def test_reply_waits_for_open_sessions(claude):
    listing = claude.sessions()
    assert listing["hook"] is True and listing["alert"] is None
    out = claude.reply(S_OPEN, "Olha isso", "phone")
    assert out["message"] == "Mandada: entra no próximo passo do Claude"
    assert [(m["text"], m["state"], m["source"]) for m in out["messages"]] == [("Olha isso", "waiting", "phone")]
    out = claude.reply(S_OPEN, "o login", "pc", follow=True)
    assert out["messages"][-1]["text"] == sessions.FOLLOW_PREFIX + "o login"
    assert claude.launched == []
    card = next(c for c in claude.sessions()["sessions"] if c["id"] == S_OPEN)
    assert card["waiting"] == 2 and card["state_text"] == "Trabalhando"
    assert set(card) == {"id", "name", "folder", "type", "state", "state_text", "activity", "summary", "waiting"}

    with pytest.raises(sessions.Refused) as empty:
        claude.reply(S_OPEN, "   ", "pc")
    assert empty.value.status == 400
    with pytest.raises(sessions.Refused) as gone:
        claude.reply(S_CLOSED, "hello", "pc")
    assert gone.value.status == 404
    with pytest.raises(sessions.Refused) as big:
        claude.reply(S_OPEN, "x" * 9000, "pc")
    assert big.value.status == 413


def window_with_socket(world, tmp_path, pid, session, status):
    sock = tmp_path / "cc-socks" / f"{pid}.sock"
    sock.parent.mkdir(exist_ok=True)
    sock.write_text("")
    (world["claude"] / "sessions" / f"{pid}.json").write_text(json.dumps({
        "pid": pid, "sessionId": session, "cwd": str(world["app"]), "procStart": "555", "status": status,
        "name": f"window-{pid}", "updatedAt": 1_000, "kind": "interactive", "entrypoint": "claude-vscode",
        "messagingSocketPath": str(sock),
    }))
    fake_proc(world["proc"], pid, 555)
    return "uds:" + str(sock)


def test_parked_window_is_woken_through_its_socket(world, tmp_path):
    parked = window_with_socket(world, tmp_path, 1006, S_PARKED, "idle")
    busy = window_with_socket(world, tmp_path, 1007, S_BUSY, "busy")
    settings_file = tmp_path / "settings.json"
    settings.install(settings_file, tmp_path / "claude-hook.py", tmp_path / "inbox")
    woke = []
    claude = sessions.Claude(reader(world), Inbox(tmp_path / "inbox"), settings_file,
                             send_wake=lambda to, config: (woke.append(to), (True, ""))[1],
                             background=lambda work: work())
    assert "o MyLinux acorda ela" in claude.detail(S_PARKED)["delivery"]

    out = claude.reply(S_PARKED, "segue com o vídeo", "phone")
    assert out["message"] == "Mandada: o MyLinux está acordando a sessão, entra em uns segundos"
    assert woke == [parked]
    now = time.time()
    claude.tick(now)
    assert woke == [parked]
    for step in range(1, 5):
        claude.tick(now + step * (sessions.wake.WAKE_AGAIN_S + 1))
    assert woke == [parked] * sessions.wake.WAKE_TRIES
    claude.reply(S_PARKED, "e mais isto", "phone")
    assert woke == [parked] * (sessions.wake.WAKE_TRIES + 1)

    claude.inbox.add(S_BUSY, "olha isto", "phone")
    claude.tick(now + 5)
    assert busy not in woke
    claude.tick(now + sessions.BUSY_WAKE_S + 60)
    assert busy in woke

    failing = sessions.Claude(reader(world), Inbox(tmp_path / "inbox2"), settings_file,
                              send_wake=lambda to, config: (False, "não confirmou"), background=lambda work: work())
    assert failing.reply(S_PARKED, "hello", "pc")["message"].startswith("Mandada: o MyLinux está acordando")
    assert failing.inbox.pending(S_PARKED)


def test_reply_to_a_finished_run_resumes_it(claude, world):
    claude.inbox.add(S_RUN, "chegou tarde", "pc")
    out = claude.reply(S_RUN, "e agora isto", "phone")
    assert out["message"] == "A rodada continuou com a sua mensagem"
    assert claude.launched == [(S_RUN, str(world["code"]),
                                f"{hook.PREFIX}chegou tarde\n\n{hook.PREFIX}e agora isto")]
    assert [(m["state"], m["via"]) for m in out["messages"]] == [("delivered", "resumed"), ("delivered", "resumed")]
    assert next(c for c in claude.sessions()["sessions"] if c["id"] == S_RUN)["state"] == "running"
    claude.reply(S_RUN, "mais uma", "pc")
    assert len(claude.launched) == 1


def test_resume_failure_puts_messages_back(claude):
    def broken(*_args, **_kwargs):
        raise resume.ResumeError("sem claude")

    claude._launch = broken
    with pytest.raises(sessions.Refused) as failed:
        claude.reply(S_RUN, "hello", "pc")
    assert failed.value.status == 503 and "sem claude" in str(failed.value)
    assert [m.to_json()["state"] for m in claude.inbox.messages(S_RUN)] == ["waiting"]


def test_tick_resumes_runs_that_finished_with_mail(claude):
    claude.inbox.add(S_RUN, "segue", "phone")
    claude.inbox.add(S_RUNNING, "espera o gancho", "phone")
    claude.tick()
    assert [launch[0] for launch in claude.launched] == [S_RUN]
    assert claude.inbox.pending(S_RUNNING)


def test_detail_is_incremental(claude):
    full = claude.detail(S_OPEN)
    assert not full["partial"] and [i["type"] for i in full["items"]] == ["you", "claude", "step", "step", "you"]
    assert full["delivery"] == "A mensagem entra no próximo passo do Claude nesta sessão." + sessions.ANSWER_TIP
    assert set(full) == {"session", "items", "generation", "partial", "messages", "delivery", "hook", "version"}
    last = full["items"][-1]["n"]
    same = claude.detail(S_OPEN, last, full["generation"])
    assert same["partial"] and same["items"] == []
    other = claude.detail(S_OPEN, last, "other")
    assert not other["partial"] and len(other["items"]) == 5
    assert "rodada nova" in claude.detail(S_RUN)["delivery"]
    with pytest.raises(sessions.Refused):
        claude.detail("not-a-uuid")


def test_detail_waits_for_a_change(claude, monkeypatch):
    monkeypatch.setattr(sessions, "WAIT_STEP_S", 0.01)
    first = claude.detail(S_OPEN)
    last, version = first["items"][-1]["n"], first["version"]
    assert claude.detail(S_OPEN, last, first["generation"])["version"] == version
    started = time.monotonic()
    same = claude.detail(S_OPEN, last, first["generation"], wait=0.3, version=version)
    assert same["version"] == version and same["items"] == [] and time.monotonic() - started >= 0.3
    calls = []
    real = claude._detail

    def counting(*args):
        calls.append(1)
        if len(calls) == 3:
            claude.inbox.add(S_OPEN, "chegou agora", "phone")
        return real(*args)

    monkeypatch.setattr(claude, "_detail", counting)
    changed = claude.detail(S_OPEN, last, first["generation"], wait=20, version=version)
    assert changed["version"] != version and changed["messages"][-1]["text"] == "chegou agora"
    assert len(calls) == 3
    assert claude.detail(S_OPEN, wait=sessions.MAX_WAIT_S + 100, version="")["version"]


def test_resume_command_keeps_the_text_as_is(tmp_path):
    argv = resume.command(Path("/bin/claude"), S_RUN, "/code", "custa $5 e 100%", tmp_path / "r.log", "u1", "/usr/bin")
    assert argv[:3] == [argv[0], "--user", "--collect"] and "--expand-environment=no" in argv
    assert argv[-1] == "custa $5 e 100%" and argv[argv.index("--resume") + 1] == S_RUN
    assert "--permission-mode" in argv and "enable" not in argv
    assert not [a for a in argv if "CLAUDE_CONFIG_DIR" in a]


def test_resume_uses_the_session_config_dir(tmp_path):
    argv = resume.command(Path("/bin/claude"), S_WORK, "/work", "hello", tmp_path / "r.log", "u1", "/usr/bin",
                          "/home/x/.claude-work")
    assert argv.index("--setenv=CLAUDE_CONFIG_DIR=/home/x/.claude-work") < argv.index("--")


def test_claude_binary_looks_only_inside_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    tools = tmp_path / "bin"
    tools.mkdir()
    on_path = tools / "claude"
    on_path.write_text("#!/bin/sh\nexit 1\n")
    on_path.chmod(0o755)
    monkeypatch.setenv("PATH", str(tools))
    assert resume.claude_binary(home) is None
    local = home / ".local/bin/claude"
    local.parent.mkdir(parents=True)
    local.write_text("#!/bin/sh\nexit 1\n")
    local.chmod(0o755)
    assert resume.claude_binary(home) == local
    bundled = home / ".vscode/extensions/anthropic.claude-code-2.0.1-linux-x64/resources/native-binary/claude"
    bundled.parent.mkdir(parents=True)
    bundled.write_text("#!/bin/sh\nexit 1\n")
    bundled.chmod(0o755)
    assert resume.claude_binary(home) == bundled


@pytest.fixture()
def remote_with_claude(claude, tmp_path, monkeypatch):
    from mylinux.remote import config as remote_config
    from mylinux.remote import pending, server, tls
    from mylinux.remote.api import Api

    monkeypatch.setattr(remote_config, "DIR", tmp_path / "remote")
    monkeypatch.setattr(remote_config, "CONFIG_FILE", tmp_path / "remote" / "remote.json")
    monkeypatch.setattr(tls, "CERT", tmp_path / "remote" / "certificate.pem")
    monkeypatch.setattr(tls, "KEY", tmp_path / "remote" / "key.pem")
    monkeypatch.setattr(tls, "DIR", tmp_path / "remote")
    monkeypatch.setattr(pending, "PENDING_FILE", tmp_path / "pairing.json")
    notes = []
    monkeypatch.setattr(server, "notify", lambda title, body: notes.append(body))
    remote = server.RemoteServer(0, Api(claude=claude))
    remote.start()
    yield remote, notes
    remote.stop()


def test_remote_routes(remote_with_claude, claude):
    from test_remote import call, pair

    remote, notes = remote_with_claude
    assert call(remote, "GET", "/claude")[0] == 401
    assert call(remote, "POST", f"/claude/{S_OPEN}/reply", {"text": "hello"})[0] == 401
    assert claude.inbox.pending(S_OPEN) == []
    token = pair(remote, notes)

    status, listing, _ = call(remote, "GET", "/claude", token=token)
    assert status == 200 and {c["id"] for c in listing["sessions"][:2]} == {S_OPEN, S_RUNNING}
    status, detail, _ = call(remote, "GET", f"/claude/{S_OPEN}", token=token)
    assert status == 200 and detail["session"]["name"] == "Arrumar a barra" and len(detail["items"]) == 5
    last = detail["items"][-1]["n"]
    status, again, _ = call(remote, "GET", f"/claude/{S_OPEN}?since={last}&generation={detail['generation']}",
                            token=token)
    assert status == 200 and again["partial"] and again["items"] == []
    query = f"since={last}&generation={again['generation']}&version={again['version']}&wait=1"
    started = time.monotonic()
    status, waited, _ = call(remote, "GET", f"/claude/{S_OPEN}?{query}", token=token)
    assert status == 200 and waited["version"] == again["version"] and time.monotonic() - started >= 0.9

    status, sent, _ = call(remote, "POST", f"/claude/{S_OPEN}/reply", {"text": "pelo celular", "follow": True},
                           token=token)
    assert status == 200 and sent["messages"][-1]["text"] == sessions.FOLLOW_PREFIX + "pelo celular"
    assert sent["messages"][-1]["source"] == "phone"
    assert call(remote, "POST", f"/claude/{S_OPEN}/reply", {"text": 3}, token=token)[0] == 400
    assert call(remote, "POST", f"/claude/{S_CLOSED}/reply", {"text": "hello"}, token=token)[0] == 404
    assert call(remote, "GET", "/claude/..%2F..%2Fetc", token=token)[0] == 404
    assert call(remote, "POST", "/claude/abc/reply", {"text": "hello"}, token=token)[0] == 404


def test_alert_says_claude_code_is_missing_before_asking_for_the_hook(tmp_path):
    assert not sessions.claude_installed(tmp_path, which=lambda name: None)
    binary = tmp_path / ".local" / "bin" / "claude"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)
    assert sessions.claude_installed(tmp_path, which=lambda name: None)
    assert sessions.claude_installed(tmp_path / "other", which=lambda name: "/usr/bin/claude")
    assert sessions.hook_alert(installed=False) == sessions.NO_CLAUDE
    assert sessions.hook_alert(installed=True) == sessions.NO_HOOK
    assert "não está instalado" in sessions.NO_CLAUDE and sessions.INSTALL_HOOK in sessions.NO_CLAUDE
