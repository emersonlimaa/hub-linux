from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from mylinux.design import data  # noqa: E402
from mylinux.design.components import box, button, label  # noqa: E402
from mylinux.design.dashboard import run_in_background  # noqa: E402
from mylinux.design.fixed_picture import FixedPicture  # noqa: E402

NOTHING = "Nada tocando"
OPEN_A_PLAYER = "Abra um player (Spotify, YouTube Music…)"
VOLUME_DELAY_MS = 250
VOLUME_WIDTH = 360
COVER_SIZE = 56


class MusicCard:
    def __init__(self, on_change) -> None:
        self._on_change = on_change
        self._cover_path: str | None = None
        self._muted = False
        self._volume_wait = 0
        self._volume_from_reading = False
        self.content = box(True, 8, vexpand=True, valign=Gtk.Align.CENTER)
        self.content.append(self._cover())
        texts = box(True, 1)
        self.title = label(NOTHING, "ml-music-title", xalign=0.5)
        self.sub = label(OPEN_A_PLAYER, "ml-music-subtitle", xalign=0.5)
        texts.append(self.title)
        texts.append(self.sub)
        self.content.append(texts)
        self.content.append(self._controls())
        self.content.append(Adw.Clamp(maximum_size=VOLUME_WIDTH, tightening_threshold=VOLUME_WIDTH,
                                      child=self._volume_row()))

    def _cover(self) -> Gtk.Box:
        self.cover = FixedPicture(COVER_SIZE, COVER_SIZE, css_classes=["ml-cover"], overflow=Gtk.Overflow.HIDDEN)
        frame = Gtk.Box(css_classes=["ml-cover"], overflow=Gtk.Overflow.HIDDEN, halign=Gtk.Align.CENTER)
        frame.append(self.cover)
        return frame

    def _controls(self) -> Gtk.Box:
        self.previous = button(None, "previous", "ml-icon-button", on_click=lambda: self._control("previous"),
                               hint="Anterior")
        self.play = button(None, "play", "ml-play", on_click=lambda: self._control("play_pause"), hint="Tocar ou pausar")
        self.next = button(None, "next", "ml-icon-button", on_click=lambda: self._control("next"), hint="Próxima")
        controls = box(False, 14, halign=Gtk.Align.CENTER)
        for widget in (self.previous, self.play, self.next):
            widget.set_valign(Gtk.Align.CENTER)
            controls.append(widget)
        return controls

    def _volume_row(self) -> Gtk.Box:
        self.mute = button(None, "sound", "ml-icon-button", "small", on_click=self._toggle_mute, hint="Mudo")
        self.volume = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.volume.set_draw_value(False)
        self.volume.set_hexpand(True)
        self.volume.add_css_class("ml-volume-scale")
        self.volume.set_size_request(120, -1)
        self.volume.connect("value-changed", self._volume_moved)
        self.volume_value = label("", "ml-volume-value", xalign=0.5)
        row = box(False, 6, "ml-volume")
        for widget in (self.mute, self.volume, self.volume_value):
            row.append(widget)
        return row

    def show(self, music: data.Music | None, volume: tuple[float, bool] | None) -> None:
        playing = music is not None
        self.title.set_label(music.title if playing else NOTHING)
        self.sub.set_label(" · ".join(p for p in (music.artist, music.player) if p) if playing else OPEN_A_PLAYER)
        self.play.get_child().set_icon("pause" if playing and music.playing else "play")
        for widget in (self.previous, self.play, self.next):
            widget.set_sensitive(playing)
        cover = music.cover if playing else None
        if cover != self._cover_path:
            self._cover_path = cover
            self.cover.set_file(Gio.File.new_for_path(cover) if cover else None)
        if volume is not None and not self._volume_wait:
            level, muted = volume
            self._volume_from_reading = True
            self.volume.set_value(round(level * 100))
            self._volume_from_reading = False
            self._muted = muted
            self._show_mute()

    def _show_mute(self) -> None:
        self.mute.get_child().set_icon("mute" if self._muted else "sound")
        percent = round(self.volume.get_value())
        self.volume_value.set_label("mudo" if self._muted else f"{percent}%")
        self.volume.set_tooltip_text("Volume do PC (mudo)" if self._muted else f"Volume do PC: {percent}%")

    def _control(self, action: str) -> None:
        def work():
            from mylinux.remote import media

            return media.control(action)

        run_in_background(work, lambda _ok: self._on_change())

    def _volume_moved(self, scale: Gtk.Scale) -> None:
        if self._volume_from_reading:
            return
        self._show_mute()
        if self._volume_wait:
            GLib.source_remove(self._volume_wait)
        self._volume_wait = GLib.timeout_add(VOLUME_DELAY_MS, lambda: self._send_volume(scale.get_value() / 100))

    def _send_volume(self, level: float) -> bool:
        self._volume_wait = 0
        threading.Thread(target=data.set_volume, args=(level,), daemon=True).start()
        return GLib.SOURCE_REMOVE

    def _toggle_mute(self) -> None:
        self._muted = not self._muted
        self._show_mute()
        threading.Thread(target=data.set_volume, kwargs={"muted": self._muted}, daemon=True).start()
