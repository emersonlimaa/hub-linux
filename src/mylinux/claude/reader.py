from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from mylinux.claude import locations
from mylinux.claude.hook import UUID
from mylinux.claude.processes import Headless, headless_processes, proc_start
from mylinux.claude.transcript import FROM_MYLINUX, YOU, Transcript, one_line, plain

HEADLESS_WINDOW_S = 24 * 3600
HEADLESS_MAX = 20
RUNNING_S = 90
TOOL_RUNNING_S = 30 * 60
RESUMED_GRACE_S = 60
SUMMARY_LIMIT = 160
PROC_CACHE_S = 2.0
NAME_LIMIT = 120

WINDOW = "window"
RUN = "run"
WORKING = "working"
STOPPED = "stopped"
RUNNING = "running"
FINISHED = "finished"
BUSY_STATES = (WORKING, RUNNING)
SUMMARY_PREFIX = {YOU: "Você: ", FROM_MYLINUX: "Pelo MyLinux: "}


def slug(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def iso(when: float) -> str:
    return datetime.fromtimestamp(when).astimezone().isoformat(timespec="seconds")


def folder_label(cwd: str, home: Path) -> str:
    root = str(home).rstrip("/")
    if cwd == root:
        return "~"
    if cwd.startswith(root + "/"):
        return "~/" + cwd[len(root) + 1:]
    return cwd


@dataclass
class Session:
    id: str
    name: str
    folder: str
    cwd: str
    kind: str
    state: str
    activity: float
    transcript: Transcript | None
    pid: int | None = None
    config: str = ""
    socket: str = ""

    @property
    def busy(self) -> bool:
        return self.state in BUSY_STATES

    def summary(self) -> str:
        if self.transcript is None or not self.transcript.items:
            return ""
        last = self.transcript.items[-1]
        return one_line(SUMMARY_PREFIX.get(last.kind, "") + plain(last.text), SUMMARY_LIMIT)


@dataclass
class Window:
    id: str
    cwd: str
    folder: str
    name: str
    status: str
    status_at: float
    config: str = ""


def _session_file(path: Path) -> dict | None:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    pid, session = data.get("pid"), str(data.get("sessionId") or "")
    if not isinstance(pid, int) or str(pid) != path.stem or not UUID.match(session) or not data.get("cwd"):
        return None
    return data


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _matches_title(process: Headless, transcript: Transcript) -> bool:
    title = transcript.title
    return bool(process.name) and process.session is None and process.cwd == transcript.cwd and (
        process.name == title or process.name.startswith(title) or title.startswith(process.name))


class Reader:
    def __init__(self, configs: list[Path] | None = None, proc: Path = Path("/proc"), home: Path | None = None) -> None:
        self.home = home or Path.home()
        self.proc = proc
        self._configs = configs
        self._transcripts: dict[Path, Transcript] = {}
        self._processes: tuple[float, list[Headless]] | None = None

    def configs(self) -> list[Path]:
        return list(self._configs) if self._configs is not None else locations.config_dirs(self.home)

    def config_key(self, config: Path) -> str:
        return locations.config_key(config, self.home)

    def folder_label(self, cwd: str) -> str:
        return folder_label(cwd, self.home)

    def transcript_path(self, session: str, cwd: str, config: Path) -> Path | None:
        projects = config / "projects"
        path = projects / slug(cwd) / f"{session}.jsonl"
        if path.is_file():
            return path
        return next(projects.glob(f"*/{session}.jsonl"), None)

    def _transcript(self, path: Path, only_headless: bool = False) -> Transcript | None:
        try:
            size = path.stat().st_size
        except OSError:
            return None
        transcript = self._transcripts.get(path)
        if transcript is None:
            transcript = self._transcripts[path] = Transcript(path)
        if only_headless:
            if not transcript.head_read:
                transcript.read_head()
            if transcript.entrypoint and not transcript.entrypoint.startswith("sdk"):
                transcript.seen = time.time()
                return None
        transcript.update(size)
        return transcript

    def processes(self) -> list[Headless]:
        now = time.monotonic()
        if self._processes is None or now - self._processes[0] > PROC_CACHE_S:
            self._processes = (now, headless_processes(self.proc))
        return self._processes[1]

    def _live_session_files(self) -> dict[str, tuple[dict, Path]]:
        chosen: dict[str, tuple[dict, Path]] = {}
        for config in self.configs():
            folder = config / "sessions"
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for name in names:
                if not re.fullmatch(r"\d+\.json", name):
                    continue
                data = _session_file(folder / name)
                if data is None:
                    continue
                started = proc_start(self.proc, data["pid"])
                if started is None or str(data.get("procStart") or "") != started:
                    continue
                session = str(data["sessionId"])
                previous = chosen.get(session)
                if previous is None or (data.get("updatedAt") or 0) > (previous[0].get("updatedAt") or 0):
                    chosen[session] = (data, config)
        return chosen

    def windows(self) -> dict[str, Window]:
        found = {}
        for session, (data, config) in self._live_session_files().items():
            cwd = str(data["cwd"])
            at = data.get("statusUpdatedAt") or data.get("updatedAt") or 0
            found[session] = Window(session, cwd, self.folder_label(cwd), str(data.get("name") or "")[:NAME_LIMIT],
                                    str(data.get("status") or ""), at / 1000 if isinstance(at, (int, float)) else 0.0,
                                    self.config_key(config))
        return found

    def _window_session(self, session: str, data: dict, config: Path) -> Session:
        cwd = str(data["cwd"])
        path = self.transcript_path(session, cwd, config)
        transcript = self._transcript(path) if path else None
        activity = (data.get("updatedAt") or 0) / 1000
        if path is not None:
            activity = max(activity, _mtime(path) or 0)
        title = (transcript.title or transcript.ai_title) if transcript else ""
        name = title or str(data.get("name") or "") or session[:8]
        state = WORKING if data.get("status") == "busy" else STOPPED
        return Session(session, name, self.folder_label(cwd), cwd, WINDOW, state, activity, transcript, data["pid"],
                       self.config_key(config), str(data.get("messagingSocketPath") or ""))

    def interactive(self) -> list[Session]:
        return [self._window_session(session, data, config)
                for session, (data, config) in self._live_session_files().items()]

    def _distinct_projects(self) -> list[tuple[Path, Path]]:
        seen: set[str] = set()
        found = []
        for config in self.configs():
            projects = config / "projects"
            real = os.path.realpath(projects)
            if real not in seen:
                seen.add(real)
                found.append((config, projects))
        return found

    def _recent_transcripts(self, skip: set[str], now: float) -> list[tuple[float, Path, Path]]:
        candidates: list[tuple[float, Path, Path]] = []
        for config, projects in self._distinct_projects():
            try:
                folders = [p for p in projects.iterdir() if p.is_dir()]
            except OSError:
                continue
            for folder in folders:
                try:
                    entries = list(os.scandir(folder))
                except OSError:
                    continue
                for entry in entries:
                    session = entry.name[:-6]
                    if not entry.name.endswith(".jsonl") or not UUID.match(session) or session in skip:
                        continue
                    try:
                        mtime = entry.stat().st_mtime
                    except OSError:
                        continue
                    if now - mtime <= HEADLESS_WINDOW_S:
                        candidates.append((mtime, Path(entry.path), config))
        candidates.sort(key=lambda c: c[0], reverse=True)
        return candidates

    def _live_process(self, session: str, transcript: Transcript, processes: list[Headless]) -> Headless | None:
        live = next((p for p in processes if p.session == session), None)
        if live is None and transcript.title:
            live = next((p for p in processes if _matches_title(p, transcript)), None)
        return live

    def _run_session(self, path: Path, mtime: float, config: Path, resumed, now: float) -> Session | None:
        transcript = self._transcript(path, only_headless=True)
        if transcript is None or not transcript.entrypoint.startswith("sdk"):
            return None
        session = path.stem
        processes = self.processes()
        live = self._live_process(session, transcript, processes)
        age = now - mtime
        resumed_at = resumed(session)
        running = (
            live is not None
            or age < RUNNING_S
            or (resumed_at is not None and now - resumed_at < RESUMED_GRACE_S)
            or (transcript.waiting_tool and age < TOOL_RUNNING_S and bool(processes))
        )
        name = transcript.title or transcript.ai_title or "Rodada sem janela"
        return Session(session, name, self.folder_label(transcript.cwd), transcript.cwd, RUN,
                       RUNNING if running else FINISHED, mtime, transcript, live.pid if live else None,
                       self.config_key(config))

    def headless(self, skip: set[str], resumed=lambda session: None, now: float | None = None) -> list[Session]:
        now = now or time.time()
        sessions = []
        for mtime, path, config in self._recent_transcripts(skip, now):
            if len(sessions) >= HEADLESS_MAX:
                break
            found = self._run_session(path, mtime, config, resumed, now)
            if found is not None:
                sessions.append(found)
        return sessions

    def sessions(self, resumed=lambda session: None, now: float | None = None) -> list[Session]:
        windows = self.interactive()
        found = windows + self.headless({s.id for s in windows}, resumed, now)
        found.sort(key=lambda s: (not s.busy, -s.activity))
        self._forget()
        return found

    def _forget(self) -> None:
        old = time.time() - HEADLESS_WINDOW_S
        self._transcripts = {p: t for p, t in self._transcripts.items() if t.seen >= old}
