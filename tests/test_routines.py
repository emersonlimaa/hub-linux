import json
from io import BytesIO

import pytest
from gi.repository import GLib
from PIL import Image

from mylinux.routines import launch, model, shortcut
from mylinux.routines.model import Item, Routine, SmarthomeAction


class FakeSystem:
    def __init__(self, running=(), installed=None, browser=("google-chrome.desktop", ["/usr/bin/google-chrome"]),
                 power="balanced", extension=True, titles=()):
        self.calls = []
        self.open_windows = [{"app": a, "title": a} for a in running] + [{"app": a, "title": t} for a, t in titles]
        self.installed = installed
        self.default_browser = browser
        self.dnd = False
        self.power = power
        self.extension = extension

    def windows(self):
        return list(self.open_windows) if self.extension else None

    def window_count(self, app_id):
        return sum(1 for w in self.open_windows if w["app"] == app_id) if self.extension else None

    def wait_new_window(self, app_id, before, timeout):
        self.calls.append(("wait", app_id, before))
        return True

    def open_uri(self, uri):
        self.calls.append(("uri", uri))
        return True

    def arrange(self, spec):
        self.calls.append(("arrange", spec))
        return self.extension

    def has_app(self, desktop_id):
        return self.installed is None or desktop_id in self.installed

    def launch_app(self, desktop_id, uris=None):
        self.calls.append(("app", desktop_id, *(uris or [])))
        if uris:
            self.open_windows.append({"app": desktop_id, "title": "Cursor"})
        return True

    def browser(self, desktop_id):
        if desktop_id == "firefox_firefox.desktop":
            return desktop_id, ["env", "X=1", "/snap/bin/firefox"]
        return self.default_browser

    def spawn(self, argv, app_id="mylinux-command"):
        self.calls.append(("spawn", app_id, argv))
        return True

    def shell(self, command):
        self.calls.append(("shell", command))
        return True

    def get_dnd(self):
        return self.dnd

    def set_dnd(self, on):
        self.calls.append(("dnd", on))
        self.dnd = on

    def get_power(self):
        return self.power

    def set_power(self, profile):
        self.calls.append(("power", profile))
        self.power = profile

    def sleep(self, seconds):
        self.calls.append(("sleep", seconds))

    def notify(self, title, body):
        self.calls.append(("notify", title, body))

    def flush(self):
        pass


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "FILE", tmp_path / "config" / "routines.json")
    monkeypatch.setattr(launch, "ACTIVE", tmp_path / "data" / "routine-active.json")
    monkeypatch.setattr(shortcut, "APPS_DIR", tmp_path / "applications")
    monkeypatch.setattr(shortcut, "ICONS_DIR", tmp_path / "icons" / "hicolor" / "256x256" / "apps")
    monkeypatch.setattr(shortcut, "executable", lambda: "/home/u/.local/bin/mylinux")


def gamer():
    return Routine(
        id="gamer",
        name="Modo gamer",
        items=[
            Item(kind="app", app="steam.desktop", monitor="DP-3", place="full"),
            Item(kind="app", app="discord.desktop", monitor="HDMI-5", place="left"),
            Item(kind="sites", urls=["https://twitch.tv", "https://youtube.com"], monitor="DP-4", place="right"),
            Item(kind="command", command="echo hello"),
        ],
        dnd=True,
        power="performance",
    )


def test_save_and_load_keep_everything():
    model.save([gamer()])
    loaded = model.load()
    assert loaded == [gamer()]
    assert json.loads(model.FILE.read_text())["version"] == model.VERSION


def test_broken_entries_are_skipped_not_fatal():
    model.FILE.parent.mkdir(parents=True)
    model.FILE.write_text(json.dumps({"routines": [
        {"id": "ok", "name": "Ok", "items": [{"kind": "app", "app": "a.desktop", "place": "no-such-place"},
                                             {"kind": "rocket"}], "power": "turbo"},
        {"name": "no id"},
        "junk",
    ]}))
    [routine] = model.load()
    assert routine.id == "ok"
    assert [i.app for i in routine.items] == ["a.desktop"]
    assert routine.items[0].place == ""
    assert routine.power == ""


def test_missing_file_is_empty():
    assert model.load() == []


def test_ids_are_unique_slugs():
    existing = [Routine(id="modo-gamer", name="Modo gamer")]
    assert model.new_id("Modo Gamer", existing) == "modo-gamer-2"
    assert model.new_id("Ação & Café", existing) == "acao-cafe"
    assert model.new_id("***", existing) == "routine"
    assert model.find(existing, "Modo Gamer").id == "modo-gamer"


def test_urls_get_https_and_bad_ones_fail():
    assert model.parse_urls("mail.google.com\n\n  https://calendar.google.com/r ") == [
        "https://mail.google.com",
        "https://calendar.google.com/r",
    ]
    assert model.parse_urls("localhost:8096") == ["https://localhost:8096"]
    with pytest.raises(ValueError):
        model.parse_urls("not a site")


def test_summary():
    assert model.summary(gamer()) == "2 apps · 1 janela com 2 sites · 1 comando · não perturbe · Desempenho"
    assert model.summary(Routine(id="x", name="X")) == "Vazia"


def test_template_uses_only_installed_apps_and_existing_monitors():
    routine = model.from_template("gamer", [], {"steam_steam.desktop"}, ["DP-3", "DP-4"])
    assert routine.name == "Modo gamer" and routine.dnd and routine.power == "performance"
    assert [(i.app, i.monitor, i.place) for i in routine.items] == [("steam_steam.desktop", "DP-3", "full")]

    work = model.from_template("work", [], {"cursor.desktop", "org.gnome.Ptyxis.desktop"}, ["DP-3"])
    assert [i.kind for i in work.items] == ["sites", "app", "app"]
    assert work.items[0].urls == ["https://mail.google.com", "https://calendar.google.com"]
    assert {i.monitor for i in work.items} == {"DP-3"}

    blank = model.from_template("", [], set(), [])
    assert blank.items == [] and blank.name == "Nova rotina"


def test_template_names_follow_the_templates_and_end_with_blank():
    assert list(model.TEMPLATE_NAMES) == [*model.TEMPLATES, ""]
    assert model.TEMPLATE_NAMES["sleep"] == "Dormir"


def test_field_codes_and_flatpak_markers_are_removed():
    assert launch.strip_field_codes("/usr/bin/google-chrome-stable %U") == ["/usr/bin/google-chrome-stable"]
    assert launch.strip_field_codes("flatpak run --file-forwarding com.google.Chrome @@u %U @@") == [
        "flatpak", "run", "--file-forwarding", "com.google.Chrome"]


def test_browser_window_with_tabs_or_sites_as_apps():
    item = Item(kind="sites", urls=["https://a.com", "https://b.com"])
    assert launch.browser_commands(item, "google-chrome.desktop", ["chrome"]) == [
        ["chrome", "--new-window", "https://a.com", "https://b.com"]]
    item.as_app = True
    assert launch.browser_commands(item, "google-chrome.desktop", ["chrome"]) == [
        ["chrome", "--app=https://a.com"], ["chrome", "--app=https://b.com"]]
    assert launch.browser_commands(item, "firefox_firefox.desktop", ["firefox"]) == [
        ["firefox", "--new-window", "https://a.com", "https://b.com"]]


def test_plan_places_windows_and_skips_apps_already_open():
    system = FakeSystem(running={"steam.desktop"})
    steps = launch.plan(gamer(), system)
    assert steps.apps == ["discord.desktop"]
    assert steps.slots == [
        {"app": "steam.desktop", "rect": [0, 0, 1, 1], "monitor": "DP-3"},
        {"app": "discord.desktop", "rect": [0, 0, 0.5, 1], "monitor": "HDMI-5"},
        {"app": "google-chrome.desktop", "new": True, "rect": [0.5, 0, 0.5, 1], "monitor": "DP-4"},
    ]
    assert steps.spawns == [("google-chrome.desktop", ["/usr/bin/google-chrome", "--new-window",
                                                       "https://twitch.tv", "https://youtube.com"])]
    assert steps.commands == ["echo hello"]


def test_sites_as_apps_are_found_by_window_class():
    routine = Routine(id="r", name="R", items=[Item(kind="sites", urls=["https://music.youtube.com"], as_app=True, place="left")])
    [slot] = launch.plan(routine, FakeSystem()).slots
    assert slot == {"wm_class": "chrome-music.youtube.com__-Default", "rect": [0, 0, 0.5, 1]}


def test_missing_app_is_reported_and_unplaced_items_have_no_slot():
    routine = Routine(id="r", name="R", items=[Item(kind="app", app="gone.desktop", place="full"),
                                               Item(kind="app", app="ok.desktop")])
    steps = launch.plan(routine, FakeSystem(installed={"ok.desktop"}))
    assert steps.apps == ["ok.desktop"] and steps.slots == []
    assert steps.problems == ["O app gone.desktop não está instalado"]


def test_start_asks_for_places_before_opening_anything():
    system = FakeSystem()
    assert launch.start(gamer(), system) == []
    kinds = [c[0] for c in system.calls]
    assert kinds == ["dnd", "power", "arrange", "app", "app", "spawn", "shell"]
    arrange = system.calls[2][1]
    assert arrange["wait"] == launch.WAIT_SECONDS and len(arrange["windows"]) == 3
    assert launch.read_active()["routine"] == "gamer"


def test_stop_gives_back_dnd_and_power():
    system = FakeSystem(power="balanced")
    launch.start(gamer(), system)
    assert system.dnd is True and system.power == "performance"
    assert launch.stop(system) == "Modo gamer"
    assert system.dnd is False and system.power == "balanced"
    assert launch.read_active() is None
    assert launch.stop(system) is None


def test_switching_routines_returns_to_normal_first():
    system = FakeSystem(power="balanced")
    launch.start(gamer(), system)
    calm = Routine(id="calm", name="Calma", items=[Item(kind="app", app="x.desktop")])
    launch.start(calm, system)
    assert system.dnd is False and system.power == "balanced"
    assert launch.read_active()["restore"] == {}
    launch.stop(system)
    assert system.dnd is False and system.power == "balanced"


def test_problems_without_extension_or_power_profiles():
    system = FakeSystem(extension=False, power=None)
    problems = launch.start(gamer(), system)
    assert "O perfil de energia não pode ser mudado neste PC" in problems
    assert any("extensão do MyLinux" in p for p in problems)
    assert [c[1] for c in system.calls if c[0] == "app"] == ["steam.desktop", "discord.desktop"]


def test_two_browser_windows_wait_a_little_between_them():
    routine = Routine(id="r", name="R", items=[Item(kind="sites", urls=["https://a.com"]),
                                               Item(kind="sites", urls=["https://b.com"], browser="firefox_firefox.desktop")])
    system = FakeSystem()
    launch.start(routine, system)
    assert [c[0] for c in system.calls] == ["spawn", "sleep", "spawn"]
    assert system.calls[1] == ("sleep", launch.BROWSER_GAP_SECONDS)
    assert system.calls[2][1] == "firefox_firefox.desktop"


def test_scope_name_follows_gnome():
    assert launch.scope_name("org.gnome.Ptyxis.desktop", 12) == "app-gnome-org.gnome.Ptyxis-12.scope"
    assert launch.scope_name("mylinux-routine-gamer.desktop", 9) == "app-gnome-mylinux\\x2droutine\\x2dgamer-9.scope"


def test_shortcut_starts_and_stops_the_routine():
    entry = shortcut.desktop_entry(gamer())
    assert "Exec=/home/u/.local/bin/mylinux routine start gamer" in entry
    assert "Actions=stop;" in entry and "Exec=/home/u/.local/bin/mylinux routine stop" in entry
    assert "Icon=mylinux-routine-gamer" in entry
    assert "Comment=Rotina do MyLinux: " in entry


def test_shortcut_quotes_an_executable_with_spaces(monkeypatch):
    monkeypatch.setattr(shortcut, "executable", lambda: "'/opt/My Apps/python3' -m mylinux")
    entry = shortcut.desktop_entry(gamer())
    keyfile = GLib.KeyFile()
    keyfile.load_from_data(entry, len(entry.encode()), GLib.KeyFileFlags.NONE)
    exec_line = keyfile.get_string("Desktop Entry", "Exec")
    assert exec_line == '"/opt/My Apps/python3" -m mylinux routine start gamer'
    ok, argv = GLib.shell_parse_argv(exec_line)
    assert argv == ["/opt/My Apps/python3", "-m", "mylinux", "routine", "start", "gamer"]


def test_shortcut_files_follow_the_routines():
    routine = gamer()
    shortcut.write(routine, None)
    assert (shortcut.APPS_DIR / "mylinux-routine-gamer.desktop").exists()
    assert shortcut.icon_path("gamer").exists()

    routine.shortcut = False
    shortcut.write(routine)
    assert not (shortcut.APPS_DIR / "mylinux-routine-gamer.desktop").exists()
    assert not shortcut.icon_path("gamer").exists()

    shortcut.write(Routine(id="old", name="Old"))
    shortcut.sync([gamer()])
    assert list(shortcut.APPS_DIR.glob("*.desktop")) == []


def test_icon_is_a_colored_squircle():
    icon = shortcut.make_icon(Routine(id="r", name="Rotina", color="#c01c28"), None)
    assert icon.size == (shortcut.SIZE, shortcut.SIZE)
    assert icon.getpixel((2, 2))[3] == 0
    r, g, b, a = icon.getpixel((shortcut.SIZE // 2, shortcut.SIZE - 8))
    assert a == 255 and r > g and r > b


def test_icon_puts_the_symbol_in_the_middle():
    symbol = Image.new("RGBA", (64, 64), (0, 255, 0, 255))
    png = BytesIO()
    symbol.save(png, "PNG")
    icon = shortcut.make_icon(Routine(id="r", name="R", color="#1c71d8"), png.getvalue())
    assert icon.getpixel((shortcut.SIZE // 2, shortcut.SIZE // 2)) == (0, 255, 0, 255)
    assert icon.getpixel((shortcut.SIZE // 2, 20))[1] != 255


def test_shortcut_symbol_from_the_icon_theme_without_gtk():
    png = shortcut.theme_symbol("input-gaming-symbolic", 64)
    if png is None:
        pytest.skip("Adwaita icon theme not installed")
    glyph = Image.open(BytesIO(png)).convert("RGBA")
    data = glyph.tobytes()
    colors = {tuple(data[i:i + 3]) for i in range(0, len(data), 4) if data[i + 3] > 200}
    assert glyph.size == (64, 64) and colors == {(255, 255, 255)}


def test_missing_app_is_none_not_an_error():
    assert launch.desktop_info("does-not-exist.desktop") is None
    assert launch.System().has_app("does-not-exist.desktop") is False
    assert launch.app_name("does-not-exist.desktop") == "does-not-exist"


def test_app_icon_follows_the_theme_inheritance(tmp_path, monkeypatch):
    from mylinux import appicons

    for theme, inherits in (("Mine", "Parent"), ("Parent", "hicolor")):
        folder = tmp_path / "icons" / theme
        folder.mkdir(parents=True)
        (folder / "index.theme").write_text(f"[Icon Theme]\nName={theme}\nInherits={inherits}\n")
    for size in ("48x48", "256x256", "scalable"):
        (tmp_path / "icons" / "Parent" / size / "apps").mkdir(parents=True)
    (tmp_path / "icons" / "Parent" / "48x48" / "apps" / "game.png").write_bytes(b"x")
    (tmp_path / "icons" / "Parent" / "256x256" / "apps" / "game.png").write_bytes(b"x")
    monkeypatch.setattr(appicons, "_bases", lambda: [tmp_path])
    monkeypatch.setattr(appicons, "_current_theme", lambda: "Mine")
    appicons.find.cache_clear()
    assert appicons.themes()[:3] == ["Mine", "Parent", "hicolor"]
    assert appicons.find("game").endswith("Parent/256x256/apps/game.png")
    assert appicons.find("missing") is None
    appicons.find.cache_clear()


def projects():
    claude = "cursor://anthropic.claude-code/open"
    return Routine(id="projects", name="Projetos", items=[
        Item(kind="app", app="cursor.desktop", open="/p/blog", then=claude, monitor="DP-3", place="top-left"),
        Item(kind="app", app="cursor.desktop", open="/p/shop", then=claude, monitor="DP-3", place="top-right"),
        Item(kind="app", app="cursor.desktop", open="/p/notes", then=claude, monitor="DP-3", place="bottom-left"),
        Item(kind="sites", browser="google-chrome.desktop", profile="Profile 1", monitor="DP-4", place="left"),
        Item(kind="command", command="make serve"),
    ])


def test_folders_queue_up_and_open_ones_only_move():
    system = FakeSystem(titles=[("cursor.desktop", "README.md - notes - Cursor")])
    steps = launch.plan(projects(), system)
    assert [i.open for i in steps.queue] == ["/p/blog", "/p/shop"]
    assert steps.slots[:3] == [
        {"app": "cursor.desktop", "new": True, "focus": True, "rect": [0, 0, 0.5, 0.5], "monitor": "DP-3"},
        {"app": "cursor.desktop", "new": True, "focus": True, "rect": [0.5, 0, 0.5, 0.5], "monitor": "DP-3"},
        {"app": "cursor.desktop", "title": "notes", "rect": [0, 0.5, 0.5, 0.5], "monitor": "DP-3"},
    ]
    assert steps.apps == []
    assert steps.spawns == [("google-chrome.desktop", ["/usr/bin/google-chrome", "--profile-directory=Profile 1", "--new-window"])]


def test_a_folder_without_then_waits_for_a_new_window_without_focus():
    routine = Routine(id="r", name="R", items=[Item(kind="app", app="code.desktop", open="/p/blog", place="full")])
    [slot] = launch.plan(routine, FakeSystem()).slots
    assert slot == {"app": "code.desktop", "new": True, "rect": [0, 0, 1, 1]}


def test_folders_open_one_at_a_time_then_claude():
    system = FakeSystem()
    assert launch.start(projects(), system, background=False) == []
    kinds = [c[0] for c in system.calls]
    assert kinds[0] == "arrange"
    queue = [c for c in system.calls if c[0] in ("app", "wait", "sleep", "uri")]
    assert queue == [
        ("app", "cursor.desktop", "file:///p/blog"), ("wait", "cursor.desktop", 0), ("sleep", launch.THEN_DELAY_SECONDS),
        ("uri", "cursor://anthropic.claude-code/open"),
        ("app", "cursor.desktop", "file:///p/shop"), ("wait", "cursor.desktop", 1), ("sleep", launch.THEN_DELAY_SECONDS),
        ("uri", "cursor://anthropic.claude-code/open"),
        ("app", "cursor.desktop", "file:///p/notes"), ("wait", "cursor.desktop", 2), ("sleep", launch.THEN_DELAY_SECONDS),
        ("uri", "cursor://anthropic.claude-code/open"),
    ]
    assert ("shell", "make serve") in system.calls


def test_browser_window_in_a_profile_without_sites():
    item = Item(kind="sites", profile="Profile 3")
    assert launch.browser_commands(item, "google-chrome.desktop", ["chrome"]) == [["chrome", "--profile-directory=Profile 3", "--new-window"]]
    assert launch.browser_commands(item, "firefox_firefox.desktop", ["firefox"]) == [["firefox", "--new-window"]]
    assert "Navegador (Profile 3)" in launch.describe(Routine(id="r", name="R", items=[item]))
    assert launch.describe(Routine(id="r", name="R", items=[Item(kind="app", app="x.desktop", open="/p/blog")])) == "x (blog)"
    assert launch.describe(Routine(id="r", name="R")) == "Nada ainda"


def test_chrome_profiles_come_from_local_state(tmp_path, monkeypatch):
    folder = tmp_path / "google-chrome"
    folder.mkdir()
    (folder / "Local State").write_text(json.dumps({"profile": {"info_cache": {
        "Profile 1": {"name": "Work", "user_name": "ana@work.example"},
        "Default": {"name": "Ana", "user_name": "ana@example.com"},
    }}}))
    monkeypatch.setattr(launch, "PROFILE_DIRS", {"google-chrome": str(folder)})
    assert launch.browser_profiles("google-chrome.desktop") == [
        ("Default", "Ana (ana@example.com)"), ("Profile 1", "Work (ana@work.example)")]
    assert launch.browser_profiles("firefox_firefox.desktop") == []


class SmarthomeSystem(FakeSystem):
    def __init__(self, devices, failing=(), **kwargs):
        super().__init__(**kwargs)
        self.devices = devices
        self.failing = set(failing)
        self.sent = []
        self.before_snapshot = None

    def smarthome_snapshot(self, targets):
        if self.before_snapshot:
            self.before_snapshot()
        out = {}
        for ident, name in targets:
            found = ident if ident in self.devices else next((i for i, d in self.devices.items() if d["name"] == name), None)
            if found:
                out[found] = {k: (dict(v) if isinstance(v, dict) else v) for k, v in self.devices[found].items()}
        return out

    def smarthome_control(self, ident, action, value=None):
        if ident in self.failing:
            raise RuntimeError("não respondeu")
        self.sent.append((ident, action, value))


def lamp(**changes):
    base = {"name": "Desk lamp", "type": "LIGHT", "on": True, "brightness": 100, "color": None, "white": "soft_white",
            "temperature": None, "modes": {}}
    return {**base, **changes}


def air_conditioner(**changes):
    base = {"name": "Living room AC", "type": "AIR_CONDITIONER", "on": False, "brightness": None, "color": None,
            "white": None, "temperature": 24.0, "modes": {"AC.ACMode": "ACMode.auto", "AC.FanMode": "FanMode.auto"}}
    return {**base, **changes}


def cinema():
    return Routine(id="cinema", name="Cinema", smarthome=[
        SmarthomeAction(id="lamp", name="Desk lamp", type="LIGHT", color="purple", brightness=40),
        SmarthomeAction(id="ac", name="Living room AC", type="AIR_CONDITIONER", temperature=21,
                        modes={"AC.ACMode": "ACMode.cool"}),
    ])


def test_smarthome_survives_save_and_bad_values_are_dropped():
    model.save([cinema()])
    assert model.load() == [cinema()]
    saved = json.loads(model.FILE.read_text())["routines"][0]["smarthome"][0]
    assert set(saved) == {"id", "name", "type", "turn_on", "brightness", "color", "white", "temperature", "modes"}
    raw = {"id": "x", "name": "X", "smarthome": [
        {"id": "a", "name": "A", "type": "LIGHT", "brightness": 0, "color": "preto", "white": "fluorescent"},
        {"id": "b", "name": "B", "color": "Turquesa", "white": "warm_white", "temperature": "cold", "modes": "x"},
        {"name": "no id"}, "junk"]}
    a, b = Routine.from_dict(raw).smarthome
    assert (a.brightness, a.color, a.white) == (None, "", "")
    assert (b.color, b.white, b.temperature, b.modes) == ("turquoise", "", None, {})


def test_steps_turn_on_then_color_then_brightness():
    assert cinema().smarthome[0].steps() == [("turn_on", None), ("color", "purple"), ("brightness", 40)]
    assert cinema().smarthome[1].steps() == [("turn_on", None), ("mode", "ACMode.cool"), ("temperature", 21)]
    assert SmarthomeAction(id="x", name="X", turn_on=False, color="red").steps() == [("turn_off", None)]
    assert cinema().smarthome[0].summary() == "Acesa · Roxo · 40%"
    assert cinema().smarthome[1].summary({"ACMode.cool": "Frio"}) == "Ligado · 21 °C · Frio"
    assert SmarthomeAction(id="x", name="X", type="LIGHT", turn_on=False).summary() == "Apagada"
    assert model.summary(cinema()) == "1 luz em roxo · ar 21 °C"


def test_summary_of_the_smarthome_part():
    lights_off = Routine(id="n", name="N", smarthome=[
        SmarthomeAction(id="a", name="A", type="LIGHT", turn_on=False),
        SmarthomeAction(id="b", name="B", type="LIGHT", turn_on=False),
        SmarthomeAction(id="c", name="C", type="AIR_CONDITIONER", turn_on=False),
        SmarthomeAction(id="d", name="D", type="SMARTPLUG"),
    ])
    assert model.smarthome_parts(lights_off) == ["2 luzes apagadas", "ar desligado", "1 aparelho"]
    mixed = Routine(id="m", name="M", smarthome=[
        SmarthomeAction(id="a", name="A", type="LIGHT", color="red"),
        SmarthomeAction(id="b", name="B", type="LIGHT", white="warm_white"),
        SmarthomeAction(id="c", name="C", type="THERMOSTAT"),
    ])
    assert model.smarthome_parts(mixed) == ["2 luzes", "ar ligado"]


def test_start_applies_the_ambience_and_stop_gives_back_only_what_it_changed():
    system = SmarthomeSystem({"lamp": lamp(), "ac": air_conditioner()})
    launch.start(cinema(), system, background=False)
    assert system.sent == [("lamp", "turn_on", None), ("lamp", "color", "purple"), ("lamp", "brightness", 40),
                           ("ac", "turn_on", None), ("ac", "mode", "ACMode.cool"), ("ac", "temperature", 21)]
    restore = launch.read_active()["restore"]["smarthome"]
    assert restore["lamp"]["touched"] == ["on", "color", "brightness"]
    assert restore["ac"]["touched"] == ["on", "mode:AC.ACMode", "temperature"]
    system.sent.clear()
    assert launch.stop(system, background=False) == "Cinema"
    assert system.sent == [("lamp", "turn_on", None), ("lamp", "white", "soft_white"), ("lamp", "brightness", 100),
                           ("ac", "turn_off", None)]


def test_a_light_that_was_off_gets_its_color_back_and_goes_off():
    system = SmarthomeSystem({"lamp": lamp(on=False, color="blue", white=None, brightness=30)})
    red = Routine(id="g", name="G", smarthome=[SmarthomeAction(id="lamp", name="Desk lamp", type="LIGHT", color="red")])
    launch.start(red, system, background=False)
    system.sent.clear()
    launch.stop(system, background=False)
    assert system.sent == [("lamp", "color", "blue"), ("lamp", "turn_off", None)]


def test_turning_lights_off_for_the_night_brings_them_back_on():
    system = SmarthomeSystem({"lamp": lamp(color="orange", white=None)})
    night = Routine(id="d", name="Dormir", smarthome=[SmarthomeAction(id="lamp", name="Desk lamp", type="LIGHT", turn_on=False)])
    launch.start(night, system, background=False)
    assert system.sent == [("lamp", "turn_off", None)]
    system.sent.clear()
    launch.stop(system, background=False)
    assert system.sent == [("lamp", "turn_on", None)]


def test_a_device_whose_id_changed_is_found_by_name():
    system = SmarthomeSystem({"new-id": lamp()})
    launch.start(cinema(), system, background=False)
    assert ("new-id", "color", "purple") in system.sent
    [notice] = [c for c in system.calls if c[0] == "notify"]
    assert "Living room AC: não respondeu ou não existe mais" in notice[2]


def test_stopping_before_the_snapshot_arrives_applies_nothing():
    system = SmarthomeSystem({"lamp": lamp()})
    system.before_snapshot = lambda: launch.ACTIVE.unlink()
    launch.start(cinema(), system, background=False)
    assert system.sent == []


def test_switching_gives_the_first_ambience_back_before_the_second():
    system = SmarthomeSystem({"lamp": lamp(), "ac": air_conditioner()})
    launch.start(cinema(), system, background=False)
    system.sent.clear()
    system.devices["lamp"] = lamp(color="purple", white=None, brightness=40)
    other = Routine(id="o", name="Outra", smarthome=[SmarthomeAction(id="lamp", name="Desk lamp", type="LIGHT",
                                                                    white="cool_white")])
    launch.start(other, system, background=False)
    first_back = [("lamp", "turn_on", None), ("lamp", "white", "soft_white"), ("lamp", "brightness", 100),
                  ("ac", "turn_off", None)]
    assert system.sent[:4] == first_back
    assert system.sent[4:] == [("lamp", "turn_on", None), ("lamp", "white", "cool_white")]


def test_a_device_that_fails_is_reported_and_the_others_still_change():
    system = SmarthomeSystem({"lamp": lamp(), "ac": air_conditioner()}, failing={"lamp"})
    launch.start(cinema(), system, background=False)
    assert ("ac", "temperature", 21) in system.sent
    [notice] = [c for c in system.calls if c[0] == "notify"]
    assert notice[1] == "Cinema" and "Desk lamp: não respondeu" in notice[2]


def test_a_failed_snapshot_leaves_everything_as_it_was():
    system = SmarthomeSystem({"lamp": lamp()})

    def unavailable(_targets):
        raise RuntimeError("sem conta")

    system.smarthome_snapshot = unavailable
    launch.start(cinema(), system, background=False)
    assert system.sent == []
    assert ("notify", "Cinema", "Luzes e ar ficaram como estavam: sem conta") in system.calls


def test_the_queue_runs_in_the_background_and_in_order():
    system = SmarthomeSystem({"lamp": lamp()})
    routine = Routine(id="g", name="G", smarthome=[SmarthomeAction(id="lamp", name="Desk lamp", type="LIGHT", color="red")])
    launch.start(routine, system)
    launch.stop(system)
    launch.wait_smarthome()
    assert system.sent == [("lamp", "turn_on", None), ("lamp", "color", "red"), ("lamp", "turn_on", None),
                           ("lamp", "white", "soft_white")]


DEVICES = [
    {"id": "lamp", "name": "Desk lamp", "type": "LIGHT", "reachable": True,
     "capabilities": {"color": True, "white": True, "brightness": True}},
    {"id": "right", "name": "Right", "type": "LIGHT", "reachable": False, "capabilities": {"color": True}},
    {"id": "dimmer", "name": "Dimmer", "type": "LIGHT", "reachable": True, "capabilities": {"brightness": True}},
    {"id": "plug", "name": "Plug", "type": "SMARTPLUG", "reachable": True, "capabilities": {}},
    {"id": "ac", "name": "Living room AC", "type": "AIR_CONDITIONER", "reachable": True,
     "capabilities": {"temperature": True}, "temperature": {"min": 22, "max": 30},
     "modes": [{"id": "AC.ACMode", "options": [{"id": "ACMode.cool"}]},
               {"id": "AC.FanMode", "options": [{"id": "FanMode.auto"}]}]},
]


def test_ambience_templates_use_what_each_device_can_do():
    gamer_ = model.from_template("gamer", [], set(), ["DP-3"], DEVICES)
    by_id = {a.id: a for a in gamer_.smarthome}
    assert set(by_id) == {"lamp", "dimmer", "ac"}
    assert (by_id["lamp"].color, by_id["lamp"].brightness) == ("purple", 40)
    assert (by_id["dimmer"].color, by_id["dimmer"].brightness) == ("", 40)
    assert (by_id["ac"].temperature, by_id["ac"].modes) == (22.0, {"AC.ACMode": "ACMode.cool"})
    sleep = model.from_template("sleep", [], set(), [], DEVICES)
    assert [a.turn_on for a in sleep.smarthome if a.type == "LIGHT"] == [False, False]
    assert next(a for a in sleep.smarthome if a.id == "ac").modes == {"AC.ACMode": "ACMode.cool"}
    cinema_ = model.from_template("cinema", [], set(), [], DEVICES)
    assert next(a for a in cinema_.smarthome if a.id == "lamp").white == "warm_white"
    assert "2 luzes" in model.summary(cinema_) and "ar 23 °C" in model.summary(cinema_)
    assert model.from_template("gamer", [], set(), []).smarthome == []


def test_restore_steps_bring_back_only_what_was_touched():
    before = {"type": "AIR_CONDITIONER", "on": True, "temperature": 24.0,
              "modes": {"AC.ACMode": "ACMode.auto", "AC.FanMode": "FanMode.auto"},
              "touched": ["on", "mode:AC.ACMode"]}
    assert launch.restore_steps(before) == [("turn_on", None), ("mode", "ACMode.auto")]
    assert launch.restore_steps({**before, "on": False}) == [("turn_off", None)]
