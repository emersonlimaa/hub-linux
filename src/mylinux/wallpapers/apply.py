from __future__ import annotations

from pathlib import Path


def set_everywhere(path: Path | str) -> None:
    from mylinux.mural.apply import render_and_apply
    from mylinux.mural.config import Config as MuralConfig
    from mylinux.mural.layout import read_monitors

    monitors = read_monitors()
    config = MuralConfig.load()
    config.wallpapers = {m.connector: str(path) for m in monitors}
    config.save()
    render_and_apply(config, monitors)
