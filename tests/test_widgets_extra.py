import pytest
from PIL import Image

from mylinux.widgets import model, shapes, todo


@pytest.fixture()
def photo(tmp_path):
    image = Image.new("RGB", (800, 500), (40, 120, 200))
    path = tmp_path / "photo.jpg"
    image.save(path)
    return path


@pytest.fixture()
def render_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(shapes, "RENDER_DIR", tmp_path / "renders")
    return shapes.RENDER_DIR


@pytest.mark.parametrize("shape", [s for s in shapes.SHAPES if s != shapes.NO_SHAPE])
def test_every_shape_has_a_transparent_outside_and_opaque_center(shape):
    mask = shapes.mask(shape, 200, 200)
    assert mask.getpixel((100, 100)) == 255
    assert mask.getpixel((0, 0)) == 0


def test_render_square_shape(photo, render_dir):
    out, width, height = shapes.render(photo, "cookie", "abc")
    assert out.parent == render_dir and out.suffix == ".png"
    with Image.open(out) as image:
        assert image.mode == "RGBA"
        assert image.size == (shapes.SIZE, shapes.SIZE)
        assert image.getpixel((0, 0))[3] == 0
    assert (width, height) == (260, 260)


def test_render_keeps_one_file_per_widget(photo, render_dir):
    first, *_ = shapes.render(photo, "circle", "abc")
    second, width, height = shapes.render(photo, "rounded", "abc")
    assert first != second
    assert not first.exists() and second.exists()
    assert width == 260 and height == round(260 * 500 / 800)
    shapes.forget("abc")
    assert not second.exists()


def test_todo_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(todo, "TODO_FILE", tmp_path / "todo.json")
    assert todo.load() == []
    items = todo.add("  comprar pão ")
    assert [i["text"] for i in items] == ["comprar pão"]
    assert len(todo.add("")) == 1
    item_id = items[0]["id"]
    assert todo.toggle(item_id)[0]["done"] is True
    todo.add("lavar a louça")
    assert [i["text"] for i in todo.clear_done()] == ["lavar a louça"]
    assert todo.remove(todo.load()[0]["id"]) == []


def test_todo_ignores_garbage(tmp_path, monkeypatch):
    monkeypatch.setattr(todo, "TODO_FILE", tmp_path / "todo.json")
    todo.TODO_FILE.write_text('[{"text": "ok"}, {"no": "text"}, 3]', encoding="utf-8")
    assert [i["text"] for i in todo.load()] == ["ok"]
    todo.TODO_FILE.write_text("{broken", encoding="utf-8")
    assert todo.load() == []


def test_every_type_has_everything():
    for widget_type in model.TYPES:
        assert widget_type in model.ICONS
        assert widget_type in model.DEFAULT_OPTIONS
        assert widget_type in model.ESTIMATED_SIZE


def test_new_widgets_do_not_share_default_lists():
    first = model.new("worldclock", "DP-1", 0)
    second = model.new("worldclock", "DP-1", 1)
    first.options["zones"].append({"tz": "Europe/Lisbon", "label": "Lisboa"})
    assert second.options["zones"] == []
    assert model.DEFAULT_OPTIONS["worldclock"]["zones"] == []
    assert first.style == "theme"


def test_default_option_values_are_known_choices():
    defaults = model.DEFAULT_OPTIONS
    assert defaults["clock"]["look"] in model.CLOCK_LOOKS and defaults["clock"]["marks"] in model.CLOCK_MARKS
    assert defaults["note"]["color"] in model.NOTE_COLORS
    assert defaults["timer"]["mode"] in model.TIMER_MODES
    assert defaults["system"]["look"] in model.SYSTEM_LOOKS
    assert defaults["text"]["align"] in model.TEXT_ALIGN and defaults["text"]["weight"] in model.TEXT_WEIGHT
    assert defaults["photo"]["shape"] in shapes.SHAPES
    assert set(model.DEFAULT_STYLE.values()) <= set(model.STYLES)


def test_arch_keeps_three_by_four(photo, render_dir):
    out, width, height = shapes.render(photo, "arch", "abc")
    with Image.open(out) as image:
        assert image.size == (shapes.SIZE * 3 // 4, shapes.SIZE)
    assert (width, height) == (195, 260)
