"""The eye keyboard: the whole screen, one long blink per key. No Enter, no Send."""
from __future__ import annotations

import textwrap
from collections.abc import Callable

from ..contracts import Button, Ctx, Rect, Screen, Text, View
from .layout import Layout
from .words import new_sentence, suggest, typed_word

LETTERS = ("qwertyuiop", "asdfghjkl", "zxcvbnm,.?")
NUMBERS = ("1234567890", "@#&-+()/?!", ".,:;'\"_%*=")

# 1920x1080 units: the typed text takes the top 20%, then five rows.
EDGE, GAP, FULL_W = 14, 14, 1892
ROW_Y, ROW_H = 230, 156
LINE_CHARS, LINES = 60, 3               # how much of a long text is shown
BOTTOM = (("sh", 1), ("nm", 1), ("sp", 4), ("bs", 1), ("dn", 1), ("cl", 1))


def shown_text(text: str) -> str:
    """The text with its caret; only the last lines when it is long."""
    lines = textwrap.wrap(text + "|", LINE_CHARS, drop_whitespace=False)
    tail = "\n".join(lines[-LINES:])
    return "…" + tail if len(lines) > LINES else tail


class Keyboard(Screen):
    """on_done(text) for Done, on_close() for Close. The keyboard closes itself
    before calling either."""

    def __init__(self, text: str, on_done: Callable[[str], None],
                 on_close: Callable[[], None]) -> None:
        self.text = text
        # Not named on_close: Screen.on_close is what ctx.close() calls.
        self._done = on_done
        self._cancel = on_close
        self.ctx: Ctx | None = None
        self.shift = new_sentence(text)
        self.numbers = False

    def on_open(self, ctx: Ctx) -> None:
        self.ctx = ctx

    def _key(self, char: str) -> str:
        return char.upper() if self.shift else char

    def _before_suggestion(self) -> tuple[str, bool]:
        """The text a suggestion is added to, and whether to capitalise it. A
        space is put after punctuation that has none."""
        if self.text.endswith(tuple(".,?!;:")):
            spaced = self.text + " "
            return spaced, new_sentence(spaced)
        return self.text, self.shift

    def view(self, w: int, h: int) -> View:
        layout = Layout(w, h)

        def row(index: int) -> float:
            return ROW_Y + index * (ROW_H + GAP)

        def keys(count: int, index: int) -> list[Rect]:
            return layout.grid(count, 1, EDGE, row(index), FULL_W, ROW_H, GAP)

        buttons = [Button(f"s{i}", word, rect)
                   for i, (word, rect) in enumerate(zip(suggest(*self._before_suggestion()),
                                                        keys(3, 0)))]
        for r, chars in enumerate(NUMBERS if self.numbers else LETTERS):
            buttons += [Button(f"c{r}_{i}", self._key(char), rect, "key")
                        for i, (char, rect) in enumerate(zip(chars, keys(len(chars), r + 1)))]

        labels = {"sh": "Shift", "nm": "ABC" if self.numbers else "123", "sp": "Space",
                  "bs": "Delete", "dn": "Done", "cl": "Close"}
        unit = (FULL_W - (len(BOTTOM) - 1) * GAP) / sum(n for _, n in BOTTOM)
        x = float(EDGE)
        for key, units in BOTTOM:
            buttons.append(Button(key, labels[key],
                                  layout.rect(x, row(4), units * unit, ROW_H),
                                  "primary" if key == "dn" else "key",
                                  on=key == "sh" and self.shift))
            x += units * unit + GAP

        typed = Text(shown_text(self.text), layout.rect(40, EDGE, 1840, 202 - EDGE),
                     layout.font(46), "left")
        return View(buttons=tuple(buttons), texts=(typed,))

    def on_select(self, button_id: str) -> None:
        if button_id == "sh":
            self.shift = not self.shift
        elif button_id == "nm":
            self.numbers = not self.numbers
        elif button_id == "sp":
            self._add(" ")
        elif button_id == "bs":
            self.text = self.text[:-1]
            self.shift = new_sentence(self.text)
        elif button_id == "dn":
            self._leave()
            self._done(self.text)
        elif button_id == "cl":
            self._leave()
            self._cancel()
        else:
            button = next((b for b in self.view(1920, 1080).buttons if b.id == button_id), None)
            if button is None:
                return
            if button_id.startswith("s"):
                text = self._before_suggestion()[0]
                self.text = text[:len(text) - len(typed_word(text))]
                self._add(button.label + " ")
            else:
                self._add(button.label)

    def _add(self, added: str) -> None:
        self.text += added
        if any(c.isalpha() for c in added):
            self.shift = False          # Shift lasts one letter
        elif new_sentence(self.text):
            self.shift = True

    def _leave(self) -> None:
        if self.ctx is not None:
            self.ctx.close(self)
