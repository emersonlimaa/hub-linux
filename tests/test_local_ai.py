import io
import json
import subprocess
import urllib.error

import pytest

from mylinux.alexa_bridge.actions import Actions
from mylinux.alexa_bridge.commands import Command
from mylinux.ask import local_ai, rules
from mylinux.ask.agent import AgentError, App
from mylinux.ask.controls import Controls
from mylinux.ask.launcher import Requests
from mylinux.ask.local_ai import Catalog, LocalAIError, Settings, Step, start_ollama, validate
from mylinux.ask.store import FAILED, NOTHING, OPENED, PC, PHONE

from test_alexa_bridge import FakeMusic, FakeRoutines, FakeSound
from test_ask import CTX, FakeSystem, store  # noqa: F401

CAT = Catalog(
    apps=list(CTX.apps),
    routines=[("modo-gamer", "Modo gamer"), ("trabalho", "Trabalho"), ("projeto-alfa", "Projeto Alfa")],
    active=None,
    smarthome=[("Esquerda", "Lâmpada"), ("Ar condicionado da sala", "Ar-condicionado")],
    sites=[("Notícias", "https://example.com/news")],
)


def step(kind, target="", value=""):
    return {"type": kind, "target": target, "value": value}


def test_simple_steps_and_volume_forms():
    raw = [step("mute"), step("unmute"), step("volume", value="30"), step("volume", value="+10")]
    steps, problems = validate(raw, CAT)
    assert [s.text() for s in steps] == ["mute", "unmute", "volume 30", "volume +10"]
    assert problems == []
    steps, problems = validate([step("volume", value="150%"), step("volume", value="mais"),
                                step("volume", value="alto")], CAT)
    assert [s.value for s in steps] == ["100", "+10"]
    assert problems == ["volume sem número: alto"]


def test_music_words_are_normalized():
    steps, problems = validate([step("music", value="Próxima"), step("music", value="pause"),
                                step("music", value="dançar")], CAT)
    assert [s.value for s in steps] == ["next", "pause"]
    assert problems == ["música: não sei \"dançar\""]


def test_routines_and_apps_are_found_by_name():
    raw = [step("routine", "modo gamer"), step("routine", "alfa"), step("app", "steam"),
           step("app", "Trabalho"), step("app", "Discord"), step("routine", "Férias")]
    steps, problems = validate(raw, CAT)
    assert steps == [
        Step("routine", "modo-gamer", name="Modo gamer"),
        Step("routine", "projeto-alfa", name="Projeto Alfa"),
        Step("app", "steam.desktop", name="Steam"),
        Step("routine", "trabalho", name="Trabalho"),
    ]
    assert problems == ["app não instalado: Discord", "não há rotina \"Férias\""]


def test_sites_are_checked_and_named_sites_win():
    raw = [step("site", "youtube.com"), step("site", "Notícias"), step("site", "javascript:alert(1)"),
           step("site", "file:///etc/passwd")]
    steps, problems = validate(raw, CAT)
    assert [s.target for s in steps] == ["https://youtube.com", "https://example.com/news"]
    assert len(problems) == 2


def test_smarthome_targets_and_values():
    raw = [step("smarthome", "esquerda", "apagar"), step("smarthome", "ar condicionado", "23 graus"),
           step("smarthome", "luzes", "turn_off"), step("smarthome", "Quarto", "ligar"),
           step("smarthome", "Esquerda", "azul")]
    steps, problems = validate(raw, CAT)
    assert steps == [
        Step("smarthome", "Esquerda", "turn_off", "Esquerda"),
        Step("smarthome", "Ar condicionado da sala", "23", "Ar condicionado da sala"),
        Step("smarthome", "as luzes", "turn_off", "as luzes"),
    ]
    assert problems == ["a Casa não tem \"Quarto\"", "Esquerda: não sei \"azul\""]


def test_search_repeats_and_cap():
    steps, _ = validate([step("search")], CAT, "a live da NASA")
    assert steps == [Step("search", "a live da NASA")]
    steps, _ = validate([step("mute")] * 3, CAT)
    assert steps == [Step("mute")]
    raw = [step("volume", value=str(n)) for n in range(10, 90, 10)]
    assert len(validate(raw, CAT)[0]) == local_ai.MAX_STEPS
    steps, _ = validate([step("formatar o disco"), {"type": None}], CAT)
    assert steps == []


def test_prompt_lists_what_the_pc_has():
    catalog = Catalog(**{**CAT.__dict__, "active": "trabalho"})
    text = local_ai.prompt("muta o pc", catalog)
    assert "- Modo gamer" in text and "Rotina ativa agora: Trabalho" in text
    assert "- Esquerda (lâmpada)" in text and "- Notícias: https://example.com/news" in text
    assert "Apps instalados: Configurações, Google Chrome, Spotify, Steam" in text
    assert text.endswith("Pedido: muta o pc")


def test_catalog_leaves_the_pc_own_alexa_devices_out_of_smarthome():
    from types import SimpleNamespace as Device

    class Smarthome:
        def is_linked(self):
            return True

        def devices(self):
            return [Device(name="Esquerda", kind="LIGHT"), Device(name="Modo gamer", kind="SMARTPLUG"),
                    Device(name="Som do PC", kind="SMARTPLUG")]

    bridge = [Command("sound", "Som do PC", "sound"), Command("modo-gamer", "Modo gamer", "routine", "modo-gamer"),
              Command("news", "Notícias", "site", "https://example.com/news")]
    catalog = local_ai.catalog(CTX, smarthome=Smarthome(), routines=lambda: ([("modo-gamer", "Modo gamer")], None),
                           bridge=lambda: bridge)
    assert catalog.smarthome == [("Esquerda", "Lâmpada")]
    assert catalog.sites == [("Notícias", "https://example.com/news")]


def test_query_goes_with_schema_and_without_num_ctx():
    sent = []

    def caller(path, body=None, timeout=None):
        sent.append((path, body))
        content = json.dumps({"actions": [step("mute")], "reply": "Mutando"})
        return {"message": {"content": content}, "prompt_eval_count": 900}

    raw, answer = local_ai.query("muta o pc", CAT, "gemma4:e4b-it-qat", caller=caller)
    assert raw == [step("mute")] and answer == "Mutando"
    path, body = next(c for c in sent if c[0] == "/api/chat")
    assert body["model"] == "gemma4:e4b-it-qat"
    assert body["format"] == local_ai.SCHEMA and body["think"] is False and body["stream"] is False
    assert "num_ctx" not in body["options"]


def test_answer_out_of_format_is_an_error():
    with pytest.raises(LocalAIError):
        local_ai.query("x", CAT, caller=lambda *a, **k: {"message": {"content": "claro! vou mutar"}})


def test_stopped_local_ollama_is_started_once():
    calls, started = [], []

    def request(url, body=None, timeout=None):
        calls.append(url)
        if len(calls) == 1:
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        return {"ok": True}

    result = local_ai.call("/api/tags", request=request, start=lambda: started.append(1) or True)
    assert result == {"ok": True} and started == [1]
    assert calls == [local_ai.DEFAULT_URL + "/api/tags"] * 2

    def down(url, body=None, timeout=None):
        raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))

    with pytest.raises(LocalAIError, match="não está respondendo"):
        local_ai.call("/api/tags", request=down, start=lambda: False, installed=lambda: True)


def test_stopped_local_ollama_explains_how_to_start_it():
    def down(url, body=None, timeout=None):
        raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))

    with pytest.raises(LocalAIError, match="systemctl start ollama"):
        local_ai.call("/api/tags", request=down, start=lambda: False, installed=lambda: True)


def test_missing_ollama_says_it_is_not_installed_and_what_still_works():
    def down(url, body=None, timeout=None):
        raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))

    with pytest.raises(LocalAIError) as error:
        local_ai.call("/api/tags", request=down, start=lambda: False, installed=lambda: False)
    assert "não está instalado" in str(error.value) and "youtube.com" in str(error.value)
    assert "systemctl" not in str(error.value)


def test_ollama_is_found_on_the_path():
    assert local_ai.ollama_installed(which=lambda name: "/usr/local/bin/ollama" if name == "ollama" else None)
    assert not local_ai.ollama_installed(which=lambda name: None)


def test_only_a_user_ollama_unit_is_started():
    commands = []

    def run(command, **_kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0 if user_unit else 1)

    user_unit = False
    assert not start_ollama(run=run, request=lambda *a, **k: {}, sleep=lambda s: None)
    assert commands == [["systemctl", "--user", "cat", "ollama.service"]]
    user_unit, commands[:] = True, []
    assert start_ollama(run=run, request=lambda *a, **k: {}, sleep=lambda s: None)
    assert commands[-1] == ["systemctl", "--user", "start", "ollama.service"]


def test_remote_ollama_is_never_started_here():
    started, urls = [], []

    def down(url, body=None, timeout=None):
        urls.append(url)
        raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))

    with pytest.raises(LocalAIError):
        local_ai.call("/api/tags", request=down, start=lambda: started.append(1) or True,
                      base_url="http://192.0.2.10:11434")
    assert started == [] and urls == ["http://192.0.2.10:11434/api/tags"]


def test_calls_go_to_the_address_in_the_settings(tmp_path, monkeypatch):
    path = tmp_path / "local_ai.json"
    monkeypatch.setattr(local_ai, "SETTINGS_FILE", path)
    local_ai.update(url="ollama.lan:11434/")
    urls = []
    local_ai.call("/api/version", request=lambda url, body=None, timeout=None: urls.append(url) or {})
    assert urls == ["http://ollama.lan:11434/api/version"]


def test_missing_model_says_so():
    def request(url, body=None, timeout=None):
        raise urllib.error.HTTPError("u", 404, "nf", {}, io.BytesIO(b'{"error":"model \\"x\\" not found"}'))

    with pytest.raises(LocalAIError, match="O modelo x não está"):
        local_ai.call("/api/chat", {"model": "x"}, request=request, start=lambda: True)


def test_settings_default_on_and_saved(tmp_path):
    path = tmp_path / "local_ai.json"
    assert Settings.load(path) == Settings(on=True, model=local_ai.MODEL, search=True, url=local_ai.DEFAULT_URL)
    local_ai.update(path, on=False, model="gemma4:12b-it-qat")
    assert Settings.load(path) == Settings(on=False, model="gemma4:12b-it-qat", search=True)
    path.write_text('{"model": "", "search": false, "url": "not a url"}')
    assert Settings.load(path) == Settings(on=True, model=local_ai.MODEL, search=False)
    with pytest.raises(ValueError):
        local_ai.update(path, url="ftp://x")
    assert local_ai.update(path, url="https://gpu.lan:11434").url == "https://gpu.lan:11434"


def test_url_helpers():
    assert local_ai.normalize_url("192.0.2.5:11434") == "http://192.0.2.5:11434"
    assert local_ai.normalize_url(" http://localhost:11434/ ") == "http://localhost:11434"
    assert local_ai.normalize_url("") is None and local_ai.normalize_url(None) is None
    assert local_ai.is_local("http://localhost:11434") and not local_ai.is_local("http://192.0.2.5:11434")


class Routines(FakeRoutines):
    def stop(self):
        return self.turn_off(self.active_now) if self.active_now else None


class Music(FakeMusic):
    def __init__(self, playing=False):
        super().__init__(playing)
        self.skips = []

    def control(self, action):
        self.skips.append(action)
        return self.state is not None


def actions(sound=None, music=None):
    done = []
    parts = Actions(sound=sound or FakeSound(), routines=Routines(), music=music or Music(),
                    screen_locker=lambda: done.append("lock") or True,
                    power=lambda action: done.append(action) or True)
    parts.done = done
    return parts


def test_controls_sound_volume_and_music():
    sound = FakeSound(muted=True, volume=40)
    music = Music(playing=True)
    result = Controls(actions=actions(sound, music)).run([
        Step("volume", value="+10"), Step("mute"), Step("unmute"),
        Step("music", value="play"), Step("music", value="next"), Step("music", value="pause"),
    ])
    assert result.done == ["volume em 50%", "PC mudo", "som de volta", "música tocando", "próxima música",
                           "música pausada"]
    assert sound.requests[:2] == [("volume", 50), False]
    assert music.toggles == 1 and music.skips == ["next"]


def test_controls_without_player_and_routines():
    parts = actions(music=Music(playing=None))
    result = Controls(actions=parts).run([Step("music", value="play"), Step("stop_routine"),
                                          Step("routine", "modo-gamer"), Step("stop_routine")])
    assert result.problems == ["nenhum player de música aberto", "nenhuma rotina estava ativa"]
    assert result.done == ["começou modo-gamer", "voltou ao normal"]


def test_controls_report_failures_from_the_bridge_actions():
    class Broken(Routines):
        def turn_on(self, routine_id):
            return "erro: a rotina não existe mais no MyLinux"

    parts = actions()
    parts._routines = Broken()
    result = Controls(actions=parts).run([Step("routine", "sumiu")])
    assert result.problems == ["a rotina não existe mais no MyLinux"] and result.done == []


def test_controls_leave_apps_lock_and_suspend_for_later():
    parts = actions()
    controls = Controls(actions=parts)
    result = controls.run([Step("suspend"), Step("app", "steam.desktop"), Step("site", "https://x.com"),
                           Step("lock"), Step("search", "live da NASA")])
    assert [a.app or a.url for a in result.to_open] == ["steam.desktop", "https://x.com"]
    assert result.later == ["suspend", "lock"] and result.searches == ["live da NASA"]
    assert parts.done == []
    assert controls.run_later("lock") is None and parts.done == ["lock"]


def test_controls_smarthome_goes_to_the_command_code(monkeypatch):
    from mylinux.smarthome import command

    asked = []

    def execute(smarthome, action, target, value):
        asked.append((action, target, value))
        return None if target == "Sumiu" else {"state": OPENED, "reply": f"{target} ok"}

    monkeypatch.setattr(command, "execute", execute, raising=False)

    class Smarthome:
        def is_linked(self):
            return True

    result = Controls(actions=actions(), smarthome=Smarthome()).run([
        Step("smarthome", "Esquerda", "turn_off", "Esquerda"), Step("smarthome", "Ar", "23", "Ar"),
        Step("smarthome", "Sumiu", "turn_on", "Sumiu")])
    assert asked == [("turn_off", "Esquerda", None), ("brightness", "Ar", "23"), ("turn_on", "Sumiu", None)]
    assert result.done == ["Esquerda ok", "Ar ok"] and result.problems == ["a Casa não tem \"Sumiu\""]


def test_controls_without_smarthome_devices():
    class Empty:
        def is_linked(self):
            return False

    result = Controls(actions=actions(), smarthome=Empty()).run([Step("smarthome", "Esquerda", "turn_on")])
    assert result.problems == ["nenhum aparelho da casa configurado (veja a página Casa)"]


def make(store, steps, answer="", claude=None, on=True, search=True, parts=None, local_error=None):  # noqa: F811
    asked, sleeps = {"local": [], "claude": []}, []

    def local_ask(text, catalog, model):
        asked["local"].append((text, model))
        if local_error:
            raise local_error
        return steps, answer

    def ask(text, ctx):
        asked["claude"].append(text)
        if isinstance(claude, Exception):
            raise claude
        return claude or ([], "")

    parts = parts or actions()
    system = FakeSystem()
    requests = Requests(
        store=store, system=system, context=lambda: CTX, ask=ask,
        settings=lambda: Settings(on=on, model="m", search=search),
        local_ask=local_ask, catalog=lambda ctx: CAT, controls=Controls(actions=parts),
        bridge=lambda: [Command("modo-gamer", "Modo gamer", "routine", "modo-gamer")],
        sleep=sleeps.append,
    )
    requests.test = {"asked": asked, "system": system, "parts": parts, "sleeps": sleeps}
    return requests


def test_local_ai_mutes_and_opens(store):  # noqa: F811
    requests = make(store, [step("mute"), step("app", "Steam")])
    item = requests.ask("muta o pc e abre o steam", PC, background=False)
    assert item.state == OPENED and item.ai == "local" and item.agent
    assert item.reply == "PC mudo; abrindo Steam"
    assert item.opened == ["Steam", "PC mudo"]
    assert requests.test["asked"]["local"] == [("muta o pc e abre o steam", "m")]
    assert requests.test["asked"]["claude"] == []
    assert ("launch", "steam.desktop") in requests.test["system"].calls


def test_local_ai_sends_only_the_search_to_claude(store):  # noqa: F811
    claude = ([{"type": "site", "url": "https://example.com/news"}], "Abrindo a live")
    requests = make(store, [step("pause_nothing"), step("music", value="pause"), step("search", "live da NASA")],
                    claude=claude, parts=actions(music=Music(playing=True)))
    item = requests.ask("pausa a música e abre a live da NASA", PHONE, background=False)
    assert requests.test["asked"]["claude"] == ["live da NASA"]
    assert item.ai == "local+claude" and item.state == OPENED
    assert item.reply == "Música pausada; abrindo Google Chrome: example.com/news"


def test_search_off_keeps_everything_on_the_pc(store):  # noqa: F811
    requests = make(store, [step("search", "live da NASA")], search=False)
    item = requests.ask("abre a live da NASA", PC, background=False)
    assert requests.test["asked"]["claude"] == []
    assert item.state == FAILED and "a pesquisa pelo Claude está desligada" in item.reply


def test_claude_error_in_a_search_does_not_undo_the_rest(store):  # noqa: F811
    requests = make(store, [step("mute"), step("search", "x")], claude=AgentError("O Claude demorou demais."))
    item = requests.ask("muta e acha x", PC, background=False)
    assert item.state == OPENED and item.reply == "PC mudo. Não deu: O Claude demorou demais"


def test_nothing_understood_keeps_the_ai_answer(store):  # noqa: F811
    requests = make(store, [], answer="Não sei responder perguntas sobre as horas.")
    item = requests.ask("que horas são", PC, background=False)
    assert item.state == NOTHING and item.reply == "Não sei responder perguntas sobre as horas."


def test_local_ai_down_is_a_clear_error(store):  # noqa: F811
    requests = make(store, [], local_error=LocalAIError("A IA do PC (Ollama) não está respondendo."))
    item = requests.ask("deixa o pc quietinho", PC, background=False)
    assert item.state == FAILED and item.reply == "A IA do PC (Ollama) não está respondendo."
    assert requests.test["asked"]["claude"] == []


def test_suspend_runs_after_the_request_is_saved(store):  # noqa: F811
    seen = []
    parts = actions()
    requests = make(store, [step("mute"), step("suspend")], parts=parts)
    parts._power = lambda action: seen.append((action, store.items()[0].state)) or True
    item = requests.ask("muta e suspende", PC, background=False)
    assert item.reply == "PC mudo; suspendendo o PC"
    assert seen == [("suspend", OPENED)]
    assert requests.test["sleeps"] == [1.5]


def test_failed_lock_is_added_to_the_reply(store):  # noqa: F811
    parts = actions()
    parts._screen_locker = lambda: False
    requests = make(store, [step("lock")], parts=parts)
    item = requests.ask("bloqueia o pc agora mesmo", PC, background=False)
    assert item.reply == "Bloqueando a tela. Não deu: a tela não bloqueou"


def test_ai_off_goes_straight_to_claude(store):  # noqa: F811
    requests = make(store, [step("mute")], on=False, claude=([{"type": "app", "app": "steam.desktop"}], ""))
    item = requests.ask("abre aquele jogo", PC, background=False)
    assert requests.test["asked"]["local"] == [] and requests.test["asked"]["claude"] == ["abre aquele jogo"]
    assert item.ai == "claude" and item.state == OPENED


def test_pc_alexa_names_skip_the_cloud_lights_path(store):  # noqa: F811
    requests = make(store, [step("routine", "Modo gamer")])

    class Smarthome:
        def is_linked(self):
            raise AssertionError("foi para a nuvem")

    requests._smarthome = Smarthome()
    item = requests.ask("liga o modo gamer", PC, background=False)
    assert item.state == OPENED and item.reply == "Começou modo-gamer"
    assert requests.test["parts"].routines().requests == [("turn_on", "modo-gamer")]


def test_direct_paths_still_skip_the_ai(store):  # noqa: F811
    requests = make(store, [step("mute")])
    item = requests.ask("abre o Steam", PC, background=False)
    assert requests.test["asked"]["local"] == [] and item.ai == "" and item.state == OPENED


def test_simple_phrases_skip_the_model():
    catalog = Catalog(apps=[App("onlyoffice.desktop", "OnlyOffice"), App("libreoffice.desktop", "LibreOffice")],
                  routines=[("modo-gamer", "Modo gamer"), ("trabalho", "Trabalho")])
    cases = {
        "Volume 50%": [step("volume", value="50")],
        "Por favor, volume em 30%.": [step("volume", value="30")],
        "aumenta o som": [step("volume", value="+10")],
        "muta o PC": [step("mute")],
        "volta o som": [step("unmute")],
        "próxima música": [step("music", value="next")],
        "pausa a música": [step("music", value="pause")],
        "liga o modo gamer": [step("routine", "modo-gamer")],
        "abre o Trabalho": [step("routine", "trabalho")],
        "abra o Only Office": [step("app", "onlyoffice.desktop")],
        "abrou libre office": [step("app", "libreoffice.desktop")],
        "para a rotina": [step("stop_routine")],
        "bloqueia a tela": [step("lock")],
        "suspende o pc": [step("suspend")],
    }
    for phrase, expected in cases.items():
        assert rules.without_ai(phrase, catalog) == expected, phrase
    for phrase in ("muta o pc e abre o steam", "abrou a nidesque", "que horas são", "Liga", "LibreOffice",
                   "toca Coldplay", ""):
        assert rules.without_ai(phrase, catalog) is None, phrase


def test_rule_request_does_not_ask_the_local_ai(store):  # noqa: F811
    requests = make(store, [step("app", "Steam")])
    item = requests.ask("Volume em 30%", PC, background=False)
    assert requests.test["asked"]["local"] == [] and requests.test["asked"]["claude"] == []
    assert item.state == OPENED and item.ai == "" and not item.agent
    assert item.reply == "Volume em 30%"


def test_model_loaded_by_mylinux_leaves_memory_soon():
    sent = []

    def caller(path, body=None, timeout=None):
        sent.append((path, body))
        if path == "/api/ps":
            return {"models": []}
        return {"message": {"content": json.dumps({"actions": [], "reply": "ok"})}}

    local_ai.query("x", CAT, "gemma4:e4b-it-qat", caller=caller)
    assert sent[-1][1]["keep_alive"] == local_ai.KEEP_ALIVE


def test_model_loaded_by_another_app_keeps_its_time():
    sent = []

    def caller(path, body=None, timeout=None):
        sent.append((path, body))
        if path == "/api/ps":
            return {"models": [{"name": "gemma4:e4b-it-qat", "model": "gemma4:e4b-it-qat"}]}
        return {"message": {"content": json.dumps({"actions": [], "reply": "ok"})}}

    local_ai.query("x", CAT, "gemma4:e4b-it-qat", caller=caller)
    assert "keep_alive" not in sent[-1][1]


def test_models_leave_embeddings_out():
    data = {"models": [{"name": "gemma4:e4b-it-qat"}, {"name": "nomic-embed-text"}, "junk", {"name": ""}]}
    assert local_ai.models(caller=lambda path, timeout=None: data) == ["gemma4:e4b-it-qat"]
