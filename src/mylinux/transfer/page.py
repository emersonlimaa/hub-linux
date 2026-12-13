from __future__ import annotations

from datetime import datetime, timedelta

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Adw, Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

from mylinux.transfer.store import TEXT, Item, Settings, Store

THUMBNAIL_WIDTH = 72
THUMBNAIL_HEIGHT = 48
REFRESH_S = 2
TOOLTIP_LENGTH = 600
PHONE = "phone"


def when(ms: int, now: datetime | None = None) -> str:
    moment = datetime.fromtimestamp(ms / 1000)
    today = (now or datetime.now()).date()
    clock = moment.strftime("%H:%M")
    if moment.date() == today:
        return clock
    if moment.date() == today - timedelta(days=1):
        return f"ontem {clock}"
    return f"{moment:%d/%m} {clock}"


def size_text(size: int) -> str:
    if size < 1000:
        return f"{size} B"
    if size < 1_000_000:
        return f"{size / 1000:.0f} KB"
    return f"{size / 1_000_000:.1f} MB".replace(".", ",")


def first_line(text: str, limit: int = 120) -> str:
    line = " ".join(text.split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def describe(item: Item) -> tuple[str, str]:
    origin = "Celular" if item.source == PHONE else "Este PC"
    if item.type != TEXT:
        return "Imagem", f"{origin} · {when(item.created)} · {size_text(item.size)}"
    subtitle = f"{origin} · {when(item.created)}"
    lines = item.text.count("\n") + 1
    if lines > 1:
        subtitle += f" · {lines} linhas"
    return first_line(item.text), subtitle


class TransferPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Área de transferência", tag="transfer")
        self._window = window
        self._store = Store()
        self._version: str | None = None
        self._rows: list[Gtk.Widget] = []

        page = Adw.PreferencesPage()
        page.add(self._settings_group())
        page.add(self._list_group())

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.set_content(page)
        self.set_child(content)

        self._refresh()
        self._timer = GLib.timeout_add_seconds(REFRESH_S, self._tick)
        self.connect("destroy", lambda *_: GLib.source_remove(self._timer))

    def _settings_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            description="O que você copia no PC e o que o celular manda ficam aqui, os mais novos primeiro. "
            "No celular, o app MyLinux mostra a mesma lista: toque para copiar lá. O que vem do celular já entra "
            "na área de transferência do PC (é só colar)."
        )
        self._keep = Adw.SwitchRow(
            title="Guardar o que eu copio no PC",
            subtitle="Senha copiada de gerenciador de senhas e arquivos copiados no Files nunca entram",
            active=Settings.load().store_pc_copies,
        )
        self._keep.connect("notify::active", self._toggle)
        group.add(self._keep)
        return group

    def _list_group(self) -> Adw.PreferencesGroup:
        self._group = Adw.PreferencesGroup(title="Copiados")
        clear = Gtk.Button(label="Limpar", valign=Gtk.Align.CENTER)
        clear.add_css_class("flat")
        clear.connect("clicked", lambda *_: self._ask_clear())
        self._group.set_header_suffix(clear)
        return self._group

    def _tick(self) -> bool:
        if self._store.version() != self._version:
            self._refresh()
        return GLib.SOURCE_CONTINUE

    def _refresh(self) -> None:
        self._version = self._store.version()
        for row in self._rows:
            self._group.remove(row)
        self._rows = []
        items = self._store.items()
        if not items:
            self._add(Adw.ActionRow(
                title="Nada copiado ainda",
                subtitle="Copie algo no PC, ou no celular abra o app MyLinux (ou use Compartilhar → Mandar ao PC).",
            ))
            return
        for item in items:
            self._add(self._row(item))

    def _add(self, row: Gtk.Widget) -> None:
        self._group.add(row)
        self._rows.append(row)

    def _row(self, item: Item) -> Adw.ActionRow:
        title, subtitle = describe(item)
        row = Adw.ActionRow(title=GLib.markup_escape_text(title), subtitle=subtitle, title_lines=2)
        row.set_tooltip_text(item.text[:TOOLTIP_LENGTH] if item.type == TEXT else None)
        row.add_prefix(_prefix_box(self._preview(item)))
        copy = _flat_button("edit-copy-symbolic", "Copiar", lambda: self._copy(item))
        row.add_suffix(copy)
        row.add_suffix(_flat_button("user-trash-symbolic", "Apagar", lambda: self._delete(item)))
        row.set_activatable_widget(copy)
        return row

    def _preview(self, item: Item) -> Gtk.Widget:
        if item.type == TEXT:
            return Gtk.Image(icon_name="phone-symbolic" if item.source == PHONE else "computer-symbolic")
        try:
            small = _thumbnail(str(self._store.image_path(item)))
            return Gtk.Picture.new_for_paintable(Gdk.Texture.new_for_pixbuf(small))
        except (GLib.Error, TypeError):
            return Gtk.Image(icon_name="image-x-generic-symbolic")

    def _toggle(self, row, _param) -> None:
        settings = Settings.load()
        settings.store_pc_copies = row.get_active()
        settings.save()
        self._window.toast("O PC guarda o que você copia" if settings.store_pc_copies
                           else "O PC parou de guardar o que você copia")

    def _copy(self, item: Item) -> None:
        clipboard = Gdk.Display.get_default().get_clipboard()
        if item.type == TEXT:
            clipboard.set(item.text)
        else:
            try:
                clipboard.set_texture(Gdk.Texture.new_from_filename(str(self._store.image_path(item))))
            except GLib.Error:
                self._window.toast("A imagem sumiu do PC")
                return
        self._window.toast("Copiado: é só colar")

    def _delete(self, item: Item) -> None:
        self._store.delete(item.id)
        self._refresh()

    def _ask_clear(self) -> None:
        if not self._store.items():
            return
        dialog = Adw.AlertDialog(
            heading="Limpar a área de transferência?",
            body="Tudo o que está na lista sai do PC e do celular. O que está copiado agora continua copiado.",
        )
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("clear", "Limpar")
        dialog.set_response_appearance("clear", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, answer: self._clear() if answer == "clear" else None)
        dialog.present(self._window)

    def _clear(self) -> None:
        count = self._store.clear()
        self._refresh()
        self._window.toast(f"{count} itens apagados" if count != 1 else "1 item apagado")


def _flat_button(icon: str, tooltip: str, action) -> Gtk.Button:
    button = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tooltip)
    button.add_css_class("flat")
    button.connect("clicked", lambda *_: action())
    return button


def _thumbnail(path: str, width: int = THUMBNAIL_WIDTH, height: int = THUMBNAIL_HEIGHT) -> GdkPixbuf.Pixbuf:
    _format, w, h = GdkPixbuf.Pixbuf.get_file_info(path)
    if not w or not h:
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(path, width, height, True)
    scale = max(width / w, height / h)
    scaled_w, scaled_h = max(width, round(w * scale)), max(height, round(h * scale))
    full = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, scaled_w, scaled_h, False)
    return full.new_subpixbuf((scaled_w - width) // 2, (scaled_h - height) // 2, width, height).copy()


def _prefix_box(child: Gtk.Widget) -> Gtk.Widget:
    box = Gtk.Box(width_request=THUMBNAIL_WIDTH, height_request=THUMBNAIL_HEIGHT, valign=Gtk.Align.CENTER,
                  hexpand=False, overflow=Gtk.Overflow.HIDDEN, homogeneous=True, css_classes=["ml-thumbnail"])
    if isinstance(child, Gtk.Picture):
        child.set_can_shrink(False)
        fixed = Gtk.Fixed()
        fixed.put(child, 0, 0)
        child = fixed
    else:
        child.set_halign(Gtk.Align.CENTER)
        child.set_valign(Gtk.Align.CENTER)
    box.append(child)
    return box
