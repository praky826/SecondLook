"""The six buttons on the right edge, drawn for 1920x1080 and scaled by height."""
from __future__ import annotations

from ..contracts import Button, Rect

UP, DOWN, BACK = "side.up", "side.down", "side.back"
RIGHT, PAUSE, SETTINGS = "side.rightclick", "side.pause", "side.settings"

_WIDTH, _TOP, _HEIGHT, _PADDING, _GAP = 128, 150, 800, 12, 12


def panel(w: int, h: int) -> Rect:
    """The strip the side bar covers."""
    s = h / 1080
    return Rect(w - _WIDTH * s, _TOP * s, _WIDTH * s, _HEIGHT * s)


def buttons(w: int, h: int, paused: bool = False, scroll: int = 0,
            right_click: bool = False) -> tuple[Button, ...]:
    """scroll: +1 scrolling up, -1 scrolling down, 0 not in scroll mode."""
    s = h / 1080
    area = panel(w, h)
    rows = ((UP, "Scroll up", scroll > 0), (DOWN, "Scroll down", scroll < 0),
            (BACK, "Back", False), (RIGHT, "Right click", right_click),
            (PAUSE, "Resume" if paused else "Pause", paused),
            (SETTINGS, "Settings", False))
    each = (_HEIGHT - 2 * _PADDING - (len(rows) - 1) * _GAP) / len(rows)
    return tuple(
        Button(id, label, Rect(area.x + _PADDING * s,
                               area.y + (_PADDING + i * (each + _GAP)) * s,
                               (_WIDTH - 2 * _PADDING) * s, each * s),
               kind="side", on=on)
        for i, (id, label, on) in enumerate(rows))
