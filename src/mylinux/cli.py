from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import time
from pathlib import Path

from mylinux import __version__

SMARTHOME_ACTIONS = {"on": "turn_on", "off": "turn_off", "toggle": "toggle", "brightness": "brightness",
                     "color": "color", "white": "white"}
ALEXA_TYPES = "routine, app, site, request, volume, music, lock, suspend"
NO_MIRROR_HELP = "só liga o cabo e abre a Mesa, sem abrir o scrcpy"
WINDOW_LOG = "window.log"
WINDOW_LOG_BYTES = 256 * 1024


def _error(message: str, code: int = 1) -> int:
    print(f"erro: {message}", file=sys.stderr)
    return code


def _notify(title: str, body: str) -> None:
    try:
        subprocess.run(["notify-send", "-a", "MyLinux", "-i", "io.github.emersonlimaa.MyLinux", title, body], timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _mural_status() -> int:
    from mylinux.mural.apply import current_uri
    from mylinux.mural.config import Config
    from mylinux.mural.layout import bounding_box, read_monitors

    monitors = read_monitors()
    config = Config.load()
    _x, _y, width, height = bounding_box(monitors)
    print(f"Área total: {width}×{height}\n")
    for monitor in monitors:
        chosen = config.wallpapers.get(monitor.connector)
        print(monitor.describe())
        print(f"{'':<10} {Path(chosen).name if chosen else '(sem imagem)'}\n")
    print(f"Refazer ao mudar as telas: {'sim' if config.auto else 'não'}")
    print(f"Fundo atual: {current_uri() or '(nenhum)'}")
    return 0


def _mural_set(connector: str, image: str) -> int:
    from mylinux.mural.config import Config
    from mylinux.mural.layout import read_monitors

    path = Path(image).expanduser().resolve()
    if not path.is_file():
        return _error(f"{path} não existe")
    known = {m.connector for m in read_monitors()}
    if connector not in known:
        return _error(f"conector '{connector}' não existe. Disponíveis: {', '.join(sorted(known))}")
    config = Config.load()
    config.wallpapers[connector] = str(path)
    config.save()
    print(f"{connector} → {path.name}")
    return 0


def _mural_clear(connector: str) -> int:
    from mylinux.mural.config import Config

    config = Config.load()
    if config.wallpapers.pop(connector, None) is None:
        print(f"{connector} já estava sem imagem")
        return 0
    config.save()
    print(f"{connector} limpo")
    return 0


def _mural_apply() -> int:
    from mylinux.mural.apply import render_and_apply

    print(f"aplicado ({render_and_apply()})")
    return 0


def _mural_auto(value: str) -> int:
    from mylinux import service
    from mylinux.mural.config import Config

    config = Config.load()
    config.auto = value == "on"
    config.save()
    print(service.sync())
    return 0


def _mural(args: argparse.Namespace) -> int:
    action = args.action or "status"
    if action == "set":
        return _mural_set(args.connector, args.image)
    if action == "clear":
        return _mural_clear(args.connector)
    if action == "apply":
        return _mural_apply()
    if action == "auto":
        return _mural_auto(args.value)
    return _mural_status()


def _theme_status() -> int:
    from mylinux.theme import apply as theme
    from mylinux.theme.config import ThemeConfig

    config = ThemeConfig.load()
    print(f"Tema: {'aplicado' if theme.State.load().applied else 'padrão do sistema'}")
    print(f"Destaque: {config.accent}   Tom: {config.tone}   Intensidade: {config.amount}%")
    origin = "papel de parede" if config.source == "wallpaper" else "escolhidas à mão"
    print(f"Cores: {origin}, estilo {config.variant}")
    print("Onde: " + ", ".join(theme.target_labels(config)))
    for key, value in theme.current_settings().items():
        print(f"  {key}: {value}")
    return 0


def _theme_presets() -> int:
    from mylinux.theme.palette import PRESETS

    for preset in PRESETS:
        print(f"{preset.id:<12} {preset.name:<12} destaque {preset.accent}  tom {preset.tone}  {preset.amount}%")
    return 0


def _apply_theme_options(config, args: argparse.Namespace) -> str | None:
    from mylinux.theme.color import Color
    from mylinux.theme.material import VARIANTS
    from mylinux.theme.palette import find_preset

    if args.preset:
        preset = find_preset(args.preset)
        if preset is None:
            return f"paleta '{args.preset}' não existe (veja `mylinux theme presets`)"
        config.use_preset(preset)
    for name in ("accent", "tone"):
        value = getattr(args, name)
        if value:
            try:
                setattr(config, name, Color.parse(value).hex())
            except ValueError:
                return f"cor inválida: {value}"
            config.preset = ""
    if args.amount is not None:
        config.amount = max(0, min(100, args.amount))
        config.preset = ""
    if args.wallpaper or args.manual:
        config.source = "wallpaper" if args.wallpaper else "manual"
    if args.variant:
        if args.variant not in VARIANTS:
            return f"estilo '{args.variant}' não existe ({', '.join(VARIANTS)})"
        config.variant = args.variant
    return None


def _theme_apply(args: argparse.Namespace) -> int:
    from mylinux import service
    from mylinux.screen import panel
    from mylinux.theme import apply as theme
    from mylinux.theme.config import ThemeConfig

    config = ThemeConfig.load()
    problem = _apply_theme_options(config, args)
    if problem:
        return _error(problem)
    config.save()
    for line in theme.apply(config):
        print(line)
    print(service.sync())
    panel.refresh()
    return 0


def _theme_reset() -> int:
    from mylinux import service
    from mylinux.screen import panel
    from mylinux.theme import apply as theme

    for line in theme.reset():
        print(line)
    print(service.sync())
    panel.refresh()
    return 0


def _theme(args: argparse.Namespace) -> int:
    action = args.action or "status"
    if action == "presets":
        return _theme_presets()
    if action == "apply":
        return _theme_apply(args)
    if action == "reset":
        return _theme_reset()
    return _theme_status()


def _ask(args: argparse.Namespace) -> int:
    from mylinux.ask.launcher import Requests
    from mylinux.ask.store import OPENED

    item = Requests().ask(" ".join(args.text), "pc", background=False)
    print(item.reply)
    for opened in item.opened:
        print(f"  {opened}")
    return 0 if item.state == OPENED else 1


def _alexa_add(rest: list[str]) -> int:
    from mylinux.alexa_bridge import service as bridge

    if len(rest) < 2:
        return _error("uso: mylinux alexa add TIPO NOME [ALVO]", 2)
    try:
        added = bridge.add(rest[1], rest[0], " ".join(rest[2:]))
    except ValueError as exc:
        return _error(str(exc))
    print(f"adicionado: {added.name} ({added.info.label})")
    return 0


def _alexa_remove(rest: list[str]) -> int:
    from mylinux.alexa_bridge import service as bridge
    from mylinux.alexa_bridge.commands import fold

    name = " ".join(rest)
    found = next((c for c in bridge.commands() if fold(c.name) == fold(name) or c.id == name), None)
    if found is None or not bridge.remove(found.id):
        return _error(f"não achei (ou não dá para tirar) \"{name}\"")
    print(f"tirado: {found.name} (apague também no app Alexa)")
    return 0


def _alexa_commands() -> int:
    from mylinux.alexa_bridge import service as bridge
    from mylinux.alexa_bridge.commands import describe, phrases

    for command in bridge.commands():
        phrase, effect = phrases(command)[0]
        print(f"{command.name:24} {describe(command):34} \"{phrase}\" → {effect}")
    return 0


def _alexa_turn_on() -> int:
    from mylinux import service
    from mylinux.alexa_bridge import service as bridge

    if not bridge.is_ready() and not bridge.prepare():
        return _error("a ponte não ficou pronta")
    bridge.set_enabled(True)
    if not service.is_running():
        print(service.sync())
    return _alexa_status()


def _alexa_status() -> int:
    from datetime import datetime

    from mylinux.alexa_bridge import service as bridge

    info = bridge.summary()
    print("PC na Alexa " + ("ligado" if info["on"] else "desligado"))
    if not info["ready"]:
        print("a ponte não está preparada: mylinux alexa prepare")
    if info["on"]:
        if info["alexa"]:
            print("pareado com a Alexa (aparelho \"Som do PC\")")
        elif info["paired"]:
            print("pareado com outra casa inteligente")
        elif info["code"]:
            print(f"esperando o pareamento: código {info['code']}  (QR: {info['qr']})")
        if info["muted"] is not None:
            print("o PC está mudo" if info["muted"] else "o som do PC está ligado")
        print(f"firewall: {info['firewall']}")
    if info["last"]:
        print(f"último pedido: {info['last']} ({datetime.fromtimestamp(info['lastAt'] / 1000):%d/%m %H:%M})")
    if info["error"]:
        print(f"erro: {info['error']}")
    return 0


def _alexa(args: argparse.Namespace) -> int:
    from mylinux.alexa_bridge import service as bridge

    if args.action == "prepare":
        ok = bridge.prepare()
        print("a ponte da Alexa está pronta" if ok else "a ponte não ficou pronta")
        return 0 if ok else 1
    if args.action == "on":
        return _alexa_turn_on()
    if args.action == "off":
        bridge.set_enabled(False)
    elif args.action == "forget":
        bridge.forget()
        print("pareamento esquecido: apague também os aparelhos do PC no app Alexa")
    elif args.action == "add":
        return _alexa_add(args.rest)
    elif args.action == "remove":
        return _alexa_remove(args.rest)
    elif args.action == "commands":
        return _alexa_commands()
    return _alexa_status()


def _voice_status() -> int:
    from mylinux.ask import voice

    info = voice.summary()
    where = {"cuda": ", na placa de vídeo", "cpu": ", no processador"}.get(info["device"], "")
    print("escuta " + ("ligada" if info["on"] else "desligada") + f" (Whisper {voice.MODELS[info['model']]}{where})")
    print(f"chamada: {info['name']}")
    if not info["prepared"]:
        print("a voz do PC não está preparada: mylinux voice prepare")
    for key, label in (("loading", "carregando o Whisper"), ("listening", "ouvindo o microfone"),
                       ("waiting", f"ouviu \"{info['name']}\": esperando o pedido")):
        if info[key]:
            print(label)
    if info["partial"]:
        print(f"agora: {info['partial']}")
    if info["heard"]:
        print(f"última frase: {info['heard']}" + (" (virou pedido)" if info["request"] else ""))
    if info["error"]:
        print(f"erro: {info['error']}")
    return 0


def _voice(args: argparse.Namespace) -> int:
    from mylinux.ask import voice

    if args.action == "prepare":
        if voice.ready():
            print("a voz do PC já está preparada")
            return 0
        return 0 if voice.prepare() else 1
    if args.action in ("on", "off"):
        if args.action == "on" and not voice.ready():
            return _error("a voz do PC não está preparada; rode mylinux voice prepare")
        voice.set_enabled(args.action == "on")
    if args.action in ("name", "model"):
        if not args.rest:
            return _error(f"falta o {'nome' if args.action == 'name' else 'modelo'}", 2)
        try:
            voice.update(**{args.action: " ".join(args.rest)})
        except ValueError as exc:
            return _error(str(exc), 2)
    return _voice_status()


def _ai_parse(text: str) -> int:
    from mylinux.ask import agent, local_ai
    from mylinux.smarthome import shared

    if not text:
        return _error("diga o pedido: mylinux ai parse \"muta o PC\"", 2)
    settings = local_ai.Settings.load()
    catalog = local_ai.catalog(agent.context(), smarthome=shared())
    raw, answer = local_ai.query(text, catalog, settings.model)
    steps, problems = local_ai.validate(raw, catalog, text)
    for step in steps:
        print(f"  {step.text()}")
    if not steps:
        print("  (nada)")
    for problem in problems:
        print(f"  não daria: {problem}")
    if answer:
        print(f"IA: {answer}")
    return 0


def _ai(args: argparse.Namespace) -> int:
    from mylinux.ask import local_ai

    rest = " ".join(args.rest).strip()
    if args.action == "parse":
        return _ai_parse(rest)
    if args.action in ("on", "off"):
        local_ai.update(on=args.action == "on")
    elif args.action == "model":
        if not rest:
            print("\n".join(local_ai.models()))
            return 0
        local_ai.update(model=rest)
    elif args.action == "search":
        if rest not in ("on", "off"):
            return _error("mylinux ai search on|off", 2)
        local_ai.update(search=rest == "on")
    settings = local_ai.Settings.load()
    print("IA do PC " + ("ligada" if settings.on else "desligada (o Claude entende tudo)") + f" ({settings.model})")
    print("pesquisa na internet pelo Claude: " + ("ligada" if settings.search else "desligada"))
    return 0


def _routine_start(routines: list, routine_id: str) -> int:
    from mylinux.routines import launch, model

    routine = model.find(routines, routine_id)
    if routine is None:
        known = ", ".join(r.id for r in routines) or "nenhuma ainda (crie na janela, em Rotinas)"
        return _error(f"rotina '{routine_id}' não existe. Rotinas: {known}")
    problems = launch.start(routine)
    print(f"{routine.name} começou")
    for problem in problems:
        print(f"aviso: {problem}", file=sys.stderr)
    if problems and not sys.stdout.isatty():
        _notify(routine.name, "\n".join(problems))
    return 0


def _routine(args: argparse.Namespace) -> int:
    from mylinux.routines import launch, model

    routines = model.load()
    if args.action == "start":
        return _routine_start(routines, args.id)
    if args.action == "stop":
        name = launch.stop()
        print(f"{name} parou: o PC voltou ao que era" if name else "nenhuma rotina estava ativa")
        return 0
    active = launch.read_active()
    if not routines:
        print("Nenhuma rotina ainda. Crie na janela do MyLinux, em Rotinas.")
    for routine in routines:
        mark = "*" if active and active.get("routine") == routine.id else " "
        print(f"{mark} {routine.id:<16} {routine.name} — {model.summary(routine)}")
    return 0


def _print_services() -> None:
    from mylinux.status import services

    print("Serviços")
    for service in services.read(services.load()):
        since = f" {services.since_text(service.since)}" if service.state == services.ON else ""
        where = "sistema" if service.system else "usuário"
        url = f"  {service.url}" if service.url else ""
        label = services.STATE_LABELS.get(service.state, service.state)
        print(f"  {label:<10} {service.name}{since}  [{service.unit}, {where}]{url}")


def _print_machine(reading) -> None:
    from mylinux.monitor.resources.util import fmt_bytes, fmt_duration, fmt_pct
    from mylinux.status import machine

    temperature = f", {reading.temperature:.0f} °C" if reading.temperature is not None else ""
    print("\nComputador")
    print(f"  Processador {fmt_pct(reading.cpu)}{temperature}")
    print(f"  Memória     {fmt_bytes(reading.memory_used)} de {fmt_bytes(reading.memory_total)}")
    print(f"  Disco       {fmt_bytes(reading.disk_free)} livres de {fmt_bytes(reading.disk_total)}")
    print(f"  Ligado há   {fmt_duration(reading.uptime)}")
    if reading.updates is not None:
        print(f"  Atualizações {reading.updates[0]} ({reading.updates[1]} de segurança)")
    print("\nRede")
    print(f"  Internet    {machine.INTERNET_LABELS.get(reading.internet, reading.internet)}")
    print(f"  Casa        {', '.join(reading.home) or '—'}")
    print(f"  Tailscale   {', '.join(reading.tailscale) or 'desligado'}")


def _status(_args: argparse.Namespace) -> int:
    from mylinux import shell
    from mylinux.routines import launch
    from mylinux.status import machine

    reader = machine.Reader()
    active = launch.read_active()
    print(f"Rotina: {active['name']} (desde {time.strftime('%H:%M', time.localtime(active['started']))})"
          if active else "Rotina: nenhuma ativa")
    print(f"Extensão do MyLinux: {shell.state_text(shell.state())}\n")
    _print_services()
    time.sleep(0.4)
    _print_machine(reader.read())
    return 0


def _print_today(data: dict) -> None:
    print(f"Para fazer ({len(data['todo'])})")
    for item in data["todo"]:
        command = f"\n      $ {item['command']}" if item.get("command") else ""
        print(f"  [{item['id']}] {item['project']}: {item['text']}{command}")
    if data.get("unpushed"):
        print("Push esperando o seu ok: " + ", ".join(f"{s['project']} ({s['commits']})" for s in data["unpushed"]))
    if data.get("doneToday"):
        print(f"Feito hoje ({len(data['doneToday'])})")
        for done in data["doneToday"]:
            print(f"  {done['project']}: {done['done']}")


def _today_mark(action: str, item_id: str) -> int:
    from mylinux.today import store, watch

    if not item_id:
        print("Diga o id do item (mylinux today list mostra).")
        return 2
    state = {"done": store.DONE, "dismiss": store.DISMISSED, "reopen": store.OPEN}[action]
    ok = watch.mark(item_id, state)
    print("ok" if ok else "não achei esse item aberto")
    return 0 if ok else 1


def _today(args: argparse.Namespace) -> int:
    from mylinux.today import watch

    if args.action in ("done", "dismiss", "reopen"):
        return _today_mark(args.action, args.item)
    if args.action == "collect":
        data = watch.sweep(with_ai=True)
    else:
        try:
            data = json.loads(watch.cache().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = watch.sweep(with_ai=False)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=1))
    else:
        _print_today(data)
    return 0


def _claude_hooks(install: bool) -> int:
    from mylinux import service
    from mylinux.claude import settings

    for path, done, backup in (settings.install_all if install else settings.remove_all)():
        print(f"{path}: {done}")
        if backup is not None:
            print(f"  cópia de segurança: {backup}")
    print(service.sync())
    return 0


def _claude_test_light() -> int:
    from mylinux.claude import indicator

    try:
        indicator.Light().test()
    except Exception as exc:  # noqa: BLE001
        print(f"Não deu para testar: {exc}")
        return 1
    print("A luz ficou âmbar e voltou como estava.")
    return 0


def _claude_alerts() -> int:
    from mylinux.claude import alerts, indicator

    state = indicator.Light().state()
    names = ", ".join(state["devices"]) or "nenhuma lâmpada escolhida"
    lit = "; âmbar agora" if state["lit"] else ""
    print(f"Luz âmbar: {'ligada' if state['on'] else 'desligada'} ({names}){lit}")
    error = indicator.last_error()
    if error:
        print(f"  a última tentativa falhou: {error}")
    found = alerts.Alerts().read()
    if not found:
        print("Nenhuma sessão do Claude esperando você.")
    for item in found:
        print(f"  {item['title']}: {item['folder'] or '-'}  {item['text']}")
    return 0


def _hook_state(path: Path) -> str:
    from mylinux.claude import settings

    return "ligado" if settings.installed(path) else "desligado (mylinux claude install-hook)"


def _claude_status() -> int:
    from mylinux.claude import sessions, settings

    listing = sessions.Claude().sessions()
    if not sessions.claude_installed():
        print(sessions.NO_CLAUDE)
    for path in settings.settings_files():
        print(f"Gancho do MyLinux em {path.parent}: {_hook_state(path)}")
    if not listing["sessions"]:
        print("Nenhuma sessão do Claude agora.")
    for card in listing["sessions"]:
        waiting = f"  [{card['waiting']} esperando]" if card["waiting"] else ""
        print(f"  {card['state_text']:<31} {card['name'][:44]:<44} {card['folder']}{waiting}")
    return 0


def _claude(args: argparse.Namespace) -> int:
    if args.action in ("install-hook", "remove-hook"):
        return _claude_hooks(args.action == "install-hook")
    if args.action == "alerts":
        return _claude_alerts()
    if args.action == "test-light":
        return _claude_test_light()
    return _claude_status()


def _remote_serve(config, args: argparse.Namespace) -> int:
    from gi.repository import GLib

    from mylinux.remote.api import Api
    from mylinux.remote.mdns import Announcer
    from mylinux.remote.server import RemoteServer
    from mylinux.remote.watch import run_on_main

    server = RemoteServer(args.port if args.port is not None else config.port, Api(main=run_on_main))
    server.start()
    announcer = Announcer()
    if not args.no_mdns:
        announcer.start(server.port, server.fingerprint, __version__)
    print(f"ouvindo na porta {server.port}; impressão digital {server.fingerprint}", flush=True)
    try:
        GLib.MainLoop().run()
    finally:
        announcer.stop()
        server.stop()
    return 0


def _remote_status() -> int:
    from mylinux.remote import network, tls
    from mylinux.remote.config import RemoteConfig

    config = RemoteConfig.load()
    print(f"Controle remoto: {'ligado' if config.enabled else 'desligado'}, porta {config.port}")
    if config.enabled:
        print(f"Endereço: {', '.join(network.lan_addresses()) or 'sem rede local'}")
        print(f"Impressão digital: {network.short_fingerprint(tls.fingerprint())}")
    for device in config.devices:
        print(f"  pareado: {device.name} ({device.id})")
    if config.enabled and network.firewall_enabled():
        print(f"Firewall ligado; libere a porta: {network.firewall_command(config.port)}")
    return 0


def _remote(args: argparse.Namespace) -> int:
    from mylinux import service
    from mylinux.remote.config import RemoteConfig

    config = RemoteConfig.load()
    if args.action == "serve":
        return _remote_serve(config, args)
    if args.action in ("on", "off"):
        config.enabled = args.action == "on"
        config.save()
        print(service.sync())
    return _remote_status()


def _smarthome_sign_in(home) -> int:
    from mylinux.smarthome.providers import alexa_account as account
    from mylinux.smarthome.providers import alexa_sign_in as sign_in

    start = account.start_sign_in()
    try:
        got = sign_in.sign_in_window(start)
    except sign_in.NoWindow:
        print("Abra este endereço no navegador, entre na Amazon e cole aqui o endereço da página em branco do fim:")
        print(start.url)
        code = account.code_from_url(input("> "))
        got = (code, {}) if code else None
    except account.AccountError as exc:
        return _error(str(exc))
    if got is None:
        print("login cancelado")
        return 1
    try:
        home.signed_in(home.amazon.register(start, *got))
    except account.AccountError as exc:
        return _error(str(exc))
    info = home.account_summary()
    print(f"conta conectada: {info['name'] or 'sem nome'} ({info['domain']})")
    return _smarthome_list(home)


def _smarthome_list(home) -> int:
    from mylinux.smarthome.items import summary

    data = home.list(fresh=True)
    if not data["account"]["linked"]:
        print("nenhuma conexão da casa ainda: adicione uma na página Casa do MyLinux "
              "(para a Alexa, também dá com mylinux smarthome sign-in)")
        return 1
    if data["error"]:
        print(f"erro: {data['error']}", file=sys.stderr)
    for item in data["devices"]:
        print(f"{item['name']:<28} {summary(item)}")
    return 1 if data["error"] else 0


def _smarthome(args: argparse.Namespace) -> int:
    from mylinux.smarthome import shared
    from mylinux.smarthome.items import summary
    from mylinux.smarthome.providers.base import SmartHomeError

    home = shared()
    if args.action == "sign-in":
        return _smarthome_sign_in(home)
    if args.action == "sign-out":
        home.sign_out()
        print("conta da Amazon esquecida neste PC (para tirar de vez: Seus aparelhos na Amazon, \"MyLinux\")")
        return 0
    if args.action == "list":
        return _smarthome_list(home)
    if not args.name:
        return _error(f"diga o nome do aparelho (mylinux smarthome {args.action} \"luz da sala\")", 2)
    try:
        item = home.control(args.name, SMARTHOME_ACTIONS[args.action], args.value)
    except SmartHomeError as exc:
        return _error(str(exc))
    print(f"{item['name']}: {summary(item)}")
    return 0


def _phone_share(args: argparse.Namespace) -> int:
    from mylinux.phone import share
    from mylinux.phone.device import PhoneError

    if args.action == "state":
        print(json.dumps(share.state(), ensure_ascii=False))
        return 0
    try:
        if not (args.video or args.photos) or not args.network:
            raise PhoneError("share pede o vídeo (ou --photos) e --network instagram ou tiktok")
        caption = Path(args.caption_file).read_text(encoding="utf-8") if args.caption_file else args.caption
        result = share.share(args.video, args.network, caption, args.account, photos=args.photos)
    except (PhoneError, OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


def _phone(args: argparse.Namespace) -> int:
    from mylinux.phone import mirror
    from mylinux.phone.device import PhoneError

    if args.action in ("state", "share"):
        return _phone_share(args)
    if args.action == "scripts":
        from mylinux.phone import scripts_cli

        return scripts_cli.run(args)
    try:
        return mirror.launch(with_mirror=not args.no_mirror)
    except PhoneError as exc:
        _notify("Celular", str(exc))
        return _error(str(exc))


def _pages() -> str:
    from mylinux.features import FEATURES

    ids = [feature.id for feature in FEATURES]
    return f"{', '.join(ids[:-1])} ou {ids[-1]}"


def _gui(args: argparse.Namespace) -> int:
    from mylinux.app import run

    return run(getattr(args, "page", None))


def _aura(args: argparse.Namespace) -> int:
    from mylinux.aura.cli import run

    return run(args)


def _folder(args: argparse.Namespace) -> int:
    from mylinux.dock.window import run

    return run(args.id)


def _shell(args: argparse.Namespace) -> int:
    from mylinux import shell

    current = shell.state()
    if args.action == "install":
        shell.install()
        current = shell.wait_for_code()
    print(f"extensão: {shell.state_text(current)} (versão {shell.installed_version()} instalada, "
          f"{shell.packaged_version()} no app)")
    if current == shell.FAILED:
        print(f"erro: {shell.error_text()}")
    return 0


def _watch(_args: argparse.Namespace) -> int:
    from mylinux.daemon import watch

    return watch()


def _service(args: argparse.Namespace) -> int:
    from mylinux import service

    action = {"sync": service.sync, "uninstall": service.uninstall}.get(args.action)
    print(action() if action else f"serviço: {service.status_label()}")
    return 0


COMMANDS = {
    "gui": _gui,
    "theme": _theme,
    "mural": _mural,
    "aura": _aura,
    "folder": _folder,
    "shell": _shell,
    "remote": _remote,
    "routine": _routine,
    "status": _status,
    "today": _today,
    "claude": _claude,
    "phone": _phone,
    "ask": _ask,
    "voice": _voice,
    "ai": _ai,
    "alexa": _alexa,
    "smarthome": _smarthome,
    "watch": _watch,
    "service": _service,
}


def _add_theme(sub, common) -> None:
    theme = sub.add_parser("theme", parents=[common], help="cores do sistema")
    actions = theme.add_subparsers(dest="action")
    actions.add_parser("status", parents=[common], help="tema atual e onde está aplicado")
    actions.add_parser("presets", parents=[common], help="lista as paletas prontas")
    apply = actions.add_parser("apply", parents=[common], help="aplica o tema")
    apply.add_argument("--preset", help="paleta pronta (veja `presets`)")
    apply.add_argument("--accent", help="cor de destaque, ex.: '#3584e4'")
    apply.add_argument("--tone", help="cor que tinge os fundos")
    apply.add_argument("--amount", type=int, help="intensidade do tom, de 0 a 100")
    apply.add_argument("--wallpaper", action="store_true", help="tirar as cores do papel de parede (e seguir as trocas)")
    apply.add_argument("--manual", action="store_true", help="voltar às cores escolhidas à mão")
    apply.add_argument("--variant", help="estilo das cores, como auto ou tonal")
    actions.add_parser("reset", parents=[common], help="volta ao padrão do Ubuntu")


def _add_mural(sub, common) -> None:
    mural = sub.add_parser("mural", parents=[common], help="papel de parede por monitor")
    actions = mural.add_subparsers(dest="action")
    actions.add_parser("status", parents=[common], help="telas, imagens e o automático")
    set_image = actions.add_parser("set", parents=[common], help="define a imagem de uma tela")
    set_image.add_argument("connector", help="ex.: DP-1, HDMI-1")
    set_image.add_argument("image", help="caminho da imagem")
    clear = actions.add_parser("clear", parents=[common], help="remove a imagem de uma tela")
    clear.add_argument("connector")
    actions.add_parser("apply", parents=[common], help="monta e aplica agora")
    auto = actions.add_parser("auto", parents=[common], help="refazer ao mudar as telas")
    auto.add_argument("value", choices=["on", "off"])


def _add_desktop(sub, common) -> None:
    from mylinux.aura.cli import add_parser as add_aura

    gui = sub.add_parser("gui", parents=[common], help="abre a janela")
    gui.add_argument("page", nargs="?", help=f"página para abrir: {_pages()}")
    _add_theme(sub, common)
    _add_mural(sub, common)
    add_aura(sub, common)
    folder = sub.add_parser("folder", parents=[common], help="abre uma pasta da dock numa janela")
    folder.add_argument("id")
    shell = sub.add_parser("shell", parents=[common], help="extensão do MyLinux no GNOME Shell")
    shell.add_argument("action", choices=["status", "install"])
    sub.add_parser("status", parents=[common], help="serviços, computador, rede e rotina ativa")
    routine = sub.add_parser("routine", parents=[common], help="rotinas: abrem apps e sites de uma vez")
    actions = routine.add_subparsers(dest="action")
    actions.add_parser("list", parents=[common], help="lista as rotinas")
    start = actions.add_parser("start", parents=[common], help="começa uma rotina")
    start.add_argument("id", help="id ou nome da rotina (veja em list)")
    actions.add_parser("stop", parents=[common], help="volta o PC ao que era antes da rotina")


def _add_phone(sub, common) -> None:
    from mylinux.phone.scripts_cli import add_parser as add_scripts

    remote = sub.add_parser("remote", parents=[common], help="controle pelo celular (app MyLinux)")
    remote.add_argument("action", choices=["status", "on", "off", "serve"])
    remote.add_argument("--port", type=int, help="porta (serve)")
    remote.add_argument("--no-mdns", action="store_true", help="não anunciar na rede (serve, para testes)")

    phone = sub.add_parser("phone", parents=[common], help="o celular no cabo USB: Mesa, espelho, posts e roteiros")
    phone.add_argument("--no-mirror", action="store_true", help=NO_MIRROR_HELP)
    actions = phone.add_subparsers(dest="action")
    open_phone = actions.add_parser("open", parents=[common],
                                    help="liga o celular pelo cabo, abre a Mesa nele e espelha numa tela virtual "
                                    "(o padrão)")
    open_phone.add_argument("--no-mirror", action="store_true", default=argparse.SUPPRESS, help=NO_MIRROR_HELP)
    actions.add_parser("state", parents=[common], help="o que dá para compartilhar pelo cabo")
    share = actions.add_parser("share", parents=[common], help="prepara um post num app do celular")
    share.add_argument("video", nargs="?", help="o vídeo")
    share.add_argument("--network", choices=("instagram", "tiktok"), help="o app que abre no celular")
    share.add_argument("--caption", default="", help="a legenda (fica copiada no celular)")
    share.add_argument("--caption-file", help="a legenda num arquivo de texto")
    share.add_argument("--account", default="", help="a conta (o @) para conferir antes de publicar")
    share.add_argument("--photos", nargs="+", help="um carrossel (as fotos na ordem dos slides) no lugar do vídeo")
    add_scripts(actions, common)


def _add_assistant(sub, common) -> None:
    today = sub.add_parser("today", parents=[common], help="o que você tem para fazer, tirado das sessões do Claude")
    today.add_argument("action", nargs="?", default="list", choices=["list", "collect", "done", "dismiss", "reopen"])
    today.add_argument("item", nargs="?", default="", help="o id do item (done, dismiss, reopen)")
    today.add_argument("--json", action="store_true", help="o resumo inteiro em JSON")

    claude = sub.add_parser("claude", parents=[common], help="sessões do Claude e o gancho que entrega as respostas")
    claude.add_argument("action", nargs="?", default="status",
                        choices=["status", "install-hook", "remove-hook", "alerts", "test-light"])

    ask = sub.add_parser("ask", parents=[common], help="pede ao PC para abrir um site ou app (\"abra o YouTube\")")
    ask.add_argument("text", nargs="+", help="o pedido, como no celular")

    voice = sub.add_parser("voice", parents=[common], help="escuta do microfone do PC para o Pedir ao PC")
    voice.add_argument("action", nargs="?", default="status",
                       choices=["status", "on", "off", "prepare", "name", "model"])
    voice.add_argument("rest", nargs="*", help="name: o nome da chamada; model: turbo ou small")

    ai = sub.add_parser("ai", parents=[common], help="a IA do PC (Ollama) que entende o Pedir ao PC (\"muta o PC\")")
    ai.add_argument("action", nargs="?", default="status", choices=["status", "on", "off", "model", "search", "parse"])
    ai.add_argument("rest", nargs="*", help="model: NOME; search: on|off; parse: o pedido (mostra os passos sem fazer "
                    "nada)")


def _add_home(sub, common) -> None:
    alexa = sub.add_parser("alexa", parents=[common], help="o PC como aparelho da Alexa (\"Alexa, desliga o som do PC\")")
    alexa.add_argument("action", nargs="?", default="status",
                       choices=["status", "on", "off", "prepare", "forget", "commands", "add", "remove"])
    alexa.add_argument("rest", nargs="*", help=f"add: TIPO NOME [ALVO] ({ALEXA_TYPES}); remove: NOME")

    smarthome = sub.add_parser("smarthome", parents=[common],
                               help="lâmpadas e tomadas da casa (\"smarthome on 'luz da sala'\")")
    smarthome.add_argument("action", nargs="?", default="list",
                           choices=["list", "sign-in", "sign-out", *SMARTHOME_ACTIONS])
    smarthome.add_argument("name", nargs="?", help="nome do aparelho (um pedaço basta)")
    smarthome.add_argument("value", nargs="?", help="brightness 1-100; color red, blue...; white warm_white...")


def _add_background(sub, common) -> None:
    sub.add_parser("watch", parents=[common], help="observa em primeiro plano (o serviço roda isto)")
    service = sub.add_parser("service", parents=[common], help="serviço em segundo plano")
    service.add_argument("action", choices=["sync", "uninstall", "status"])


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mylinux", description="Central de personalização do GNOME.")
    parser.add_argument("--version", action="version", version=f"mylinux {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="mostra detalhes")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-v", "--verbose", action="store_true", default=argparse.SUPPRESS, help="mostra detalhes")

    sub = parser.add_subparsers(dest="command")
    for add in (_add_desktop, _add_phone, _add_assistant, _add_home, _add_background):
        add(sub, common)
    return parser


def _log_window_to_file() -> None:
    from logging.handlers import RotatingFileHandler

    from mylinux.paths import CACHE_DIR

    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(CACHE_DIR / WINDOW_LOG, maxBytes=WINDOW_LOG_BYTES, backupCount=1,
                                      encoding="utf-8")
    except OSError:
        return
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
    logging.getLogger().addHandler(handler)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    verbose = getattr(args, "verbose", False)
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(levelname)s: %(message)s")

    command = args.command or "gui"
    if command == "gui":
        _log_window_to_file()
    handler = COMMANDS.get(command)
    if handler is None:
        parser.print_help()
        return 1
    try:
        return handler(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"erro: {exc}", file=sys.stderr)
        if verbose:
            raise
        return 1
