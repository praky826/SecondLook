"""The chosen reply, before it goes into Gmail: Back, Edit or Done. No Send."""
from __future__ import annotations

from collections.abc import Callable

from ..contracts import Button, Rect, Screen, Text, View


class DraftScreen(Screen):
    def __init__(self, draft: str, on_edit: Callable[[], None],
                 on_done: Callable[[], None],
                 on_back: Callable[[], None]) -> None:
        self.draft = draft
        self.on_edit = on_edit
        self.on_done = on_done
        self.on_back = on_back

    def view(self, w: int, h: int) -> View:
        def box(x: float, y: float, bw: float, bh: float) -> Rect:
            return Rect(w * x, h * y, w * bw, h * bh)

        return View(
            buttons=(Button("back", "Back", box(0.06, 0.72, 0.26, 0.2)),
                     Button("edit", "Edit", box(0.37, 0.72, 0.26, 0.2)),
                     Button("done", "Done (save draft)", box(0.68, 0.72, 0.26, 0.2),
                            "primary")),
            texts=(Text("Your draft", box(0.05, 0.04, 0.9, 0.1), 48),
                   Text(self.draft or "(empty)", box(0.1, 0.18, 0.8, 0.46), 36)))

    def on_select(self, button_id: str) -> None:
        if button_id == "edit":
            self.on_edit()
        elif button_id == "done":
            self.on_done()
        elif button_id == "back":
            self.on_back()
