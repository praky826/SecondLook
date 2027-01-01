"""The first-use notice: who gets the mail text."""
from __future__ import annotations

from collections.abc import Callable

from ..contracts import Button, Rect, Screen, Text, View


class ConsentScreen(Screen):
    def __init__(self, provider_label: str, on_ok: Callable[[], None],
                 on_no: Callable[[], None]) -> None:
        self.provider_label = provider_label
        self.on_ok = on_ok
        self.on_no = on_no

    def view(self, w: int, h: int) -> View:
        def box(x: float, y: float, bw: float, bh: float) -> Rect:
            return Rect(w * x, h * y, w * bw, h * bh)

        return View(
            buttons=(Button("ok", "OK", box(0.1, 0.62, 0.35, 0.22), "primary"),
                     Button("no", "No, write my own", box(0.55, 0.62, 0.35, 0.22))),
            texts=(Text("AI replies", box(0.05, 0.08, 0.9, 0.12), 56),
                   Text("To suggest replies, the text of the open mail is sent to",
                        box(0.05, 0.24, 0.9, 0.08), 36),
                   Text(self.provider_label, box(0.05, 0.33, 0.9, 0.09), 40),
                   Text("You can switch AI replies off in Settings.",
                        box(0.05, 0.47, 0.9, 0.07), 28, soft=True)))

    def on_select(self, button_id: str) -> None:
        if button_id == "ok":
            self.on_ok()
        elif button_id == "no":
            self.on_no()
