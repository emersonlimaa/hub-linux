from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from mylinux import shell
from mylinux.claude import reader, sessions, transcript
from mylinux.design import data
from mylinux.downloads import base as downloads
from mylinux.downloads import config as downloads_config
from mylinux.downloads.qbittorrent import QBittorrent
from mylinux.downloads.transmission import Transmission
from mylinux.home import format as home_format
from mylinux.home import readings
from mylinux.looks import catalog
from mylinux.looks.wallpaper import render
from mylinux.monitor.resources.core import sysinfo
from mylinux.mural import layout
from mylinux.remote.servers import snapshot_of
from mylinux.servers import online, peer, ssh_check
from mylinux.servers.health import ON, Container, ServerStatus, Usage
from mylinux.servers.registry import HttpServer, MyLinuxServer, Registry, SshServer
from mylinux.smarthome import registry, store
from mylinux.smarthome.providers import KINDS, load_kind
from mylinux.smarthome.providers.base import AIR_CONDITIONER, LIGHT, PLUG, Device, Mode, State
from mylinux.today import availability, watch
from mylinux.today import store as today_store
from mylinux.today.settings import TodaySettings
from mylinux.today.summary import start_of_day

MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * HOUR
GB = 1000 ** 3
MORNING_HOUR = 10
COVER_SIZE = 320
WALLPAPER_SIZE = (1600, 900)
WALLPAPER_COUNT = 9
PICTURES = "Imagens"
WALLPAPER_FOLDER = "Papéis de parede"
PROJECT_ROOT = "/projetos/site"
CONNECTIONS = (("hue", "Philips Hue"), ("home_assistant", "Home Assistant"), ("tuya", "Cafeteira"))


def seed(home: Path, now: float) -> None:
    config = home / ".config"
    config.mkdir(parents=True, exist_ok=True)
    (config / "user-dirs.dirs").write_text(f'XDG_PICTURES_DIR="$HOME/{PICTURES}"\n', encoding="utf-8")
    shell.install_files()
    seed_wallpapers(home / PICTURES / WALLPAPER_FOLDER, now)
    Registry().save(demo_servers())
    downloads_config.save([
        QBittorrent("qbittorrent-pc", {"name": "qBittorrent", "url": "http://localhost:8080"}),
        Transmission("transmission-nas", {"name": "Transmission do nas", "url": "http://nas.local:9091"}),
    ])
    TodaySettings(folders=["~/Projetos"]).save()
    watch.write_cache(today_summary(now))
    store.write(store.providers_path(), [{"kind": kind, "config": {"id": kind, "name": name}}
                                         for kind, name in CONNECTIONS])


def patch(home: Path, now: float) -> None:
    greeting = home_format.greeting
    cover = str(music_cover(home))
    scenes = demo_scenes(now)
    servers = data.servers_from(snapshot_of(demo_servers(), demo_statuses()))
    claude = DemoClaude(now)

    shell.state = lambda: shell.ACTIVE
    home_format.greeting = lambda hour=None: greeting(MORNING_HOUR)
    sysinfo.CpuMonitor = DemoCpu
    sysinfo.cpu_temperature = lambda: 52.0
    sysinfo.memory = lambda: sysinfo.Memory(total=32 * GB, available=20_500_000_000)
    sysinfo.root_disk = lambda: sysinfo.Disk("/dev/nvme0n1p2", "/", "ext4", 512 * GB, 201 * GB, 311 * GB,
                                             rotational=False)
    readings.gpu = lambda: readings.Gpu("GPU", 0.12, 1_900_000_000, 8 * GB, 47.0)
    readings.uptime = lambda text=None: 5 * HOUR + 12 * MINUTE
    data.read_music = lambda: data.Music("Manhã de domingo", "Quarteto Aurora", "Rhythmbox", True, cover)
    data.read_volume = lambda: (0.55, False)
    data.read_scenes = lambda: scenes
    data.read_servers = lambda: servers
    online.check_all = check_servers
    layout.read_monitors = demo_monitors
    QBittorrent.transfers = demo_transfers
    Transmission.transfers = demo_transfers
    registry._shared = registry.SmartHome(kinds=demo_kinds())
    sessions.Claude = lambda *_args, **_kwargs: claude
    sessions._shared = claude
    availability.checker = availability.Checker(check=lambda _url: "")


def seed_wallpapers(folder: Path, now: float) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for index, look in enumerate(catalog.BUILTIN[:WALLPAPER_COUNT]):
        target = folder / f"{look.id}.jpg"
        render(look, WALLPAPER_SIZE).save(target, quality=88)
        stamp = now - index * MINUTE
        os.utime(target, (stamp, stamp))


def music_cover(home: Path) -> Path:
    target = home / ".cache" / "docs-cover.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    render(catalog.find("cotton-candy"), (COVER_SIZE, COVER_SIZE)).save(target)
    return target


class DemoCpu:
    cores = 8
    threads = 16
    model = "Processador"

    def sample(self) -> sysinfo.CpuSample:
        return sysinfo.CpuSample(total=0.18, per_core=[0.18] * self.threads, freq_mhz=3600.0)


def demo_scenes(now: float) -> list[data.Scene]:
    return [
        data.Scene("work", "Trabalho", "Editor, terminal e o calendário", active=True, since=int(now - 2 * HOUR)),
        data.Scene("gamer", "Modo gamer", "Steam e Discord, sem notificações"),
        data.Scene("movies", "Cinema", "Player de vídeo em tela cheia, luzes baixas"),
        data.Scene("study", "Estudo", "Leitor de PDF e dois sites"),
    ]


def demo_monitors() -> list[layout.Monitor]:
    return [layout.Monitor("DP-1", 0, 0, 2560, 1440, 1.0, 0, True),
            layout.Monitor("HDMI-1", 2560, 0, 1920, 1080, 1.0, 0, False)]


def demo_servers() -> list:
    return [
        MyLinuxServer("pc-office", "escritorio", "escritorio.local"),
        MyLinuxServer("pc-laptop", "notebook", "notebook.local"),
        SshServer("ssh-nas", "nas", "nas.local", user="admin"),
        SshServer("ssh-pi", "raspberry", "raspberrypi.local", user="pi"),
        HttpServer("web-home", "Home Assistant", "http://homeassistant.local:8123"),
        HttpServer("web-cloud", "Nextcloud", "https://cloud.example.org"),
    ]


def _pc(uptime: int, cpu: int, memory: Usage, disk: Usage) -> ServerStatus:
    return ServerStatus(ON, peer.status_text(uptime, cpu, memory), cpu=cpu, memory=memory, disk=disk, uptime=uptime,
                        actions=peer.ACTIONS)


def _ssh(uptime: int, load: float, memory: Usage, disk: Usage, containers: tuple[Container, ...] = ()) -> ServerStatus:
    return ServerStatus(ON, ssh_check.status_text(uptime, load, containers), memory=memory, disk=disk, uptime=uptime,
                        load=load, containers=containers)


def _site(milliseconds: int) -> ServerStatus:
    return ServerStatus(ON, f"Respondeu em {milliseconds} ms", response_ms=milliseconds, http_status=200)


def demo_statuses() -> dict[str, ServerStatus]:
    containers = (
        Container("home-assistant", "ghcr.io/home-assistant/home-assistant:stable", "Up 6 days"),
        Container("syncthing", "syncthing/syncthing:latest", "Up 6 days"),
        Container("pihole", "pihole/pihole:latest", "Up 6 days"),
    )
    return {
        "pc-office": _pc(3 * HOUR, 9, Usage(5_100_000_000, 16_400_000_000), Usage(310 * GB, 982 * GB)),
        "pc-laptop": _pc(40 * MINUTE, 21, Usage(3_900_000_000, 8_200_000_000), Usage(120 * GB, 476 * GB)),
        "ssh-nas": _ssh(6 * DAY, 0.31, Usage(3_200_000_000, 8_000_000_000), Usage(1_200 * GB, 3_900 * GB),
                        containers),
        "ssh-pi": _ssh(21 * DAY, 0.08, Usage(610_000_000, 4_000_000_000), Usage(9 * GB, 32 * GB)),
        "web-home": _site(38),
        "web-cloud": _site(112),
    }


def check_servers(servers: list) -> dict[str, ServerStatus]:
    statuses = demo_statuses()
    return {server.id: statuses[server.id] for server in servers if server.id in statuses}


def demo_transfers(connector) -> list[downloads.Download]:
    def item(native_id: str, title: str, state: str, total: int, fraction: float,
             speed: float | None = None) -> downloads.Download:
        download = connector.download(native_id, title, state)
        download.total, download.fraction, download.downloaded = total, fraction, round(total * fraction)
        if speed:
            download.speed, download.eta = speed, round(total * (1 - fraction) / speed)
        return download

    if connector.kind == QBittorrent.kind:
        return [
            item("1", "Ubuntu 26.04 Desktop (amd64)", downloads.RUNNING, 6_200_000_000, 0.42, 4_100_000),
            item("2", "Debian 13 netinst", downloads.PAUSED, 700_000_000, 0.17),
            item("3", "Fedora Workstation 43 Live", downloads.COMPLETED, 2_400_000_000, 1.0),
        ]
    return [
        item("4", "Big Buck Bunny (1080p)", downloads.RUNNING, 885_000_000, 0.8, 1_200_000),
        item("5", "Sintel (4K)", downloads.QUEUED, 4_300_000_000, 0.0),
        item("6", "Elephants Dream", downloads.COMPLETED, 680_000_000, 1.0),
    ]


def _moment(now: float, minutes_ago: int, today: bool = True) -> int:
    midnight = start_of_day(now)
    if today:
        return round(max(now - minutes_ago * MINUTE, midnight + MINUTE))
    return round(midnight - 5 * HOUR - minutes_ago * MINUTE)


def _task(now: float, item_id: str, project: str, text: str, minutes_ago: int, kind: str = today_store.TASK,
          today: bool = True, command: str = "") -> dict:
    return {"id": item_id, "project": project, "text": text, "command": command, "session": "",
            "created": _moment(now, minutes_ago, today), "today": today, "type": kind}


def today_summary(now: float) -> dict:
    items = [
        _task(now, "t1", "site", "Escolher o destaque da página de preços", 12, today_store.REPLY),
        _task(now, "t2", "relatorios", "Abrir o pull request do filtro de datas", 35, command="gh pr create --fill"),
        _task(now, "t3", "api", "Rodar as migrações no servidor de testes", 80, command="make migrate ENV=testes"),
        _task(now, "t4", "site", "Publicar a versão nova do site", 140),
        _task(now, "t5", "docs", "Revisar o guia de instalação", 60, today=False),
        _task(now, "t6", "docs", "Receber a revisão do texto da página inicial", 90, today_store.AWAITING,
              today=False),
        _task(now, "t7", "app", "Testar o login no celular", 30, today=False),
    ]
    return {
        "todo": items,
        "unpushed": [{"project": "api", "commits": 2}],
        "closedToday": [{"id": "t0", "project": "docs", "text": "Corrigir os links quebrados do guia",
                         "state": today_store.DONE, "time": _moment(now, 50)}],
        "doneToday": [
            {"session": "d1", "project": "relatorios", "done": "Filtro de datas no relatório mensal",
             "time": _moment(now, 45)},
            {"session": "d2", "project": "site", "done": "Formulário novo na página de contato",
             "time": _moment(now, 150)},
        ],
        "total": len(items),
        "updated": round(now - 2 * MINUTE, 1),
    }


@dataclass(frozen=True)
class DemoDevice:
    device: Device
    state: State


def demo_devices() -> list[DemoDevice]:
    modes = [
        Mode("AC.ACMode", "Modo", [("cool", "Frio"), ("dry", "Seco"), ("fan", "Ventilar")]),
        Mode("AC.FanMode", "Ventilação", [("auto", "Automática"), ("low", "Baixa"), ("high", "Alta")]),
    ]
    return [
        DemoDevice(Device("hue-living", "Luz da sala", LIGHT, "hue", brightness=True, color=True, white=True,
                          manufacturer="Signify"), State(on=True, brightness=70, color="#fb8c00")),
        DemoDevice(Device("hue-bedroom", "Luz do quarto", LIGHT, "hue", brightness=True, white=True,
                          manufacturer="Signify"), State(on=True, brightness=40, white=2700)),
        DemoDevice(Device("hue-strip", "Fita de LED", LIGHT, "hue", brightness=True, color=True,
                          manufacturer="Signify"), State(on=False, brightness=60, color="#8e24aa")),
        DemoDevice(Device("tuya-plug", "Cafeteira", PLUG, "tuya", manufacturer="Tuya"), State(on=True)),
        DemoDevice(Device("ha-climate", "Ar-condicionado", AIR_CONDITIONER, "home_assistant", temperature=True,
                          modes=modes, temperature_range=(16, 30)),
                   State(on=True, target=23.0, temperature=26.5, modes={"AC.ACMode": "cool", "AC.FanMode": "auto"})),
    ]


class DemoProvider:
    kind = ""
    title = ""
    fields = ()

    def __init__(self, provider_id: str, name: str) -> None:
        self.id = provider_id
        self.name = name

    @classmethod
    def create(cls, provider_id: str, values: dict) -> DemoProvider:
        return cls(provider_id, values.get("name") or cls.title)

    @classmethod
    def from_config(cls, config: dict) -> DemoProvider:
        return cls(str(config["id"]), str(config.get("name") or cls.title))

    def to_config(self) -> dict:
        return {"id": self.id, "name": self.name}

    def devices(self, fresh: bool = False) -> list[Device]:
        return [demo.device for demo in demo_devices() if demo.device.provider == self.id]

    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]:
        wanted = {device.id for device in devices}
        return {demo.device.id: demo.state for demo in demo_devices() if demo.device.id in wanted}

    def control(self, device: Device, action: str, value: object = None) -> None:
        return None


def demo_kinds() -> dict:
    kinds: dict = dict(KINDS)
    for kind, _name in CONNECTIONS:
        real = load_kind(KINDS[kind])
        if real is not None:
            kinds[kind] = type(f"Demo{real.__name__}", (DemoProvider,),
                               {"kind": kind, "title": real.title, "fields": real.fields})
    return kinds


def _step(name: str, arguments: dict) -> str:
    return transcript.step_label(name, arguments, PROJECT_ROOT)


class DemoClaude:
    WAITING = "1b6f2a10-3c4d-4e5f-8a9b-0c1d2e3f4a5b"

    def __init__(self, now: float) -> None:
        self.now = now

    def _iso(self, minutes_ago: int) -> str:
        return datetime.fromtimestamp(self.now - minutes_ago * MINUTE).astimezone().isoformat(timespec="seconds")

    def _card(self, session_id: str, name: str, folder: str, kind: str, state: str, minutes_ago: int,
              summary: str) -> dict:
        return {"id": session_id, "name": name, "folder": folder, "type": kind, "state": state,
                "state_text": sessions.STATE_TEXT[state], "activity": self._iso(minutes_ago), "summary": summary,
                "waiting": 0}

    def _cards(self) -> list[dict]:
        return [
            self._card(self.WAITING, "Página de preços", "site", reader.WINDOW, reader.STOPPED, 4,
                       "Claude: Montei a página com os três planos. Qual destaque prefere?"),
            self._card("2c7a3b21-4d5e-4f60-9b0c-1d2e3f4a5b6c", "Filtro de datas no relatório", "relatorios",
                       reader.WINDOW, reader.WORKING, 0, "Rodando os testes do relatório mensal"),
            self._card("3d8b4c32-5e6f-4071-8c1d-2e3f4a5b6c7d", "Atualizar as dependências", "api", reader.RUN,
                       reader.RUNNING, 1, "Atualizando as bibliotecas e rodando os testes"),
            self._card("4e9c5d43-6f70-4182-9d2e-3f4a5b6c7d8e", "Gerar o changelog", "docs", reader.RUN,
                       reader.FINISHED, 95, "Claude: O CHANGELOG.md ganhou as mudanças da semana."),
        ]

    def _items(self) -> list[dict]:
        said = [
            (transcript.YOU, "Monte a página de preços com os três planos lado a lado, no estilo do resto do site.",
             26),
            (transcript.STEP, _step("Read", {"file_path": f"{PROJECT_ROOT}/src/pages/precos.html"}), 25),
            (transcript.STEP, _step("Read", {"file_path": f"{PROJECT_ROOT}/src/styles/cards.css"}), 25),
            (transcript.STEP, _step("Edit", {"file_path": f"{PROJECT_ROOT}/src/pages/precos.html"}), 18),
            (transcript.STEP, _step("Bash", {"command": "npm run build"}), 9),
            (transcript.CLAUDE, "Montei a página com os três planos e o build passou. Fiz duas versões do destaque: "
                                "o plano do meio maior, ou os três iguais com uma faixa \"Mais escolhido\". "
                                "Qual prefere?", 4),
        ]
        return [{"n": index + 1, "type": kind, "text": text, "time": self._iso(minutes)}
                for index, (kind, text, minutes) in enumerate(said)]

    def sessions(self) -> dict:
        return {"sessions": self._cards(), "hook": True, "alert": None}

    def detail(self, session_id: str, since: int | None = None, generation: str | None = None, wait: float = 0,
               version: str = "") -> dict:
        card = next(card for card in self._cards() if card["id"] == session_id)
        session = SimpleNamespace(state=card["state"], kind=card["type"])
        note = sessions.delivery_note(session, hook=True, pokeable=card["type"] == reader.WINDOW)
        return {"session": card, "items": [] if since else self._items(), "generation": "demo",
                "partial": bool(since), "messages": [], "delivery": note, "hook": True, "version": "demo"}

    def reply(self, session_id: str, text: str, source: str, follow: bool = False) -> dict:
        return {"message": "Mandada: entra no próximo passo do Claude", "messages": []}
