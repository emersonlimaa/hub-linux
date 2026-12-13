import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from mylinux.claude import hook, sessions
from mylinux.claude.inbox import Inbox

SCRIPT = Path(hook.__file__)
SRC = str(SCRIPT.parents[2])
S = "12345678-1234-4123-8123-123456789abc"
OTHER = "abcdefab-cdef-4abc-8def-abcdefabcdef"


@pytest.fixture()
def env(tmp_path):
    out = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_ENTRYPOINT"}
    out["CLAUDE_CONFIG_DIR"] = str(tmp_path / "account")
    return out


def start(inbox, env, event="Stop", session=S, code=None):
    data = json.dumps({"hook_event_name": event, "session_id": session})
    if code is None:
        argv = [sys.executable, "-I", "-S", str(SCRIPT), hook.WATCH_FLAG, str(inbox)]
    else:
        argv = [sys.executable, "-c", f"import sys; sys.path.insert(0, {SRC!r}); from mylinux.claude "
                f"import hook; sys.exit(hook.watch(__import__('json').loads(sys.stdin.read()), {str(inbox)!r}, "
                f"{code}))"]
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                            text=True)
    proc.stdin.write(data)
    proc.stdin.close()
    return proc


def wait_for(check, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


def record(inbox, session=S):
    try:
        return json.loads((Path(hook.watchers_dir(str(inbox))) / f"{session}.json").read_text())
    except (OSError, ValueError):
        return None


def finish(proc, timeout=5):
    try:
        proc.wait(timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        raise
    return proc.returncode, proc.stdout.read(), proc.stderr.read()


def run_stop(inbox):
    result = subprocess.run([sys.executable, "-I", "-S", str(SCRIPT), str(inbox)], capture_output=True, text=True,
                            input=json.dumps({"hook_event_name": "Stop", "session_id": S}), timeout=10)
    return json.loads(result.stdout) if result.stdout else None


def test_rings_once_and_leaves_the_message_for_the_stop_hook(tmp_path, env):
    inbox = Inbox(tmp_path / "inbox")
    proc = start(inbox.root, env, event="SessionStart")
    try:
        assert wait_for(lambda: hook.watching(str(inbox.root), S))
        assert record(inbox.root)["pid"] == proc.pid and record(inbox.root)["owner"] == hook.owner(os.getpid())
        assert proc.poll() is None
        inbox.add(OTHER, "para outra sessão", "phone")
        time.sleep(0.8)
        assert proc.poll() is None and len(inbox.pending(OTHER)) == 1
        sent = time.monotonic()
        inbox.add(S, "continue com o login", "phone")
        code, out, err = finish(proc)
    finally:
        proc.kill()
    assert time.monotonic() - sent < 2
    assert (code, out, err) == (2, "", hook.RING)
    assert len(inbox.pending(S)) == 1 and record(inbox.root) is None
    assert run_stop(inbox.root) == {"decision": "block", "reason": hook.PREFIX + "continue com o login"}

    proc = start(inbox.root, env, code="poll=0.05, grace=0.1, life=0.6")
    assert finish(proc) == (0, "", "")
    assert not (Path(hook.watchers_dir(str(inbox.root))) / f"{S}.rang").exists()


def test_never_rings_twice_for_the_same_message(tmp_path, env):
    inbox = Inbox(tmp_path / "inbox")
    inbox.add(S, "um", "pc")
    inbox.add(S, "dois", "phone")
    assert finish(start(inbox.root, env, event="SessionStart")) == (2, "", hook.RING)
    proc = start(inbox.root, env, code="poll=0.05, grace=0, retry=0.6")
    time.sleep(0.3)
    assert proc.poll() is None
    code, _out, err = finish(proc)
    assert code == 2 and err == hook.FALLBACK + "\n\n" + hook.PREFIX + "um\n\n" + hook.PREFIX + "dois"
    assert not inbox.pending(S) and [m.via for m in inbox.messages(S)] == ["watcher", "watcher"]
    inbox.add(S, "três", "pc")
    assert finish(start(inbox.root, env, event="SessionStart"))[2] == hook.RING


def test_only_rings_a_stopped_session(tmp_path, env):
    inbox = Inbox(tmp_path / "inbox")
    claude = subprocess.Popen(["sleep", "30"])
    folder = tmp_path / "account" / "sessions"
    folder.mkdir(parents=True)
    file = folder / f"{claude.pid}.json"
    file.write_text(json.dumps({"pid": claude.pid, "sessionId": S, "status": "busy"}))
    inbox.add(S, "hello", "pc")
    proc = start(inbox.root, env, code=f"poll=0.05, claude_pid={claude.pid}, grace=0")
    try:
        time.sleep(0.6)
        assert proc.poll() is None
        file.write_text(json.dumps({"pid": claude.pid, "sessionId": S, "status": "idle"}))
        assert finish(proc) == (2, "", hook.RING)
    finally:
        claude.kill()
        proc.kill()


def test_one_watcher_per_session(tmp_path, env):
    inbox = Inbox(tmp_path / "inbox")
    first = start(inbox.root, env)
    second = None
    try:
        assert wait_for(lambda: (record(inbox.root) or {}).get("pid") == first.pid)
        second = start(inbox.root, env)
        assert finish(first)[0] == 0
        assert record(inbox.root)["pid"] == second.pid
        inbox.add(S, "hello", "pc")
        assert finish(second) == (2, "", hook.RING)
    finally:
        first.kill()
        if second:
            second.kill()


def test_sigterm_and_ignored_events(tmp_path, env):
    inbox = Inbox(tmp_path / "inbox")
    proc = start(inbox.root, env)
    assert wait_for(lambda: record(inbox.root) is not None)
    proc.send_signal(signal.SIGTERM)
    assert finish(proc) == (0, "", "")
    assert record(inbox.root) is None

    inbox.add(S, "stays queued", "pc")
    for event, session in (("PostToolUse", S), ("Stop", "../" + S)):
        assert finish(start(inbox.root, env, event=event, session=session), 3) == (0, "", "")
    assert finish(start(inbox.root, dict(env, CLAUDE_CODE_ENTRYPOINT="sdk-cli")), 3) == (0, "", "")
    assert len(inbox.pending(S)) == 1


def test_leaves_when_claude_closes(tmp_path, env):
    inbox = Inbox(tmp_path / "inbox")
    claude = subprocess.Popen(["sleep", "30"])
    proc = start(inbox.root, env, code=f"poll=0.05, claude_pid={claude.pid}")
    try:
        assert wait_for(lambda: hook.watching(str(inbox.root), S))
        claude.kill()
        claude.wait()
        assert finish(proc)[0] == 0
    finally:
        claude.kill()
        proc.kill()
    inbox.add(S, "later", "pc")
    assert len(inbox.pending(S)) == 1 and record(inbox.root) is None


def test_leaves_when_the_window_moves_to_another_conversation(tmp_path, env):
    inbox = Inbox(tmp_path / "inbox")
    claude = subprocess.Popen(["sleep", "30"])
    folder = tmp_path / "account" / "sessions"
    folder.mkdir(parents=True)
    (folder / f"{claude.pid}.json").write_text(json.dumps({"pid": claude.pid, "sessionId": S}))
    proc = start(inbox.root, env, code=f"poll=0.05, claude_pid={claude.pid}, check=0.1")
    try:
        time.sleep(0.5)
        assert proc.poll() is None
        (folder / f"{claude.pid}.json").write_text(json.dumps({"pid": claude.pid, "sessionId": OTHER}))
        assert finish(proc)[0] == 0
    finally:
        claude.kill()
        proc.kill()


def test_life_ends_without_waking(tmp_path, env):
    inbox = Inbox(tmp_path / "inbox")
    assert finish(start(inbox.root, env, code="poll=0.05, life=0.3"))[0] == 0


def test_owner_is_the_claude_ancestor():
    claude = subprocess.Popen(["bash", "-c", 'exec -a claude bash -c "sleep 30; :"'])
    try:
        def child():
            return next((int(p) for p in os.listdir("/proc")
                         if p.isdigit() and hook._stat(int(p))[1:2] == [str(claude.pid)]), None)

        assert wait_for(lambda: child() is not None and hook._cmdline(claude.pid)[:1] == [b"claude"])
        assert hook.owner(child()) == claude.pid
    finally:
        claude.kill()


def test_delivery_note_and_reply_for_a_stopped_window(tmp_path, monkeypatch):
    stopped = SimpleNamespace(id=S, state="stopped", kind="window", config="", socket="", pid=None)
    assert "acorda ela e entra na hora" in sessions.delivery_note(stopped, True, awake=True)
    assert "o MyLinux acorda ela" in sessions.delivery_note(stopped, True, pokeable=True)
    assert "próxima resposta dela" in sessions.delivery_note(stopped, True)
    assert sessions.INSTALL_HOOK in sessions.delivery_note(stopped, False)

    inbox = Inbox(tmp_path / "inbox")
    claude = sessions.Claude(inbox=inbox, settings_file=tmp_path / "settings.json")
    monkeypatch.setattr(claude, "_find", lambda _id: stopped)
    monkeypatch.setattr(claude, "hook_installed", lambda config="": True)
    assert claude.reply(S, "um", "phone")["message"] == "Na fila: entra quando a sessão voltar a trabalhar"

    folder = Path(hook.watchers_dir(str(inbox.root)))
    folder.mkdir(parents=True)
    me = {"pid": os.getpid(), "start": hook.started(os.getpid()), "owner": os.getpid(),
          "owner_start": hook.started(os.getpid())}
    (folder / f"{S}.json").write_text(json.dumps(me))
    assert claude.reply(S, "dois", "phone")["message"] == "Mandada: a sessão acorda com ela"
    (folder / f"{S}.json").write_text(json.dumps(dict(me, start="1")))
    assert not hook.watching(str(inbox.root), S)
