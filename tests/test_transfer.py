import io
import json
from datetime import datetime

import pytest
from PIL import Image

from mylinux.remote import server
from mylinux.remote.api import Api, ApiError
from mylinux.transfer import shell
from mylinux.transfer import store as store_module
from mylinux.transfer.store import MAX_ITEMS, Item, Store, TransferError
from mylinux.transfer.watch import TransferWatcher

from test_remote import call, pair, running  # noqa: F401


def png(color=(200, 30, 30), size=(8, 8)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


def jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 120, 10)).save(out, "JPEG")
    return out.getvalue()


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        self.now += 1
        return self.now


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(store_module, "settings_path", lambda: tmp_path / "config" / "transfer.json")
    return Store(folder=tmp_path / "transfer", clock=Clock())


def test_newest_first_and_the_same_copy_does_not_repeat(store):
    first = store.add_text("olá", "pc")
    store.add_text("segundo", "phone")
    assert [i.text for i in store.items()] == ["segundo", "olá"]
    version = store.version()
    assert store.add_text("segundo", "pc").source == "phone"
    assert store.version() == version
    again = store.add_text("olá", "phone")
    assert again.id == first.id and [i.text for i in store.items()] == ["olá", "segundo"]
    assert len(store.items()) == 2


def test_empty_or_huge_text_is_refused(store):
    with pytest.raises(TransferError):
        store.add_text("   \n", "pc")
    with pytest.raises(TransferError, match="grande demais"):
        store.add_text("x" * (store_module.MAX_TEXT + 1), "pc")
    assert store.items() == []


def test_images_are_files_and_only_real_images_get_in(store):
    item = store.add_image(png(), "phone")
    assert item.mime == "image/png" and store.image_path(item).read_bytes() == png()
    assert store.image_path(item).stat().st_mode & 0o777 == 0o600
    assert store.add_image(jpeg(), "pc").file.endswith(".jpg")
    with pytest.raises(TransferError, match="não é uma imagem"):
        store.add_image(b"GIF89a....", "pc")


def test_old_items_go_with_their_files(store):
    oldest = store.add_image(png((1, 2, 3)), "pc")
    for n in range(MAX_ITEMS):
        store.add_text(f"item {n}", "pc")
    items = store.items()
    assert len(items) == MAX_ITEMS and all(i.id != oldest.id for i in items)
    assert not store.image_path(oldest).exists()


def test_delete_and_clear_remove_files(store):
    picture = store.add_image(png(), "pc")
    store.add_text("fica", "pc")
    assert store.delete(picture.id) and not store.image_path(picture).exists()
    assert not store.delete(picture.id)
    assert store.clear() == 1 and store.items() == []


def test_summary_sends_only_the_start_of_a_long_text(store):
    long = "a" * (store_module.PREVIEW + 50)
    summary = store.add_text(long, "pc").summary()
    assert len(summary["text"]) == store_module.PREVIEW and summary["complete"] is False
    assert set(summary) == {"id", "type", "source", "created", "size", "text", "complete"}
    assert store.add_text("curto", "pc").summary()["complete"] is True
    assert store.add_image(png(), "pc").summary()["mime"] == "image/png"


def test_index_file_uses_english_keys(store):
    store.add_text("um", "pc")
    raw = json.loads(store.index.read_text())
    assert set(raw) == {"version", "items"} and raw["items"][0]["type"] == "text"


@pytest.mark.parametrize("mimes, expected", [
    (["text/html", "text/plain;charset=utf-8", "image/png"], ("text", "text/plain;charset=utf-8")),
    (["UTF8_STRING", "STRING"], ("text", "UTF8_STRING")),
    (["image/png"], ("image", "image/png")),
    (["x-special/gnome-copied-files", "text/plain;charset=utf-8"], None),
    (["text/plain;charset=utf-8", "x-kde-passwordManagerHint"], None),
    (["application/x-qt-image"], None),
])
def test_what_gets_kept_from_a_copy(mimes, expected):
    assert shell.choose(mimes) == expected


def test_pc_copies_are_kept_only_after_the_person_turns_it_on(store, monkeypatch):
    monkeypatch.setattr(shell, "fetch", lambda *_args: pytest.fail("fetched a copy while storing was off"))
    assert store_module.Settings.load().store_pc_copies is False
    TransferWatcher(store=store, bus=object()).copied(["text/plain;charset=utf-8"])
    assert store.items() == []


def test_service_keeps_pc_copies_only_when_allowed(store, monkeypatch):
    asked = []
    store_module.Settings(store_pc_copies=True).save()

    def fake_fetch(bus, mime, done):
        asked.append(mime)
        done(png() if mime == "image/png" else "copiado no PC".encode())

    monkeypatch.setattr(shell, "fetch", fake_fetch)
    watcher = TransferWatcher(store=store, bus=object())
    watcher.copied(["text/plain;charset=utf-8"])
    watcher.copied(["image/png"])
    assert [(i.type, i.source) for i in store.items()] == [("image", "pc"), ("text", "pc")]

    store_module.Settings(store_pc_copies=False).save()
    watcher.copied(["text/plain;charset=utf-8"])
    assert asked == ["text/plain;charset=utf-8", "image/png"]


def test_service_ignores_empty_or_oversized_content(store):
    watcher = TransferWatcher(store=store, bus=object())
    watcher.received("text", None)
    watcher.received("text", ("x" * (store_module.MAX_TEXT + 10)).encode())
    assert store.items() == []


@pytest.fixture()
def api(store):
    clipped = []
    return Api(transfer=store, clip=lambda mime, data: clipped.append((mime, data)) or True), clipped


def test_phone_text_goes_to_the_pc_clipboard(api, store):
    remote_api, clipped = api
    sent = remote_api.transfer_send_text({"text": "do celular"})
    assert sent["on_pc"] is True and clipped == [("text/plain;charset=utf-8", "do celular".encode())]
    assert store.items()[0].source == "phone"
    with pytest.raises(ApiError) as error:
        remote_api.transfer_send_text({})
    assert error.value.status == 400


def test_phone_jpeg_becomes_png_on_the_pc(api, store):
    remote_api, clipped = api
    remote_api.transfer_send_image(jpeg())
    mime, data = clipped[-1]
    assert mime == "image/png" and data.startswith(b"\x89PNG")
    assert store.items()[0].mime == "image/jpeg"


def test_pc_without_the_extension_says_what_to_do(store):
    remote_api = Api(transfer=store, clip=lambda mime, data: False)
    sent = remote_api.transfer_send_text({"text": "oi"})
    assert sent["on_pc"] is False and "Saia e entre" in sent["message"]


def test_list_says_when_nothing_changed(api, store):
    remote_api, _ = api
    store.add_text("um", "pc")
    full = remote_api.transfer_list()
    assert full["changed"] and full["items"][0]["text"] == "um" and full["storing"] is False
    assert remote_api.transfer_list(full["version"]) == {"version": full["version"], "changed": False}
    store.add_text("dois", "pc")
    assert remote_api.transfer_list(full["version"])["changed"] is True


def test_full_text_image_and_errors(api, store):
    remote_api, clipped = api
    text = store.add_text("b" * 1000, "pc")
    picture = store.add_image(png(size=(600, 400)), "pc")
    assert remote_api.transfer_text(text.id)["text"] == "b" * 1000
    data, mime = remote_api.transfer_image(picture.id)
    assert mime == "image/png" and data == png(size=(600, 400))
    thumb, thumb_mime = remote_api.transfer_image(picture.id, small=True)
    assert thumb_mime == "image/jpeg" and Image.open(io.BytesIO(thumb)).width <= 384
    with pytest.raises(ApiError) as error:
        remote_api.transfer_text(picture.id)
    assert error.value.status == 404
    remote_api.transfer_to_pc(text.id)
    assert clipped[-1] == ("text/plain;charset=utf-8", b"b" * 1000)
    remote_api.transfer_to_pc(picture.id)
    assert clipped[-1][0] == "image/png"
    assert remote_api.transfer_delete(text.id) == {"ok": True}
    assert remote_api.transfer_clear() == {"deleted": 1}


def test_routes_over_https(running, store):  # noqa: F811
    remote, notes = running
    clipped = []
    remote.api = Api(transfer=store, clip=lambda mime, data: clipped.append(mime) or True)
    token = pair(remote, notes)

    assert call(remote, "GET", "/transfer")[0] == 401
    big = "ç" * 100_000
    status, sent, _ = call(remote, "POST", "/transfer/text", {"text": big}, token=token)
    assert status == 200 and sent["on_pc"] is True
    status, listing, _ = call(remote, "GET", "/transfer", token=token)
    item = listing["items"][0]
    assert status == 200 and item["source"] == "phone" and item["complete"] is False
    status, full, _ = call(remote, "GET", f"/transfer/{item['id']}/text", token=token)
    assert full["text"] == big
    status, sent, _ = call(remote, "POST", "/transfer/image", token=token, raw=png(),
                           headers={"Content-Type": "application/octet-stream"})
    assert status == 200 and clipped == ["text/plain;charset=utf-8", "image/png"]
    status, _, _ = call(remote, "POST", "/transfer/image", token=token, raw=b"nada",
                        headers={"Content-Type": "application/octet-stream"})
    assert status == 400
    assert call(remote, "DELETE", f"/transfer/{item['id']}", token=token)[0] == 200
    status, cleared, _ = call(remote, "DELETE", "/transfer", token=token)
    assert status == 200 and cleared == {"deleted": 1}
    assert json.loads(store.index.read_text())["items"] == []
    assert server.MAX_TEXT_JSON > server.MAX_JSON


def test_page_texts_without_gtk_window():
    from mylinux.transfer.page import describe, first_line, size_text, when

    now = datetime(2026, 1, 10, 15, 0)
    assert when(datetime(2026, 1, 10, 14, 32).timestamp() * 1000, now) == "14:32"
    assert when(datetime(2026, 1, 9, 14, 32).timestamp() * 1000, now) == "ontem 14:32"
    assert when(datetime(2026, 1, 2, 14, 32).timestamp() * 1000, now) == "02/01 14:32"
    assert size_text(999) == "999 B" and size_text(1_258_291) == "1,3 MB"
    assert first_line("a\n  b", 120) == "a b" and first_line("x" * 10, 5) == "xxxx…"
    title, subtitle = describe(Item("i", "text", "phone", 0, "h", 3, text="um\ndois"))
    assert title == "um dois" and subtitle.startswith("Celular") and subtitle.endswith("2 linhas")
    title, subtitle = describe(Item("i", "image", "pc", 0, "h", 2000, file="i.png", mime="image/png"))
    assert title == "Imagem" and subtitle.startswith("Este PC") and subtitle.endswith("2 KB")
