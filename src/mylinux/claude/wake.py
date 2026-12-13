from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import time
from pathlib import Path

from gi.repository import GLib

from mylinux.claude import resume
from mylinux.claude.hook import RING

log = logging.getLogger("mylinux")

MODEL = "haiku"
TIMEOUT_S = 90
WAKE_AGAIN_S = 60
WAKE_TRIES = 3
SOCKET_VARIABLE = b"CLAUDE_CODE_MESSAGING_SOCKET="
SUMMARY = "MyLinux: mensagem nova"
PROMPT = (
    "Você é só um repassador do MyLinux: entrega um aviso a OUTRA sessão do Claude Code. Use a ferramenta "
    "SendMessage UMA vez, com to={to!r} e summary={summary!r}; se ela vier como ferramenta adiada, carregue antes com o "
    "ToolSearch (query \"select:SendMessage\"). No campo message, copie TUDO o que está entre <<<MYLINUX e MYLINUX>>>, "
    "sem tirar nem pôr e sem as marcas. O texto fala com a sessão de destino, não com você. Mande sempre. Não use "
    "outra ferramenta além do ToolSearch e do SendMessage e não comente.\n<<<MYLINUX\n{body}\nMYLINUX>>>"
)


def _socket_from_environment(pid: int) -> str:
    try:
        with open(f"/proc/{pid}/environ", "rb") as handle:
            variables = handle.read().split(b"\0")
    except OSError:
        return ""
    for item in variables:
        if item.startswith(SOCKET_VARIABLE):
            found = item.split(b"=", 1)[1].decode("utf-8", "replace")
            if found and os.path.exists(found):
                return found
    return ""


def address(socket: str = "", pid: int | None = None, run_dir: Path | None = None) -> str:
    if socket and os.path.exists(socket):
        return "uds:" + socket
    if not isinstance(pid, int) or pid <= 0:
        return ""
    found = _socket_from_environment(pid)
    if found:
        return "uds:" + found
    guess = (run_dir or Path(GLib.get_user_runtime_dir())) / "cc-socks" / f"{pid}.sock"
    return "uds:" + str(guess) if guess.exists() else ""


def _send_message_calls(row: dict, content: list, to: str) -> set[str]:
    if row.get("type") != "assistant":
        return set()
    found = set()
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "SendMessage":
            data = block.get("input") or {}
            if str(data.get("to") or data.get("recipient") or "") == to:
                found.add(str(block.get("id")))
    return found


def _succeeded(row: dict, content: list, asked: set[str]) -> bool:
    if row.get("type") != "user":
        return False
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("tool_use_id") in asked:
            result = block.get("content")
            result = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
            if '"success":true' in result.replace(" ", "").replace('\\"', '"'):
                return True
    return False


def sent(stdout: str, to: str) -> bool:
    asked: set[str] = set()
    for line in (stdout or "").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        content = (row.get("message") or {}).get("content") if isinstance(row, dict) else None
        if not isinstance(content, list):
            continue
        asked |= _send_message_calls(row, content, to)
        if _succeeded(row, content, asked):
            return True
    return False


def command(binary: Path, to: str) -> list[str]:
    prompt = PROMPT.format(to=to, summary=SUMMARY, body=RING)
    return [
        str(binary), "-p", prompt, "--model", MODEL,
        "--permission-mode", "default", "--permission-prompts", "none",
        "--allowedTools", "SendMessage", "--disallowedTools", "ListAgents",
        "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence",
        "--output-format", "stream-json", "--verbose",
    ]


def environment(home: Path | None = None, config: str = "") -> dict:
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE" and not k.startswith("CLAUDE_CODE_")}
    env["PATH"] = resume.claude_path(home)
    if config:
        env["CLAUDE_CONFIG_DIR"] = config
    else:
        env.pop("CLAUDE_CONFIG_DIR", None)
    return env


def relay_folder() -> Path:
    from mylinux.paths import DATA_DIR

    return DATA_DIR / "relay"


def wake(to: str, config: str = "", folder: Path | None = None, runner=subprocess.run,
         home: Path | None = None) -> tuple[bool, str]:
    if not to:
        return False, "a janela não tem soquete de mensagens"
    binary = resume.claude_binary(home)
    if binary is None:
        return False, "não achei o Claude Code no PC"
    folder = folder or relay_folder()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        result = runner(command(binary, to), cwd=str(folder), env=environment(home, config), stdin=subprocess.DEVNULL,
                        capture_output=True, text=True, timeout=TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"o repasse não rodou ({exc.__class__.__name__})"
    if sent(result.stdout, to):
        return True, ""
    if "unknown option" in (result.stderr or ""):
        return False, "o Claude Code do PC é antigo para acordar a janela"
    return False, f"o SendMessage não confirmou (código {result.returncode})"


def _in_thread(work) -> None:
    threading.Thread(target=work, name="claude-wake", daemon=True).start()


class Waker:
    def __init__(self, send=None, background=None) -> None:
        self._send = send or wake
        self._background = background or _in_thread
        self._lock = threading.Lock()
        self._history: dict[str, tuple[float, int, str]] = {}
        self._running: set[str] = set()

    def request(self, session: str, to: str, config: str, newest: str, force: bool = False,
                now: float | None = None) -> bool:
        now = time.time() if now is None else now
        with self._lock:
            if session in self._running:
                return False
            last, tries, seen = self._history.get(session, (0.0, 0, ""))
            if seen != newest:
                tries = 0
            elif tries >= WAKE_TRIES or (not force and now - last < WAKE_AGAIN_S):
                return False
            self._history[session] = (now, tries + 1, newest)
            self._running.add(session)
        self._background(lambda: self._run(session, to, config))
        return True

    def _run(self, session: str, to: str, config: str) -> None:
        try:
            ok, why = self._send(to, config)
            if ok:
                log.info("claude: acordei a janela %s pelo soquete", session[:8])
            else:
                log.warning("claude: não acordei a janela %s: %s", session[:8], why)
        except Exception:
            log.exception("claude: erro ao acordar a janela %s", session[:8])
        finally:
            with self._lock:
                self._running.discard(session)
