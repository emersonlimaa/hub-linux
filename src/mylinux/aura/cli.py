from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mylinux.aura.library import Item


def add_parser(sub, common: argparse.ArgumentParser) -> None:
    parser = sub.add_parser("aura", parents=[common], help="papel de parede vivo (Papéis de parede › Vivo)")
    actions = parser.add_subparsers(dest="action")
    actions.add_parser("list", parents=[common], help="os fundos que dá para usar")
    use = actions.add_parser("use", parents=[common], help="põe um fundo no ar (id ou nome)")
    use.add_argument("background")
    actions.add_parser("stop", parents=[common], help="volta ao papel de parede comum")
    actions.add_parser("state", parents=[common], help="o que o motor está mostrando")
    actions.add_parser("prepare", parents=[common],
                       help="prepara as fotos em 3D (baixa o PyTorch e o modelo de profundidade, alguns GB)")
    photo = actions.add_parser("photo3d", parents=[common], help="transforma uma foto em fundo 3D")
    photo.add_argument("file", type=Path)
    photo.add_argument("--name")
    photo.add_argument("--use", action="store_true", help="já põe no ar")
    video = actions.add_parser("video", parents=[common], help="adiciona um vídeo à lista (pelo caminho, sem copiar)")
    video.add_argument("file", type=Path)
    video.add_argument("--use", action="store_true", help="já põe no ar")
    actions.add_parser("listen", parents=[common], help="(para o motor) níveis do som do PC, uma linha por quadro")


def _fail(message: str) -> int:
    print(f"erro: {message}", file=sys.stderr)
    return 1


def _apply_if_asked(args: argparse.Namespace, item: Item) -> None:
    from mylinux.aura import active

    if args.use:
        active.apply(item)


def _list(_args: argparse.Namespace) -> int:
    from mylinux.aura import active, library

    current = (active.current() or {}).get("id")
    for item in library.all_items():
        mark = "*" if item.id == current else " "
        extra = " (música)" if item.music else ""
        print(f"{mark} {item.id:28} {item.type:7} {item.name}{extra}")
    return 0


def _use(args: argparse.Namespace) -> int:
    from mylinux.aura import active, library

    item = library.find(args.background)
    if item is None:
        return _fail(f"nenhum fundo chamado \"{args.background}\" (veja mylinux aura list)")
    active.apply(item)
    print(f"no ar: {item.name}")
    return 0


def _stop(_args: argparse.Namespace) -> int:
    from mylinux.aura import active

    active.stop()
    print("fundo vivo desligado")
    return 0


def _state(_args: argparse.Namespace) -> int:
    from mylinux.aura import active

    print(active.state().describe())
    return 0


def _prepare(_args: argparse.Namespace) -> int:
    from mylinux.aura import photo3d

    return 0 if photo3d.prepare() else 1


def _photo3d(args: argparse.Namespace) -> int:
    from mylinux.aura.photo3d import Photo3DError, generate

    try:
        item = generate(args.file, args.name)
    except Photo3DError as e:
        return _fail(str(e))
    print(f"pronta: {item.name} ({item.id})")
    _apply_if_asked(args, item)
    return 0


def _video(args: argparse.Namespace) -> int:
    from mylinux.aura import library

    try:
        item = library.add_video(args.file)
    except (OSError, ValueError) as e:
        return _fail(str(e))
    library.video_thumbnail(item)
    print(f"na lista: {item.name} ({item.id})")
    _apply_if_asked(args, item)
    return 0


def _listen(_args: argparse.Namespace) -> int:
    from mylinux.aura.audio import run as listen

    return listen()


def _open_page(_args: argparse.Namespace) -> int:
    from mylinux.app import run as open_app

    return open_app("aura")


ACTIONS = {
    None: _open_page,
    "list": _list,
    "use": _use,
    "stop": _stop,
    "state": _state,
    "prepare": _prepare,
    "photo3d": _photo3d,
    "video": _video,
    "listen": _listen,
}


def run(args: argparse.Namespace) -> int:
    handler = ACTIONS.get(getattr(args, "action", None))
    return handler(args) if handler else 1
