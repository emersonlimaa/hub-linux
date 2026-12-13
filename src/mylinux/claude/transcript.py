from __future__ import annotations

import json
import re
import secrets
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from mylinux.claude.hook import PREFIX, RING_MARK

MAX_ITEMS = 40
INITIAL_BYTES = 4 * 1024 * 1024
HEAD_BYTES = 64 * 1024
BIG_LINE = 256 * 1024
TEXT_LIMIT = 12000
PROMPT_LIMIT = 4000
STEP_LIMIT = 160
TITLE_LIMIT = 120

YOU = "you"
FROM_MYLINUX = "mylinux"
CLAUDE = "claude"
STEP = "step"

MARKERS = (b'"type":"assistant"', b'"type":"user"', b'"type":"custom-title"', b'"type":"ai-title"', b'"type":"system"')
NOISE = ("<local-command", "<system-reminder", "<command-stdout", "<user-memory-input", "<task-notification")
RING_ORIGINS = ("task-notification", "peer")


def clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def one_line(text: str, limit: int) -> str:
    return clip(" ".join(text.split()), limit)


def plain(text: str) -> str:
    text = re.sub(r"`{3}.*?(`{3}|$)", " ", text, flags=re.S)
    text = re.sub(r"(\*\*|__|`)", "", text)
    return re.sub(r"(^|\n)\s*(#+|[-*]|\d+\.)\s+", r"\1", text)


FILE_STEPS = {
    "Read": ("Leu ", "file_path"),
    "Write": ("Escreveu ", "file_path"),
    "Edit": ("Editou ", "file_path"),
    "MultiEdit": ("Editou ", "file_path"),
    "NotebookEdit": ("Editou ", "notebook_path"),
}
TASK_TOOLS = ("TodoWrite", "TaskCreate", "TaskUpdate")


def _relative(path: str, root: str) -> str:
    base = root.rstrip("/")
    return path[len(base) + 1:] if root and path.startswith(base + "/") else path


def _describe_step(name: str, get, root: str) -> str:
    if name in FILE_STEPS:
        verb, key = FILE_STEPS[name]
        return verb + _relative(get(key), root)
    if name == "Bash":
        command = get("command").strip()
        return "Rodou: " + (get("description") or (command.splitlines()[0] if command else ""))
    if name in ("Grep", "Glob"):
        return "Procurou " + get("pattern")
    if name == "WebSearch":
        return f"Buscou na web: {get('query')}"
    if name == "WebFetch":
        return "Abriu " + get("url")
    if name == "Skill":
        return "Usou /" + get("skill")
    if name in ("Agent", "Task"):
        return "Pediu a um agente: " + (get("description") or get("prompt"))
    if name in TASK_TOOLS:
        return "Atualizou a lista de tarefas"
    if name.startswith("mcp__"):
        return "Usou " + name.split("__", 2)[-1].replace("_", " ")
    return "Usou " + name


def step_label(name: str, data: dict, root: str) -> str:
    data = data if isinstance(data, dict) else {}

    def get(key: str) -> str:
        value = data.get(key)
        return str(value) if value is not None else ""

    return one_line(_describe_step(name, get, root), STEP_LIMIT)


def prompt_text_raw(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _images_note(count: int) -> str:
    return f"[{count} imagem]" if count == 1 else f"[{count} imagens]"


def _text_and_images(content) -> tuple[str, int] | None:
    if isinstance(content, str):
        return content, 0
    if not isinstance(content, list):
        return None
    parts, images = [], 0
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_result":
            return None
        if block.get("type") == "text" and block.get("text"):
            parts.append(str(block["text"]))
        elif block.get("type") == "image":
            images += 1
    return "\n".join(parts), images


def _slash_command(text: str) -> str | None:
    name = re.search(r"<command-name>(.*?)</command-name>", text, re.S)
    if not name:
        return None
    args = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
    return clip(f"{name.group(1).strip()} {args.group(1).strip() if args else ''}", PROMPT_LIMIT)


def prompt_text(content) -> str | None:
    found = _text_and_images(content)
    if found is None:
        return None
    text, images = found[0].strip(), found[1]
    if "<command-name>" in text:
        return _slash_command(text)
    if text.startswith("<bash-input>"):
        shell = re.search(r"<bash-input>(.*?)</bash-input>", text, re.S)
        return clip("! " + shell.group(1).strip(), PROMPT_LIMIT) if shell else None
    if text.startswith(NOISE) or text.startswith("[Request interrupted") or text.startswith("<"):
        return None
    if not text:
        return _images_note(images) if images else None
    if images:
        text += " " + _images_note(images)
    return clip(text, PROMPT_LIMIT)


def _has_tool_result(data: dict, content) -> bool:
    return data.get("toolUseResult") is not None or (
        isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)
    )


@dataclass
class Item:
    seq: int
    kind: str
    text: str
    when: str

    def to_json(self) -> dict:
        return {"n": self.seq, "type": self.kind, "text": self.text, "time": self.when}


@dataclass
class Transcript:
    path: Path
    offset: int = 0
    rest: bytes = b""
    seq: int = 0
    items: deque = field(default_factory=lambda: deque(maxlen=MAX_ITEMS))
    title: str = ""
    ai_title: str = ""
    cwd: str = ""
    entrypoint: str = ""
    session: str = ""
    waiting_tool: bool = False
    ringing: bool = False
    head_read: bool = False
    generation: str = field(default_factory=lambda: secrets.token_hex(4))
    seen: float = field(default_factory=time.time)

    def reset(self) -> None:
        self.offset, self.rest, self.seq = 0, b"", 0
        self.items.clear()
        self.waiting_tool = False
        self.generation = secrets.token_hex(4)

    def add(self, kind: str, text: str, when: str) -> None:
        if not text:
            return
        self.seq += 1
        self.items.append(Item(self.seq, kind, text, when))

    def _titles(self, data: dict) -> bool:
        if data.get("type") == "custom-title":
            self.title = one_line(str(data.get("customTitle") or ""), TITLE_LIMIT) or self.title
            return True
        if data.get("type") == "ai-title":
            self.ai_title = one_line(str(data.get("aiTitle") or ""), TITLE_LIMIT) or self.ai_title
            return True
        return False

    def _metadata(self, data: dict) -> None:
        if data.get("cwd") and not self.cwd:
            self.cwd = str(data["cwd"])
        if data.get("entrypoint") and not self.entrypoint:
            self.entrypoint = str(data["entrypoint"])
        if data.get("sessionId") and not self.session:
            self.session = str(data["sessionId"])

    def line(self, raw: bytes) -> None:
        if len(raw) > BIG_LINE and b'"type":"assistant"' not in raw:
            if b'"type":"user"' in raw and b'"tool_result"' in raw:
                self.waiting_tool = False
            return
        if not any(marker in raw for marker in MARKERS):
            return
        try:
            data = json.loads(raw)
        except ValueError:
            return
        if not isinstance(data, dict) or self._titles(data):
            return
        kind = data.get("type")
        if kind not in ("user", "assistant", "system") or data.get("isSidechain"):
            return
        self._metadata(data)
        message = data.get("message") if isinstance(data.get("message"), dict) else {}
        when = str(data.get("timestamp") or "")
        if kind == "assistant":
            self._assistant(message.get("content"), when)
        elif kind == "user":
            self._user(data, message.get("content"), when)

    def _assistant(self, content, when: str) -> None:
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and str(block.get("text") or "").strip():
                if self.ringing:
                    self.ringing = False
                    continue
                self.add(CLAUDE, clip(str(block["text"]), TEXT_LIMIT), when)
            elif block.get("type") == "tool_use":
                self.ringing = False
                self.add(STEP, step_label(str(block.get("name") or ""), block.get("input") or {}, self.cwd), when)
                self.waiting_tool = True

    def _is_ring(self, data: dict, content) -> bool:
        origin = data.get("origin") if isinstance(data.get("origin"), dict) else {}
        return origin.get("kind") in RING_ORIGINS and RING_MARK in str(origin.get("body") or "") + prompt_text_raw(content)

    def _user(self, data: dict, content, when: str) -> None:
        self.ringing = self._is_ring(data, content)
        if self.ringing:
            return
        if _has_tool_result(data, content):
            self.waiting_tool = False
            return
        if data.get("isMeta") or data.get("isCompactSummary") or data.get("isVisibleInTranscriptOnly"):
            return
        text = prompt_text(content)
        if text is None:
            return
        if PREFIX in text:
            self.add(FROM_MYLINUX, clip(text[text.index(PREFIX) + len(PREFIX):], PROMPT_LIMIT), when)
        else:
            self.add(YOU, text, when)

    def _head_line(self, raw: bytes) -> None:
        if b'"custom-title"' not in raw and b'"ai-title"' not in raw and b'"cwd"' not in raw:
            return
        try:
            data = json.loads(raw)
        except ValueError:
            return
        if not isinstance(data, dict):
            return
        if data.get("type") == "custom-title" and data.get("customTitle") and not self.title:
            self.title = one_line(str(data["customTitle"]), TITLE_LIMIT)
        if data.get("type") == "ai-title" and data.get("aiTitle") and not self.ai_title:
            self.ai_title = one_line(str(data["aiTitle"]), TITLE_LIMIT)
        if data.get("cwd") and not self.cwd and not data.get("isSidechain"):
            self.cwd = str(data["cwd"])
        if data.get("entrypoint") and not self.entrypoint:
            self.entrypoint = str(data["entrypoint"])

    def read_head(self) -> None:
        self.head_read = True
        try:
            with open(self.path, "rb") as handle:
                head = handle.read(HEAD_BYTES)
        except OSError:
            return
        for raw in head.split(b"\n")[:-1]:
            if self.cwd and self.entrypoint and self.title:
                break
            self._head_line(raw)

    def update(self, size: int) -> None:
        self.seen = time.time()
        if not self.head_read:
            self.read_head()
        if size < self.offset:
            self.reset()
        if size == self.offset:
            return
        start = self.offset
        skip_partial = False
        if size - start > 2 * INITIAL_BYTES or (start == 0 and size > INITIAL_BYTES):
            start = size - INITIAL_BYTES
            self.rest = b""
            skip_partial = True
        try:
            with open(self.path, "rb") as handle:
                handle.seek(start)
                chunk = handle.read(size - start)
        except OSError:
            return
        self.offset = start + len(chunk)
        lines = (self.rest + chunk).split(b"\n")
        self.rest = lines.pop()
        if skip_partial and lines:
            lines.pop(0)
        for raw in lines:
            if raw:
                self.line(raw)
