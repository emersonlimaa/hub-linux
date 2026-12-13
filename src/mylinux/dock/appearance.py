from __future__ import annotations

DOCK_SCHEMA = "org.gnome.shell.extensions.dash-to-dock"
FIXED_BACKGROUND = "FIXED"

ALWAYS_VISIBLE = 0
HIDES_FOR_WINDOWS = 1
HIDDEN = 2

VISIBILITY = (
    (True, False, False),
    (False, True, True),
    (False, True, False),
)

VISIBILITY_LABELS = (
    "Sempre visível",
    "Some quando uma janela encosta",
    "Fica escondida até o mouse ir na borda",
)


def visibility_index(fixed: bool, autohide: bool, intellihide: bool) -> int:
    if fixed:
        return ALWAYS_VISIBLE
    return next(
        (i for i, (_fixed, hide, smart) in enumerate(VISIBILITY) if (hide, smart) == (autohide, intellihide)),
        HIDES_FOR_WINDOWS,
    )


def read_visibility(dock) -> int:
    return visibility_index(dock.get_boolean("dock-fixed"), dock.get_boolean("autohide"), dock.get_boolean("intellihide"))


def write_visibility(dock, index: int) -> None:
    fixed, autohide, intellihide = VISIBILITY[index]
    dock.set_boolean("dock-fixed", fixed)
    dock.set_boolean("autohide", autohide)
    dock.set_boolean("intellihide", intellihide)
