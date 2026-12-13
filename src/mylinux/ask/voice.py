from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from mylinux import pyenv
from mylinux.ask.wake import DEFAULT_NAME, clean_name, is_stop, request_after_call, vocabulary
from mylinux.paths import CACHE_DIR, DATA_DIR
from mylinux.pyenv import uv_binary

log = logging.getLogger("mylinux")

VOICE_DIR = DATA_DIR / "voice"
VENV = VOICE_DIR / "venv"
SETTINGS_FILE = DATA_DIR / "ask" / "voice.json"
STATE_FILE = CACHE_DIR / "voice-state.json"
LOG_FILE = CACHE_DIR / "voice-listener.log"
LISTENER = Path(__file__).with_name("whisper_listener.py")
VOCABULARY_FILE = CACHE_DIR / "voice-vocabulary.txt"
MODELS = {"turbo": "large-v3-turbo", "small": "small"}
MODEL = "turbo"
ARMED_S = 8.0
VOCABULARY_EVERY_S = 900
RETRY_S = (5, 15, 60)
SOUND = Path("/usr/share/sounds/freedesktop/stereo/message.oga")
PACKAGE = "faster-whisper==1.2.1"
PYTHON = "3.12"
CUDA_LIBS = ("libcublas.so.12", "libcublasLt.so.12", "libcudnn.so.9", "libcudnn_ops.so.9", "libcudnn_cnn.so.9",
             "libcudnn_adv.so.9", "libcudnn_graph.so.9", "libcudnn_heuristic.so.9",
             "libcudnn_engines_precompiled.so.9", "libcudnn_engines_runtime_compiled.so.9")
CUDA_REQUIRED = 4
CUDA_WHEEL_DIRS = ("nvidia/cublas/lib", "nvidia/cudnn/lib")
CUDA_PACKAGES = ("nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*")
NVIDIA_DRIVER = Path("/proc/driver/nvidia/version")
GPU = "cuda"
CPU = "cpu"

LOADING = "loading"
READY = "ready"
SPEAKING = "speaking"
PARTIAL = "partial"
SILENCE = "silence"
PHRASE = "phrase"
ERROR = "error"
WARNING = "warning"

NOT_PREPARED = "A voz do PC não está preparada: na página Pedir ao PC, clique em Preparar."
SERVICE_DOWN = "O serviço do MyLinux não está rodando: a escuta começa quando ele voltar."


def pc_terms() -> list[str]:
    from mylinux.ask import local_ai
    from mylinux.ask.agent import context
    from mylinux.ask.controls import shared_smarthome

    try:
        catalog = local_ai.catalog(context(), shared_smarthome())
    except Exception:
        log.debug("voz: sem o catálogo do PC para o vocabulário", exc_info=True)
        return []
    terms = [name for name, _kind in catalog.smarthome]
    terms += [name for _ident, name in catalog.routines]
    terms += [name for name, _url in catalog.sites]
    names = {a.id: a.name for a in catalog.apps}
    return terms + [names[d] for d in _dock_apps() if d in names]


def _dock_apps() -> list[str]:
    try:
        from gi.repository import Gio

        return list(Gio.Settings.new("org.gnome.shell").get_strv("favorite-apps"))
    except Exception:
        return []


def _wheel_dirs(venv: Path) -> list[Path]:
    return [site / folder for site in sorted(venv.glob("lib/python*/site-packages"))
            for folder in CUDA_WHEEL_DIRS if (site / folder).is_dir()]


def system_libraries() -> set[str]:
    try:
        listing = subprocess.run([shutil.which("ldconfig") or "/sbin/ldconfig", "-p"], capture_output=True,
                                 text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {line.split()[0] for line in listing.splitlines()[1:] if line.strip()}


def cuda_libs(venv: Path | None = None, system: set[str] | None = None) -> list[Path] | None:
    folders = _wheel_dirs(venv or VENV)
    system = system_libraries() if system is None else system
    found = all(lib in system or any((folder / lib).exists() for folder in folders)
                for lib in CUDA_LIBS[:CUDA_REQUIRED])
    return folders if found else None


def ready() -> bool:
    return pyenv.has_modules(VENV, "faster_whisper")


def _install_cuda(uv: str, say) -> None:
    if not NVIDIA_DRIVER.exists() or cuda_libs() is not None:
        return
    say("instalando as bibliotecas CUDA para usar a placa de vídeo da NVIDIA…")
    try:
        subprocess.run([uv, "pip", "install", "--python", str(pyenv.python_of(VENV)), *CUDA_PACKAGES], check=True,
                       capture_output=True, text=True)
    except subprocess.CalledProcessError:
        say("as bibliotecas CUDA não instalaram: a voz vai usar o processador")


def prepare(say=print) -> bool:
    uv = uv_binary()
    if uv is None:
        say(pyenv.MISSING_UV)
        return False
    if not pyenv.prepare(uv, VENV, PYTHON, "da voz", (PACKAGE,), "o faster-whisper", say):
        return False
    _install_cuda(uv, say)
    return ready()


def _save_json(target: Path, data: dict, folder_mode: int = 0o777) -> None:
    target.parent.mkdir(parents=True, exist_ok=True, mode=folder_mode)
    tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)


@dataclass
class VoiceSettings:
    on: bool = False
    model: str = MODEL
    name: str = DEFAULT_NAME

    @classmethod
    def load(cls, path: Path | None = None) -> VoiceSettings:
        try:
            raw = json.loads((path or SETTINGS_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        model = raw.get("model") if raw.get("model") in MODELS else MODEL
        return cls(on=raw.get("on") is True, model=model, name=clean_name(raw.get("name")) or DEFAULT_NAME)

    def save(self, path: Path | None = None) -> None:
        _save_json(path or SETTINGS_FILE, asdict(self), folder_mode=0o700)


def set_enabled(on: bool, path: Path | None = None) -> VoiceSettings:
    return update(path, on=on)


def update(path: Path | None = None, **changes) -> VoiceSettings:
    settings = VoiceSettings.load(path)
    if "model" in changes and changes["model"] not in MODELS:
        raise ValueError(f"modelo desconhecido: use {' ou '.join(MODELS)}")
    if "name" in changes:
        name = clean_name(changes["name"])
        if name is None:
            raise ValueError("o nome precisa ter de 2 a 24 letras (até três palavras), sem números")
        changes["name"] = name
    for key, value in changes.items():
        setattr(settings, key, value)
    settings.save(path)
    return settings


@dataclass
class VoiceState:
    pid: int = 0
    loading: bool = False
    listening: bool = False
    speaking: bool = False
    partial: str = ""
    heard: str = ""
    heard_at: int = 0
    request: bool = False
    waiting: bool = False
    device: str = ""
    error: str = ""

    def save(self, path: Path | None = None) -> None:
        _save_json(path or STATE_FILE, asdict(self))

    @classmethod
    def load(cls, path: Path | None = None) -> VoiceState:
        try:
            raw = json.loads((path or STATE_FILE).read_text(encoding="utf-8"))
            return cls(**{k: v for k, v in raw.items() if k in cls.__dataclass_fields__})
        except (OSError, ValueError, TypeError, AttributeError):
            return cls()


def _alive(pid: int) -> bool:
    return pid > 0 and Path(f"/proc/{pid}").exists()


def summary(settings_path: Path | None = None, state_path: Path | None = None) -> dict:
    settings = VoiceSettings.load(settings_path)
    state = VoiceState.load(state_path)
    alive = settings.on and _alive(state.pid)
    data = {
        "on": settings.on,
        "prepared": ready(),
        "model": settings.model,
        "name": settings.name,
        "device": state.device if alive else "",
        "loading": alive and state.loading,
        "listening": alive and state.listening,
        "speaking": alive and state.listening and state.speaking,
        "partial": state.partial if alive and state.speaking else "",
        "waiting": alive and state.waiting,
        "heard": state.heard,
        "heardAt": state.heard_at,
        "request": state.request,
        "error": state.error if settings.on else "",
    }
    if settings.on and not alive and not data["error"]:
        data["error"] = SERVICE_DOWN
    return data


def beep() -> None:
    if not SOUND.exists() or shutil.which("pw-play") is None:
        return
    try:
        subprocess.Popen(["pw-play", "--volume", "0.6", str(SOUND)], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def _ask_pc(text: str) -> None:
    from mylinux.ask.launcher import shared
    from mylinux.ask.store import PC

    shared().ask(text, PC, voice=True)


def _listener_threads() -> int:
    return max(2, min(8, (os.cpu_count() or 4) // 3))


@dataclass
class Listener:
    ask: object = None
    spawn: object = subprocess.Popen
    clock: object = time.monotonic
    sound: object = beep
    terms: object = pc_terms
    cuda: object = cuda_libs
    settings_path: Path | None = None
    state_path: Path | None = None
    vocabulary_path: Path | None = None
    state: VoiceState = field(default_factory=VoiceState)
    _proc: object = None
    _model: str = ""
    _name: str = DEFAULT_NAME
    _terms: list = field(default_factory=list)
    _vocabulary: str = ""
    _device: str = ""
    _cpu_only: bool = False
    _failures: int = 0
    _retry_at: float = 0.0
    _not_ready: bool = False
    _armed_until: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def start(self) -> None:
        from gi.repository import GLib

        self._replace_state(VoiceState(pid=os.getpid()))
        self.tick()
        GLib.timeout_add(1000, lambda: self.tick() or True)
        self._refresh_terms()
        GLib.timeout_add_seconds(VOCABULARY_EVERY_S, lambda: self._refresh_terms() or True)

    def stop(self) -> None:
        self._close()

    def _refresh_terms(self) -> None:
        def run() -> None:
            try:
                terms = list(self.terms())
            except Exception:
                log.debug("voz: sem os nomes do PC", exc_info=True)
                return
            if terms:
                self._terms = terms
                self._write_vocabulary()

        threading.Thread(target=run, name="mylinux-voice-vocabulary", daemon=True).start()

    def _write_vocabulary(self) -> None:
        text = vocabulary(self._name, self._terms)
        if text == self._vocabulary:
            return
        target = self.vocabulary_path or VOCABULARY_FILE
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, target)
            self._vocabulary = text
        except OSError:
            log.exception("voz: não deu para gravar o vocabulário")

    def tick(self) -> None:
        settings = VoiceSettings.load(self.settings_path)
        if settings.name != self._name:
            self._name = settings.name
            self._write_vocabulary()
        if self._proc is not None and (not settings.on or settings.model != self._model):
            self._close()
            self._reset_failures()
            self._replace_state(VoiceState(pid=os.getpid()))
            return
        if not settings.on:
            self._clear_error()
            return
        if self._not_ready and ready():
            self._not_ready = False
            self._reset_failures()
        if self._proc is None and self._failures <= len(RETRY_S) and self.clock() >= self._retry_at:
            self._open(settings.model)

    def _reset_failures(self) -> None:
        self._failures, self._retry_at = 0, 0.0

    def _clear_error(self) -> None:
        if not (self._failures or self.state.error):
            return
        self._reset_failures()
        with self._lock:
            self.state.error = ""
        self._save()

    def _replace_state(self, state: VoiceState) -> None:
        with self._lock:
            self.state = state
        self._save()

    def _argv(self, model: str, device: str) -> list[str]:
        return [str(pyenv.python_of(VENV)), "-I", str(LISTENER), "--model", MODELS[model], "--threads",
                str(_listener_threads()), "--device", device, "--vocabulary",
                str(self.vocabulary_path or VOCABULARY_FILE)]

    def _open(self, model: str) -> None:
        if not ready():
            self._not_ready = True
            self._fail(NOT_PREPARED, permanent=True)
            return
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        self._write_vocabulary()
        libs = None if self._cpu_only else self.cuda()
        device = GPU if libs is not None else CPU
        env = dict(os.environ)
        if libs:
            paths = [*map(str, libs), env.get("LD_LIBRARY_PATH", "")]
            env["LD_LIBRARY_PATH"] = os.pathsep.join(p for p in paths if p)
        try:
            with open(LOG_FILE, "ab") as errors:
                proc = self.spawn(self._argv(model, device), stdout=subprocess.PIPE, stderr=errors,
                                  stdin=subprocess.DEVNULL, text=True, bufsize=1, env=env)
        except OSError as exc:
            self._fail(f"não consegui abrir o ouvinte: {exc}")
            return
        self._proc, self._model, self._device = proc, model, device
        self._replace_state(VoiceState(pid=os.getpid(), loading=True))
        log.info("voz: escuta ligada (Whisper %s, %s)", MODELS[model],
                 "placa de vídeo" if device == GPU else "processador")
        threading.Thread(target=self._read, args=(proc,), name="mylinux-voice", daemon=True).start()

    def _close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        log.info("voz: escuta desligada")
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def _fail(self, message: str, permanent: bool = False) -> None:
        self._failures = len(RETRY_S) + 1 if permanent else self._failures + 1
        if self._failures <= len(RETRY_S):
            self._retry_at = self.clock() + RETRY_S[self._failures - 1]
        self._replace_state(VoiceState(pid=os.getpid(), error=message))
        log.warning("voz: %s", message)

    def _read(self, proc) -> None:
        error, became_ready = "", False
        for line in proc.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get("event")
            if kind == ERROR:
                error = str(event.get("message", ""))
            elif kind == WARNING:
                log.warning("voz: %s", event.get("message", ""))
            else:
                became_ready = became_ready or kind == READY
                self.on_event(event)
        code = proc.wait()
        if self._proc is not proc:
            return
        self._proc = None
        if self._device == GPU and not became_ready and not error:
            self._cpu_only = True
            log.warning("voz: o ouvinte caiu na placa de vídeo; daqui em diante, no processador")
        self._fail(error or f"o ouvinte parou (código {code}); veja {LOG_FILE}")

    def on_event(self, event: dict) -> None:
        kind = event.get("event")
        if kind == PHRASE:
            self.on_phrase(str(event.get("text", "")).strip())
            return
        with self._lock:
            if not self._apply(self.state, kind, event):
                return
        self._save()

    def _apply(self, state: VoiceState, kind: str, event: dict) -> bool:
        if kind == LOADING:
            state.loading = True
        elif kind == READY:
            state.loading, state.listening, state.error = False, True, ""
            state.device = str(event.get("device") or CPU)
            self._failures = 0
        elif kind == SPEAKING:
            state.speaking, state.partial = True, ""
        elif kind == PARTIAL:
            state.partial = str(event.get("text", ""))
        elif kind == SILENCE:
            state.speaking, state.partial = False, ""
        else:
            return False
        return True

    def on_phrase(self, text: str) -> None:
        now = self.clock()
        request = request_after_call(text, self._name)
        if request is None and now < self._armed_until:
            request = text.strip(" .!?")
        with self._lock:
            state = self.state
            state.speaking, state.partial, state.waiting, state.request = False, "", False, False
            state.heard, state.heard_at = text, int(time.time() * 1000)
        if request is None:
            self._save()
        elif not request:
            self._arm(now)
        else:
            self._armed_until = 0.0
            self._handle_request(text, request)

    def _arm(self, now: float) -> None:
        self._armed_until = now + ARMED_S
        with self._lock:
            self.state.waiting = True
        self._save()
        self.sound()

    def _handle_request(self, heard: str, request: str) -> None:
        if is_stop(request):
            log.info("voz: desligada por voz (\"%s\")", heard)
            set_enabled(False, self.settings_path)
            self._save()
            self.sound()
            return
        with self._lock:
            self.state.request = True
        self._save()
        self.sound()
        log.info("voz: pedido (\"%s\")", heard)
        try:
            (self.ask or _ask_pc)(request)
        except Exception:
            log.exception("voz: o pedido não foi feito")

    def _save(self) -> None:
        with self._lock:
            state = VoiceState(**asdict(self.state))
        try:
            state.save(self.state_path)
        except OSError:
            log.exception("voz: não deu para gravar o estado")
