"""Three big reply boxes. Widen on the last one asks for three new ones."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from ..contracts import Button, Rect, Screen, Text, View

NO_AI_LABEL = "No AI: general replies"


class RepliesScreen(Screen):
    """ai=False: built-in replies, with "Try again" and the reason."""

    def __init__(self, replies: Sequence[str], on_pick: Callable[[str], None],
                 on_own: Callable[[], None], on_back: Callable[[], None],
                 on_more: Callable[[], None] | None = None,
                 on_retry: Callable[[], None] | None = None,
                 ai: bool = True, note: str = "") -> None:
        self.replies = list(replies)[:3]
        self.on_pick = on_pick
        self.on_own = on_own
        self.on_back = on_back
        self.on_more = on_more
        self.on_retry = on_retry
        self.ai = ai
        self.note = note

    def view(self, w: int, h: int) -> View:
        def box(x: float, y: float, bw: float, bh: float) -> Rect:
            return Rect(w * x, h * y, w * bw, h * bh)

        texts = [Text("Pick a reply" if self.ai else NO_AI_LABEL,
                      box(0.05, 0.02, 0.9, 0.08), 44)]
        if self.note:
            texts.append(Text(self.note, box(0.05, 0.1, 0.9, 0.05), 26, soft=True))
        buttons = [Button(f"reply{i}", reply, box(0.06, 0.17 + i * 0.205, 0.88, 0.17), "row")
                   for i, reply in enumerate(self.replies)]
        low = [("own", "Write my own"), ("back", "Back")]
        if not self.ai and self.on_retry:
            low.insert(0, ("retry", "Try again"))
        width = (0.88 - 0.04 * (len(low) - 1)) / len(low)
        buttons += [Button(key, label, box(0.06 + i * (width + 0.04), 0.81, width, 0.15))
                    for i, (key, label) in enumerate(low)]
        return View(buttons=tuple(buttons), texts=tuple(texts))

    def on_select(self, button_id: str) -> None:
        if button_id == "own":
            self.on_own()
        elif button_id == "back":
            self.on_back()
        elif button_id == "retry" and self.on_retry:
            self.on_retry()
        else:
            for i, reply in enumerate(self.replies):
                if button_id == f"reply{i}":
                    self.on_pick(reply)

    def on_widen(self, button_id: str | None) -> bool:
        if self.ai and self.on_more and self.replies \
                and button_id == f"reply{len(self.replies) - 1}":
            self.on_more()
            return True
        return False
