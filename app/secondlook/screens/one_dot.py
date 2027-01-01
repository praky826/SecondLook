"""One box in the middle: look at it and long blink to correct the aim.

A blink on it calls on_done or on_fail; a widen just closes it. In all three
cases the screen closes itself first.
"""
from __future__ import annotations

from typing import Callable

from ..contracts import Blink, Button, Ctx, Rect, Screen, Text, View
from .layout import Layout


class OneDot(Screen):
    def __init__(self, on_done: Callable[[], None], on_fail: Callable[[], None]) -> None:
        self.on_done = on_done
        self.on_fail = on_fail
        self.ctx: Ctx | None = None
        self.closed = False

    def on_open(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self.closed = False

    def _box(self, lay: Layout) -> Rect:
        return lay.centred(450, 180, 180)     # its centre is the screen's centre

    def _fix(self, began: float) -> None:
        if self.closed:
            return
        centre = self._box(Layout(*self.ctx.desktop.size())).centre
        ok = self.ctx.source.fix_offset(centre, began)
        self._close()
        (self.on_done if ok else self.on_fail)()

    def _close(self) -> None:
        self.closed = True
        self.ctx.close(self)

    def on_blink(self, blink: Blink) -> bool:
        self._fix(blink.began)
        return True

    def on_select(self, button_id: str) -> None:
        # Reached only if the blink came as a selection; estimate when it began.
        if button_id == "dot":
            self._fix(self.ctx.now() - self.ctx.settings.blink_seconds)

    def on_widen(self, button_id: str | None) -> bool:
        if not self.closed:
            self._close()
        return True

    def view(self, w: int, h: int) -> View:
        lay = Layout(w, h)
        return View(
            buttons=(Button("dot", "\u25cf", self._box(lay), "primary"),),
            texts=(Text("Look at this box and long blink.",
                        lay.centred(360, 900, 64), lay.font(36)),
                   Text("Widen your eyes to close.",
                        lay.centred(660, 900, 48), lay.font(28), soft=True)),
            full=False)
