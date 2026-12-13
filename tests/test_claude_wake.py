import json
import subprocess
from pathlib import Path

from gi.repository import GLib

from mylinux.claude import wake
from mylinux.claude.hook import RING


def stream(*rows):
    return "\n".join(json.dumps(r) for r in rows)


def call(to, tool_id="t1"):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": tool_id, "name": "SendMessage", "input": {"to": to, "message": RING}}]}}


def result(tool_id="t1", ok=True):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": tool_id, "content": json.dumps({"success": ok})}]}}


def test_sent_needs_success_for_the_right_window():
    to = "uds:/run/user/1000/cc-socks/42.sock"
    assert wake.sent(stream(call(to), result()), to)
    assert not wake.sent(stream(call(to), result(ok=False)), to)
    assert not wake.sent(stream(call("uds:/other.sock"), result()), to)
    assert not wake.sent(stream({"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}}), to)
    assert not wake.sent("not json", to)


def test_command_carries_only_the_fixed_notice(tmp_path):
    argv = wake.command(tmp_path / "claude", "uds:/x.sock")
    prompt = argv[argv.index("-p") + 1]
    assert RING in prompt and "uds:/x.sock" in prompt
    assert argv[argv.index("--allowedTools") + 1] == "SendMessage"
    assert "--no-session-persistence" in argv and "--strict-mcp-config" in argv
    assert argv[argv.index("--model") + 1] == "haiku"


def test_address_prefers_the_socket_file(tmp_path):
    sock = tmp_path / "1.sock"
    sock.write_text("")
    assert wake.address(str(sock), 1) == "uds:" + str(sock)
    run = tmp_path / "run"
    (run / "cc-socks").mkdir(parents=True)
    (run / "cc-socks" / "999999999.sock").write_text("")
    assert wake.address("", 999999999, run_dir=run) == "uds:" + str(run / "cc-socks" / "999999999.sock")
    assert wake.address(str(tmp_path / "gone.sock"), None) == ""


def test_address_finds_the_socket_in_the_user_runtime_folder():
    sockets = Path(GLib.get_user_runtime_dir()) / "cc-socks"
    sockets.mkdir(parents=True, exist_ok=True)
    (sockets / "999999998.sock").write_text("")
    assert wake.address("", 999999998) == "uds:" + str(sockets / "999999998.sock")
    assert wake.address("", 999999997) == ""


def test_wake_runs_in_the_relay_folder(tmp_path, monkeypatch):
    binary = tmp_path / "claude"
    monkeypatch.setattr(wake.resume, "claude_binary", lambda home=None: binary)
    seen = {}
    to = "uds:/run/user/1000/cc-socks/7.sock"

    def runner(argv, **kwargs):
        seen.update(kwargs, argv=argv)
        return subprocess.CompletedProcess(argv, 0, stdout=stream(call(to), result()), stderr="")

    folder = tmp_path / "relay"
    assert wake.wake(to, "/home/x/.claude-work", folder=folder, runner=runner) == (True, "")
    assert seen["cwd"] == str(folder) and folder.is_dir()
    assert seen["env"]["CLAUDE_CONFIG_DIR"] == "/home/x/.claude-work" and "CLAUDECODE" not in seen["env"]
    assert wake.wake("", folder=folder, runner=runner) == (False, "a janela não tem soquete de mensagens")

    def broken(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 90)

    assert wake.wake(to, folder=folder, runner=broken)[0] is False
    assert wake.relay_folder().name == "relay"


def test_waker_throttles_per_message():
    sent = []
    waker = wake.Waker(lambda to, config: (sent.append((to, config)), (True, ""))[1], background=lambda work: work())
    assert waker.request("s", "uds:/a", "", "m1", now=100)
    assert not waker.request("s", "uds:/a", "", "m1", now=110)
    assert waker.request("s", "uds:/a", "", "m1", force=True, now=111)
    assert waker.request("s", "uds:/a", "", "m1", now=111 + wake.WAKE_AGAIN_S)
    assert not waker.request("s", "uds:/a", "", "m1", force=True, now=1000)
    assert waker.request("s", "uds:/a", "/cfg", "m2", now=1000)
    assert sent == [("uds:/a", "")] * wake.WAKE_TRIES + [("uds:/a", "/cfg")]


def test_waker_survives_a_failing_send():
    def failing(to, config):
        raise RuntimeError("boom")

    waker = wake.Waker(failing, background=lambda work: work())
    assert waker.request("s", "uds:/a", "", "m1", now=1)
    assert waker.request("s", "uds:/a", "", "m2", now=2)
