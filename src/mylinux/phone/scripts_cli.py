from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mylinux.phone import script_runner, scripts
from mylinux.phone.device import PhoneError
from mylinux.phone.scripts import Script

EMPTY = ("Nenhum roteiro ainda. Crie um na janela do MyLinux (Acesso › Celular › Roteiros do celular) ou importe um "
         "JSON com: mylinux phone scripts import <arquivo>")
DESCRIPTION = ("Roteiros do celular: passos que o PC faz no celular do cabo USB, pelas Mãos do MyLinux. Eles ficam "
               "em ~/.config/mylinux/phone/scripts.json.")
STEP_FORMAT = ("Passos no JSON: open_app (package), tap (text, description ou resource_id; index opcional), "
               "type_text (text), wait (seconds, até 60), wait_for (text; timeout até 60), "
               "swipe (direction: up, down, left ou right), back, home.")


def add_parser(actions, common: argparse.ArgumentParser) -> None:
    parser = actions.add_parser("scripts", parents=[common],
                                help="roteiros do celular: passos que o PC faz no celular do cabo USB",
                                description=DESCRIPTION, epilog=STEP_FORMAT)
    commands = parser.add_subparsers(dest="script_action")
    commands.add_parser("list", parents=[common], help="lista os roteiros (o padrão)")
    show = commands.add_parser("show", parents=[common], help="mostra os passos de um roteiro")
    show.add_argument("id", help="o id do roteiro (veja em list)")
    run = commands.add_parser("run", parents=[common], help="roda um roteiro no celular do cabo USB")
    run.add_argument("id", help="o id do roteiro (veja em list)")
    delete = commands.add_parser("delete", parents=[common], help="apaga um roteiro")
    delete.add_argument("id", help="o id do roteiro (veja em list)")
    load = commands.add_parser("import", parents=[common], help="acrescenta um roteiro de um arquivo JSON")
    load.add_argument("file", type=Path, help="o arquivo JSON com name e steps")
    export = commands.add_parser("export", parents=[common], help="grava um roteiro num arquivo JSON")
    export.add_argument("id", help="o id do roteiro (veja em list)")
    export.add_argument("file", type=Path, help="o arquivo JSON que vai ser gravado")


def _fail(message: str) -> int:
    print(f"erro: {message}", file=sys.stderr)
    return 1


def _missing(key: str, known: list[Script]) -> int:
    ids = ", ".join(script.id for script in known) or "nenhum ainda"
    return _fail(f"o roteiro {key!r} não existe. Roteiros: {ids}")


def _list(_args: argparse.Namespace) -> int:
    known = scripts.load()
    if not known:
        print(EMPTY)
    for script in known:
        print(f"{script.id:<24} {script.name} — {scripts.steps_text(len(script.steps))}")
    return 0


def _show(args: argparse.Namespace) -> int:
    known = scripts.load()
    script = scripts.find(known, args.id)
    if script is None:
        return _missing(args.id, known)
    print(f"{script.name} ({script.id}) — {scripts.steps_text(len(script.steps))}")
    for number, step in enumerate(script.steps, 1):
        print(f"{number:>3}. {scripts.summary(step)}")
    return 0


def _progress(number: int, total: int, step: dict) -> None:
    print(f"{number}/{total} {scripts.summary(step)}", flush=True)


def _run(args: argparse.Namespace) -> int:
    known = scripts.load()
    script = scripts.find(known, args.id)
    if script is None:
        return _missing(args.id, known)
    try:
        outcome = script_runner.Runner(on_step=_progress).run(script)
    except PhoneError as exc:
        return _fail(str(exc))
    if not outcome.ok:
        return _fail(outcome.message(script.name))
    print(outcome.message(script.name))
    return 0


def _delete(args: argparse.Namespace) -> int:
    removed = scripts.delete(args.id)
    if removed is None:
        return _missing(args.id, scripts.load())
    print(f"apagado: {removed.name}")
    return 0


def _import(args: argparse.Namespace) -> int:
    try:
        script = scripts.import_file(args.file)
    except PhoneError as exc:
        return _fail(str(exc))
    print(f"importado: {script.name} (id {script.id}, {scripts.steps_text(len(script.steps))})")
    return 0


def _export(args: argparse.Namespace) -> int:
    try:
        script = scripts.export_file(args.id, args.file)
    except PhoneError as exc:
        return _fail(str(exc))
    print(f"exportado: {script.name} em {args.file}")
    return 0


COMMANDS = {"list": _list, "show": _show, "run": _run, "delete": _delete, "import": _import, "export": _export}


def run(args: argparse.Namespace) -> int:
    return COMMANDS[getattr(args, "script_action", None) or "list"](args)
