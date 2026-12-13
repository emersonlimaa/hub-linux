from __future__ import annotations

import sys

BANDS = 128
INTERVAL_NS = 33_333_333
FLOOR_DB = -70.0
CEILING_DB = -10.0
DECAY = 0.86
SILENCE = (0.0, 0.0, 0.0, 0.0)
MAGNITUDE_MARK = "magnitude=(float){"
MPRIS_PREFIX = "org.mpris.MediaPlayer2."
PIPELINE = (
    "pulsesrc device=@DEFAULT_MONITOR@ ! audioconvert ! audio/x-raw,channels=1 ! "
    f"spectrum bands={BANDS} interval={INTERVAL_NS} threshold={int(FLOOR_DB)} post-messages=true ! "
    "fakesink sync=false"
)


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _peak_weighted(values: list[float]) -> float:
    return 0.6 * max(values) + 0.4 * _mean(values) if values else 0.0


def levels(magnitudes: list[float]) -> tuple[float, float, float, float]:
    if not magnitudes:
        return SILENCE
    norm = [min(1.0, max(0.0, (m - FLOOR_DB) / (CEILING_DB - FLOOR_DB))) for m in magnitudes]
    n = len(norm)
    bass_end = max(1, n // 64)
    mids_end = n // 6
    bass = _peak_weighted(norm[:bass_end])
    mids = _peak_weighted(norm[bass_end:mids_end])
    treble = _peak_weighted(norm[mids_end:])
    return bass, mids, treble, _mean(norm)


def smooth(before: tuple[float, ...], now: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(max(a, b * DECAY) for a, b in zip(now, before))


def magnitudes(structure) -> list[float] | None:
    text = structure.to_string()
    start = text.find(MAGNITUDE_MARK)
    if start < 0:
        return None
    end = text.find("}", start)
    try:
        return [float(v) for v in text[start + len(MAGNITUDE_MARK):end].split(",")]
    except ValueError:
        return None


def _player_names(bus) -> list[str]:
    from gi.repository import Gio, GLib

    try:
        names = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames",
                              None, GLib.VariantType("(as)"), Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
    except GLib.Error:
        return []
    return [name for name in names if name.startswith(MPRIS_PREFIX)]


def _playback_status(bus, name: str) -> str:
    from gi.repository import Gio, GLib

    try:
        return bus.call_sync(name, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "Get",
                             GLib.Variant("(ss)", ("org.mpris.MediaPlayer2.Player", "PlaybackStatus")),
                             GLib.VariantType("(v)"), Gio.DBusCallFlags.NONE, 500, None).unpack()[0]
    except GLib.Error:
        return ""


def _is_playing(bus) -> bool:
    return any(_playback_status(bus, name) == "Playing" for name in _player_names(bus))


class _SpectrumListener:
    def __init__(self) -> None:
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gio, GLib, Gst

        Gst.init(None)
        self._gst = Gst
        self._glib = GLib
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._loop = GLib.MainLoop()
        self._pipeline = None
        self._values = SILENCE

    def run(self) -> int:
        self._check()
        self._glib.timeout_add_seconds(1, self._check)
        try:
            self._loop.run()
        except KeyboardInterrupt:
            pass
        self._stop()
        return 0

    def _write(self, values) -> None:
        try:
            sys.stdout.write(" ".join(f"{v:.3f}" for v in values) + "\n")
            sys.stdout.flush()
        except BrokenPipeError:
            self._loop.quit()

    def _on_message(self, _bus, message) -> None:
        structure = message.get_structure()
        if message.type == self._gst.MessageType.ELEMENT and structure and structure.get_name() == "spectrum":
            self._on_spectrum(structure)
        elif message.type == self._gst.MessageType.ERROR:
            self._stop()

    def _on_spectrum(self, structure) -> None:
        values = magnitudes(structure)
        if values is None:
            return
        self._values = smooth(self._values, levels(values))
        self._write(self._values)

    def _start(self) -> None:
        pipeline = self._gst.parse_launch(PIPELINE)
        messages = pipeline.get_bus()
        messages.add_signal_watch()
        messages.connect("message", self._on_message)
        pipeline.set_state(self._gst.State.PLAYING)
        self._pipeline = pipeline

    def _stop(self) -> None:
        pipeline, self._pipeline = self._pipeline, None
        if pipeline is not None:
            pipeline.set_state(self._gst.State.NULL)
        self._values = SILENCE

    def _check(self) -> bool:
        playing = _is_playing(self._bus)
        if playing and self._pipeline is None:
            try:
                self._start()
            except self._glib.Error:
                self._stop()
        elif not playing and self._pipeline is not None:
            self._stop()
        if self._pipeline is None:
            self._write(SILENCE)
        return self._glib.SOURCE_CONTINUE


def run() -> int:
    return _SpectrumListener().run()
