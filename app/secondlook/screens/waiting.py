"""Shown while the AI writes: the user can still leave."""
from __future__ import annotations

from collections.abc import Callable

from ..contracts import Button, Rect, Screen, Text, View


class WaitingScreen(Screen):
    def __init__(self, message: str, on_own: Callable[[], None],
                 on_back: Callable[[], None]) -> None:
        self.message = message
        self.on_own = on_own
        self.on_back = on_back

    def view(self, w: int, h: int) -> View:
        def box(x: float, y: float, bw: float, bh: float) -> Rect:
            return Rect(w * x, h * y, w * bw, h * bh)

        return View(
            buttons=(Button("own", "Write my own", box(0.1, 0.62, 0.35, 0.22)),
                     Button("back", "Back", box(0.55, 0.62, 0.35, 0.22))),
            texts=(Text(self.message, box(0.05, 0.25, 0.9, 0.15), 48),))

    def on_select(self, button_id: str) -> None:
        if button_id == "own":
            self.on_own()
        elif button_id == "back":
            self.on_back()
