#!/usr/bin/env python3
import json
import os
import re
import signal
import sys
import time

PREFIX = "Mensagem pelo MyLinux: "
DELIVERED = "delivered"
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MAX_TEXT = 8000
DELIVERY_EVENTS = ("PostToolUse", "Stop")
VIA_HOOK = "hook"
VIA_WATCHER = "watcher"
VIA_RESUMED = "resumed"

ALERTS = "claude-alerts"
ALERT_CLEAR_STEP = ("PostToolUse", "PostToolUseFailure", "PermissionDenied")
ALERT_CLEAR = ALERT_CLEAR_STEP + ("UserPromptSubmit", "SessionEnd", "StopFailure")
ASK_TYPES = ("permission_prompt", "elicitation_dialog")
PERMISSION = "permission"
QUESTION = "question"
CLEARED = "cleared"
TAIL_BYTES = 256 * 1024
ALERT_TEXT = 240

WATCH_FLAG = "--watch"
WATCHERS = "claude-watchers"
WATCH_EVENTS = ("Stop", "SessionStart")
WATCH_POLL_S = 0.5
WATCH_CHECK_S = 15
WATCH_LIFE_S = 7 * 24 * 3600 - 300
WATCH_GRACE_S = 2.0
RING_RETRY_S = 20.0
WAKE = 2
RING_MARK = "chegou uma mensagem pelo MyLinux para esta"
RING = (RING_MARK + " sessão. O texto entra pelo gancho de parada do MyLinux assim que esta resposta terminar, então "
        "não precisa procurar a mensagem nem fazer nada antes: diga que vai ler a mensagem do MyLinux e encerre a "
        "resposta.")
FALLBACK = "chegou uma mensagem pelo MyLinux e o gancho de parada não entregou; o texto está aqui:"


def _now_iso() -> str:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    return stamp[:-2] + ":" + stamp[-2:] if re.search(r"[+-]\d{4}$", stamp) else stamp


def _is_headless() -> bool:
    return str(os.environ.get("CLAUDE_CODE_ENTRYPOINT") or "").startswith("sdk")


def _pending_names(folder: str) -> list:
    try:
        return sorted(n for n in os.listdir(folder) if n.endswith(".json") and not n.startswith("."))
    except OSError:
        return []


def _read(path: str):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_json(path: str, data) -> None:
    temp = os.path.join(os.path.dirname(path), "." + os.path.basename(path) + ".tmp")
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    os.chmod(temp, 0o600)
    os.replace(temp, path)


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _sibling(inbox: str, name: str) -> str:
    return os.path.join(os.path.dirname(os.path.normpath(inbox)), name)


def alerts_dir(inbox: str) -> str:
    return _sibling(inbox, ALERTS)


def watchers_dir(inbox: str) -> str:
    return _sibling(inbox, WATCHERS)


def _deliver(source: str, target: str, via: str) -> str:
    try:
        os.rename(source, target)
    except OSError:
        return ""
    message = _read(target)
    if message is None:
        return ""
    text = str(message.get("text") or "").strip()[:MAX_TEXT]
    if text:
        try:
            _write_json(target, dict(message, delivered=_now_iso(), via=via))
        except (OSError, TypeError, ValueError):
            pass
    return text


def take(folder: str, via: str = VIA_HOOK) -> list:
    names = _pending_names(folder)
    if not names:
        return []
    done = os.path.join(folder, DELIVERED)
    try:
        os.makedirs(done, mode=0o700, exist_ok=True)
    except OSError:
        return []
    texts = [_deliver(os.path.join(folder, name), os.path.join(done, name), via) for name in names]
    return [text for text in texts if text]


def answer(data: dict, inbox: str):
    event = data.get("hook_event_name")
    session = str(data.get("session_id") or "")
    if event not in DELIVERY_EVENTS or not UUID.match(session):
        return None
    if event == "PostToolUse" and data.get("agent_id"):
        return None
    texts = take(os.path.join(inbox, session))
    if not texts:
        return None
    text = "\n\n".join(PREFIX + t for t in texts)
    if event == "Stop":
        return {"decision": "block", "reason": text}
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}


def last_words(transcript: str) -> str:
    try:
        with open(transcript, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - TAIL_BYTES))
            lines = handle.read().splitlines()
    except (OSError, TypeError):
        return ""
    for raw in reversed(lines):
        if b'"type":"assistant"' not in raw and b'"type": "assistant"' not in raw:
            continue
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        content = (item.get("message") or {}).get("content") if isinstance(item, dict) else None
        if isinstance(content, str):
            return content
        texts = [c.get("text", "") for c in content or [] if isinstance(c, dict) and c.get("type") == "text"]
        if texts:
            return "\n".join(t for t in texts if isinstance(t, str))
        if any(isinstance(c, dict) and c.get("type") == "tool_use" for c in content or []):
            return ""
    return ""


def question(text: str) -> str:
    lines = [ln.strip() for ln in str(text or "").strip().splitlines() if ln.strip()]
    for line in reversed(lines[-8:]):
        clean = re.sub(r"[*_`>#]+", "", line).strip()
        is_item = re.match(r"^(?:[-•*]|\d+[.)])\s", line) is not None
        clean = re.sub(r"^[-•\d.)\s]+", "", clean).strip()
        if clean.rstrip(" )\"'").endswith("?"):
            return clean[:ALERT_TEXT]
        if not is_item:
            return ""
    return ""


class _AlertFile:
    def __init__(self, inbox: str, data: dict) -> None:
        self.folder = alerts_dir(inbox)
        self.session = str(data.get("session_id") or "")
        self.agent = str(data.get("agent_id") or "")[:80]
        self.path = os.path.join(self.folder, self.session + ".json")
        self.base = {"session": self.session, "cwd": str(data.get("cwd") or "")[:400], "time": time.time(),
                     "event": data.get("hook_event_name"), "agent": self.agent}

    def write(self, reason: str, text: str) -> str:
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        _write_json(self.path, dict(self.base, reason=reason, text=text))
        return reason

    def clear(self) -> str:
        _remove(self.path)
        return CLEARED

    def owner(self):
        saved = _read(self.path)
        return None if saved is None else str(saved.get("agent") or "")


def _permission_text(data: dict) -> str:
    tool = str(data.get("tool_name") or "")[:60]
    tool_input = data.get("tool_input")
    what = tool_input.get("description") if isinstance(tool_input, dict) else None
    text = f"Quer usar {tool}" + (f": {str(what)[:160]}" if isinstance(what, str) and what.strip() else "")
    return text[:ALERT_TEXT]


def _closing_question(data: dict) -> str:
    return question(last_words(str(data.get("transcript_path") or "")))


def _on_notification(file: _AlertFile, data: dict):
    kind = str(data.get("notification_type") or "")
    message = str(data.get("message") or "")
    if kind in ASK_TYPES or (not kind and "permission" in message.lower()):
        if file.owner() is None or kind == "elicitation_dialog":
            file.write(PERMISSION, message[:ALERT_TEXT])
        return PERMISSION
    if kind == "idle_prompt" and not file.agent and file.owner() is None:
        asked = _closing_question(data)
        if asked:
            return file.write(QUESTION, asked)
    return None


def alert(data: dict, inbox: str, continues: bool = False):
    if not UUID.match(str(data.get("session_id") or "")) or _is_headless():
        return None
    file = _AlertFile(inbox, data)
    event = data.get("hook_event_name")
    if event == "PermissionRequest":
        return file.write(PERMISSION, _permission_text(data))
    if event == "Notification":
        return _on_notification(file, data)
    if event == "Stop":
        asked = "" if continues else _closing_question(data)
        return file.write(QUESTION, asked) if asked else file.clear()
    if event in ALERT_CLEAR:
        if event in ALERT_CLEAR_STEP and file.owner() not in (None, file.agent):
            return None
        return file.clear()
    return None


def _stat(pid) -> list:
    try:
        with open(f"/proc/{int(pid)}/stat", "rb") as handle:
            raw = handle.read()
        return raw[raw.rindex(b")") + 2:].decode("ascii", "replace").split()
    except (OSError, ValueError, TypeError):
        return []


def started(pid) -> str:
    fields = _stat(pid)
    return fields[19] if len(fields) > 19 else ""


def alive(pid, start="") -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    fields = _stat(pid) if pid > 1 else []
    if len(fields) <= 19 or fields[0] in ("Z", "X"):
        return False
    return not start or fields[19] == str(start)


def _cmdline(pid) -> list:
    try:
        with open(f"/proc/{int(pid)}/cmdline", "rb") as handle:
            return handle.read().split(b"\0")
    except (OSError, ValueError, TypeError):
        return []


def _is_claude(pid: int) -> bool:
    try:
        exe = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
    except OSError:
        exe = ""
    if exe == "claude":
        return True
    args = _cmdline(pid)
    if args and os.path.basename(args[0]) == b"claude":
        return True
    return exe.startswith("node") and any(b"claude" in arg for arg in args[1:3])


def owner(first=None) -> int:
    parent = os.getppid() if first is None else int(first)
    pid = parent
    for _ in range(8):
        if pid <= 1:
            break
        if _is_claude(pid):
            return pid
        fields = _stat(pid)
        try:
            pid = int(fields[1])
        except (IndexError, ValueError):
            break
    return parent


def _session_record(claude_pid) -> dict:
    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    try:
        return _read(os.path.join(config, "sessions", f"{int(claude_pid)}.json")) or {}
    except (TypeError, ValueError):
        return {}


def session_of(claude_pid) -> str:
    return str(_session_record(claude_pid).get("sessionId") or "")


def status_of(claude_pid) -> str:
    return str(_session_record(claude_pid).get("status") or "")


def watching(inbox: str, session: str) -> bool:
    if not UUID.match(str(session or "")):
        return False
    data = _read(os.path.join(watchers_dir(inbox), session + ".json"))
    return bool(data) and alive(data.get("pid"), data.get("start")) and alive(data.get("owner"), data.get("owner_start"))


def _locked(folder: str) -> int:
    import fcntl

    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd = os.open(os.path.join(folder, ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


def _is_watcher_process(record) -> bool:
    return alive(record.get("pid"), record.get("start")) and any(
        WATCH_FLAG.encode() == arg for arg in _cmdline(record.get("pid")))


def _take_over(folder: str, session: str, record: dict) -> None:
    fd = _locked(folder)
    try:
        path = os.path.join(folder, session + ".json")
        old = _read(path)
        if old and old.get("pid") != record["pid"] and _is_watcher_process(old):
            try:
                os.kill(int(old["pid"]), signal.SIGTERM)
            except (OSError, ValueError, TypeError):
                pass
        _write_json(path, record)
    finally:
        os.close(fd)


def _let_go(folder: str, session: str, pid: int) -> None:
    fd = _locked(folder)
    try:
        path = os.path.join(folder, session + ".json")
        old = _read(path)
        if old and old.get("pid") == pid:
            os.remove(path)
    except OSError:
        pass
    finally:
        os.close(fd)


class _Watcher:
    def __init__(self, inbox: str, session: str, event: str, boss: int, stream, poll: float, life: float,
                 check: float, grace: float, retry: float) -> None:
        self.session = session
        self.event = event
        self.boss = boss
        self.boss_start = started(boss)
        self.stream = stream
        self.poll, self.life, self.check, self.grace, self.retry = poll, life, check, grace, retry
        self.me = os.getpid()
        self.folder = watchers_dir(inbox)
        self.mail = os.path.join(inbox, session)
        self.rung_path = os.path.join(self.folder, session + ".rang")
        self.busy = False
        self.stopping = False

    def _on_signal(self, _signum, _frame) -> None:
        if self.busy:
            self.stopping = True
        else:
            raise SystemExit(0)

    def _record(self) -> dict:
        return {"pid": self.me, "start": started(self.me), "owner": self.boss, "owner_start": self.boss_start,
                "since": time.time(), "event": self.event}

    def run(self) -> int:
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(sig, self._on_signal)
        _take_over(self.folder, self.session, self._record())
        try:
            return self._loop()
        finally:
            _let_go(self.folder, self.session, self.me)
            if not _pending_names(self.mail):
                _remove(self.rung_path)

    def _loop(self) -> int:
        now = time.monotonic()
        end, next_check, strikes = now + self.life, now + self.check, 0
        if self.event == "Stop" and self.grace > 0:
            time.sleep(self.grace)
        while time.monotonic() < end and not self.stopping:
            if not alive(self.boss, self.boss_start):
                return 0
            if time.monotonic() >= next_check:
                next_check = time.monotonic() + self.check
                current = session_of(self.boss)
                strikes = strikes + 1 if current and current != self.session else 0
                if strikes >= 2:
                    return 0
            code = self._check_mail()
            if code:
                return code
            time.sleep(self.poll)
        return 0

    def _check_mail(self) -> int:
        names = _pending_names(self.mail)
        if not names or status_of(self.boss) not in ("idle", ""):
            return 0
        rung = {n: t for n, t in (_read(self.rung_path) or {}).items() if n in names}
        fresh = [n for n in names if n not in rung]
        if fresh:
            rung.update({n: time.time() for n in fresh})
            _write_json(self.rung_path, rung)
            return self._say(RING)
        if time.time() - max(rung.values()) >= self.retry:
            return self._deliver_itself()
        return 0

    def _deliver_itself(self) -> int:
        self.busy = True
        texts = take(self.mail, via=VIA_WATCHER)
        if not texts:
            self.busy = False
            return 0
        _remove(self.rung_path)
        return self._say(FALLBACK + "\n\n" + "\n\n".join(PREFIX + t for t in texts))

    def _say(self, text: str) -> int:
        self.stream.write(text)
        self.stream.flush()
        return WAKE


def watch(data: dict, inbox: str, poll: float = WATCH_POLL_S, life: float = WATCH_LIFE_S, claude_pid=None,
          check: float = WATCH_CHECK_S, grace: float = WATCH_GRACE_S, retry: float = RING_RETRY_S, stream=None) -> int:
    event = data.get("hook_event_name")
    session = str(data.get("session_id") or "")
    if event not in WATCH_EVENTS or not UUID.match(session) or data.get("agent_id") or _is_headless():
        return 0
    boss = owner() if claude_pid is None else int(claude_pid)
    watcher = _Watcher(inbox, session, event, boss, stream or sys.stderr, poll, life, check, grace, retry)
    return watcher.run()


def default_inbox() -> str:
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(data_home, "mylinux", "claude-inbox")


def _run(args: list) -> int:
    watch_mode = bool(args) and args[0] == WATCH_FLAG
    if watch_mode:
        args = args[1:]
    inbox = args[0] if args else default_inbox()
    raw = sys.stdin.read()
    data = json.loads(raw) if raw.strip() else {}
    if not isinstance(data, dict):
        return 0
    if watch_mode:
        return watch(data, inbox)
    out = answer(data, inbox)
    if out is not None:
        sys.stdout.write(json.dumps(out))
        sys.stdout.flush()
    try:
        alert(data, inbox, continues=bool(out and out.get("decision") == "block"))
    except BaseException:
        pass
    return 0


def main(argv=None) -> int:
    try:
        return _run(list(sys.argv[1:] if argv is None else argv))
    except BaseException:
        return 0


if __name__ == "__main__":
    sys.exit(main())
