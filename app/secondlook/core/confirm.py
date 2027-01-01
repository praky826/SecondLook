"""The "are you sure" card: a second long blink on Yes, within 5 seconds."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..config import T
from ..contracts import Button, Rect, Text, View

YES = "confirm.yes"


@dataclass(frozen=True)
class Confirm:
    question: str
    action: Callable[[], None]
    opened_at: float

    def expired(self, now: float) -> bool:
        return now - self.opened_at >= T.confirm_seconds

    def view(self, w: int, h: int) -> View:
        s = h / 1080

        def box(x: float, y: float, width: float, height: float) -> Rect:
            """x is measured from the middle of the screen."""
            return Rect(w / 2 + x * s, y * s, width * s, height * s)

        return View(
            buttons=(Button(YES, "Yes", box(-200, 570, 400, 140), kind="primary"),),
            texts=(
                Text(self.question, box(-440, 330, 880, 100), size=round(38 * s)),
                Text("Long blink again to confirm.", box(-440, 440, 880, 50),
                     size=round(34 * s)),
                Text("Widen your eyes to cancel. It cancels by itself in 5 seconds.",
                     box(-440, 500, 880, 40), size=round(24 * s), soft=True),
            ),
            full=False)
