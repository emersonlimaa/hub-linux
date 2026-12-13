from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import time
import unicodedata

import numpy as np

RATE = 16000
FRAME = 480
FRAME_BYTES = FRAME * 2
PREROLL = 10
START_FRAMES = 3
END_SILENCE_S = 0.8
MAX_PHRASE_S = 12.0
MIN_PHRASE_S = 0.35
PARTIAL_EVERY_S = 0.6
MIN_LEVEL = 200.0
START_OVER_FLOOR = 3.5
END_OVER_FLOOR = 2.0
FLOOR_KEEP = 0.97
PROMPT = "Pedidos de voz para o PC."
ECHO_WORDS = 5
NO_SPEECH_PROB = 0.6
LOW_LOGPROB = -1.0

PARTIAL = "partial"
PHRASE = "phrase"


def emit(event: str, **fields) -> None:
    print(json.dumps({"event": event, **fields}, ensure_ascii=False), flush=True)


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in text).split())


def echo(text: str, prompt: str) -> bool:
    said, given = fold(text), fold(prompt)
    return said == given or (len(said.split()) >= ECHO_WORDS and said in given)


class Vocabulary:
    def __init__(self, path: str | None) -> None:
        self._path, self._stamp, self.text = path, None, PROMPT

    def current(self) -> str:
        if not self._path:
            return self.text
        try:
            stat = os.stat(self._path)
            stamp = (stat.st_mtime_ns, stat.st_size)
            if stamp != self._stamp:
                with open(self._path, encoding="utf-8") as f:
                    self.text = f.read().strip() or PROMPT
                self._stamp = stamp
        except OSError:
            pass
        return self.text


class Phrases:
    def __init__(self, on_start, on_audio, on_end) -> None:
        self._on_start, self._on_audio, self._on_end = on_start, on_audio, on_end
        self.floor = 0.0
        self._preroll: list[np.ndarray] = []
        self._loud = 0
        self._quiet = 0
        self._speaking = False
        self._frames: list[np.ndarray] = []

    def feed(self, frame: np.ndarray) -> None:
        level = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))
        if self._speaking:
            self._continue(frame, level)
        else:
            self._wait_for_speech(frame, level)

    def _wait_for_speech(self, frame: np.ndarray, level: float) -> None:
        self._preroll = [*self._preroll[-(PREROLL - 1):], frame]
        if level < max(MIN_LEVEL, self.floor * START_OVER_FLOOR):
            self.floor = level if self.floor == 0 else self.floor * FLOOR_KEEP + level * (1 - FLOOR_KEEP)
            self._loud = 0
            return
        self._loud += 1
        if self._loud < START_FRAMES:
            return
        self._speaking, self._quiet = True, 0
        self._frames = list(self._preroll)
        self._preroll = []
        self._on_start()

    def _continue(self, frame: np.ndarray, level: float) -> None:
        self._frames.append(frame)
        end = max(MIN_LEVEL * 0.6, self.floor * END_OVER_FLOOR)
        self._quiet = self._quiet + 1 if level < end else 0
        seconds = len(self._frames) * FRAME / RATE
        if self._quiet * FRAME / RATE >= END_SILENCE_S or seconds >= MAX_PHRASE_S:
            audio = np.concatenate(self._frames)
            self._speaking, self._frames, self._loud = False, [], 0
            self._on_end(audio)
            return
        self._on_audio(self._frames)


class Transcriber(threading.Thread):
    def __init__(self, model, vocabulary: Vocabulary | None = None) -> None:
        super().__init__(name="whisper", daemon=True)
        self._model = model
        self._vocabulary = vocabulary or Vocabulary(None)
        self._jobs: queue.Queue = queue.Queue()
        self._busy = threading.Event()
        self.generation = 0

    def partial(self, frames: list[np.ndarray]) -> None:
        if self._busy.is_set() or not self._jobs.empty():
            return
        self._jobs.put((PARTIAL, self.generation, np.concatenate(frames)))

    def final(self, audio: np.ndarray) -> None:
        self._jobs.put((PHRASE, self.generation, audio))
        self.generation += 1

    def drain(self) -> None:
        self._jobs.join()

    def run(self) -> None:
        while True:
            kind, generation, audio = self._jobs.get()
            try:
                self._job(kind, generation, audio)
            finally:
                self._jobs.task_done()

    def _job(self, kind: str, generation: int, audio: np.ndarray) -> None:
        if kind == PARTIAL and generation != self.generation:
            return
        self._busy.set()
        try:
            text = self._transcribe(audio, final=kind == PHRASE)
        except Exception as exc:
            emit("warning", message=f"não consegui transcrever: {exc}")
            text = ""
        finally:
            self._busy.clear()
        if kind == PHRASE:
            if text and not echo(text, self._vocabulary.text):
                emit(PHRASE, text=text, duration=round(len(audio) / RATE, 1))
            else:
                emit("silence")
        elif text and generation == self.generation:
            emit(PARTIAL, text=text)

    def _transcribe(self, pcm: np.ndarray, final: bool) -> str:
        audio = pcm.astype(np.float32) / 32768.0
        segments, _info = self._model.transcribe(
            audio,
            language="pt",
            beam_size=5 if final else 1,
            vad_filter=final,
            condition_on_previous_text=False,
            without_timestamps=True,
            initial_prompt=self._vocabulary.current(),
        )
        parts = [s.text.strip() for s in segments
                 if not (s.no_speech_prob > NO_SPEECH_PROB and s.avg_logprob < LOW_LOGPROB)]
        return " ".join(p for p in parts if p).strip()


def _model_path(name: str):
    from faster_whisper.utils import download_model

    try:
        return download_model(name, local_files_only=True)
    except Exception:
        return download_model(name)


def load_model(name: str, threads: int, device: str = "cpu"):
    from faster_whisper import WhisperModel

    path = _model_path(name)
    if device == "cuda":
        try:
            model = WhisperModel(path, device="cuda", compute_type="int8_float16")
            segments, _info = model.transcribe(np.zeros(RATE, dtype=np.float32), language="pt",
                                               without_timestamps=True)
            list(segments)
            return model, "cuda"
        except Exception as exc:
            emit("warning", message=f"a placa de vídeo não deu ({exc}); o Whisper segue no processador")
    return WhisperModel(path, device="cpu", compute_type="int8", cpu_threads=threads), "cpu"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ouvinte do microfone do PC para o Pedir ao PC por voz.")
    parser.add_argument("--model", default="small")
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--vocabulary", help="arquivo com o texto anterior do Whisper (nomes que ele deve acertar)")
    parser.add_argument("--input", help="áudio cru (s16, 16 kHz, mono) no lugar do microfone, para testar")
    return parser.parse_args(argv)


def open_microphone(input_file: str | None) -> subprocess.Popen:
    command = ["pw-record", "--rate", str(RATE), "--channels", "1", "--format", "s16", "--raw", "-"]
    if input_file:
        command = ["cat", input_file]
    return subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def make_phrases(worker: Transcriber) -> Phrases:
    last_partial = [0.0]

    def on_audio(frames) -> None:
        now = time.monotonic()
        if now - last_partial[0] >= PARTIAL_EVERY_S:
            last_partial[0] = now
            worker.partial(frames)

    def on_end(audio) -> None:
        if len(audio) / RATE < MIN_PHRASE_S:
            emit("silence")
            return
        worker.final(audio)

    def on_start() -> None:
        last_partial[0] = time.monotonic()
        emit("speaking")

    return Phrases(on_start, on_audio, on_end)


def flush_test_input(phrases: Phrases, worker: Transcriber) -> None:
    for _ in range(int(RATE / FRAME)):
        phrases.feed(np.zeros(FRAME, dtype=np.int16))
    worker.drain()


def listen(mic: subprocess.Popen, phrases: Phrases, worker: Transcriber, from_file: bool, parent: int) -> int:
    while True:
        chunk = mic.stdout.read(FRAME_BYTES)
        if len(chunk) < FRAME_BYTES:
            if from_file:
                flush_test_input(phrases, worker)
                return 0
            emit("error", message="o microfone parou (desconectado ou o PipeWire reiniciou)")
            return 1
        if os.getppid() != parent:
            return 0
        phrases.feed(np.frombuffer(chunk, dtype=np.int16))


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    parent = os.getppid()
    emit("loading", model=args.model)
    try:
        model, device = load_model(args.model, args.threads, args.device)
    except Exception as exc:
        emit("error", message=f"o Whisper ({args.model}) não carregou: {exc}")
        return 1
    worker = Transcriber(model, Vocabulary(args.vocabulary))
    worker.start()
    try:
        mic = open_microphone(args.input)
    except OSError as exc:
        emit("error", message=f"não consegui abrir o microfone (pw-record): {exc}")
        return 1
    phrases = make_phrases(worker)
    emit("ready", model=args.model, device=device)
    try:
        return listen(mic, phrases, worker, bool(args.input), parent)
    except (KeyboardInterrupt, BrokenPipeError):
        return 0
    finally:
        mic.terminate()


if __name__ == "__main__":
    sys.exit(main())
