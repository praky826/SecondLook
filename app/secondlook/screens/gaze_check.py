"""Five check dots: how far is the gaze estimate from where the user looks?

At each dot the median gaze is taken; the result is the average distance from
dot to median, in pixels and as a share of the screen width. The dots and times
are those of the proven gaze test. Nothing here changes the gaze maths.

Blinks are ignored while measuring, so none is counted as a click. A widen
stops the check.
"""
from __future__ import annotations

import math
import statistics
from typing import Callable

from ..contracts import Blink, Button, Ctx, EyeStatus, Gaze, Point, Screen, Text, View
from .layout import Layout

# The proven check points, as fractions of the screen.
CHECK_POINTS = ((0.2, 0.2), (0.8, 0.3), (0.5, 0.65), (0.25, 0.8), (0.75, 0.75))
SETTLE_SECONDS = 1.0        # the eyes move to the dot
RECORD_SECONDS = 1.2        # then the gaze is recorded
MIN_SAMPLES = 5
HINT_SECONDS = 8.0          # this long without enough gaze: say why it waits
EVENT = "gaze_check"

NOT_SET_UP = "Set up first: start SecondLook with run.bat, then run this again."
NO_GAZE = "I cannot tell where you are looking. Face the screen in good light."


class GazeCheck(Screen):
    """on_done() is called after the screen has closed itself.

    dev: the "gaze" is the mouse, so the number is marked and never reported as
    a gaze miss.
    """

    def __init__(self, on_done: Callable[[], None], dev: bool = False) -> None:
        self.on_done = on_done
        self.dev = dev
        self.ctx: Ctx | None = None
        self._begin()

    def _begin(self) -> None:
        self.stage = "dot"          # "dot", "result", "not_set_up" or "closed"
        self.index = 0
        self.misses: list[float] = []
        self.shifts: list[Point] = []   # the same misses with their direction
        self.wobbles: list[float] = []
        self.rates: list[float] = []    # gaze points a second
        self.result = ""            # one line, once all five are measured
        self.face = True
        self._restart_clock()

    def _restart_clock(self) -> None:
        self.elapsed = 0.0          # seconds with a face seen, at this dot
        self.last_tick: float | None = None
        self.samples: list[Point] = []

    def on_open(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self._begin()
        if not ctx.source.calibrated():
            self.stage = "not_set_up"

    def _point(self, size: tuple[int, int]) -> Point:
        fx, fy = CHECK_POINTS[min(self.index, len(CHECK_POINTS) - 1)]
        return (fx * size[0], fy * size[1])

    # --- measuring --------------------------------------------------------------

    def on_status(self, status: EyeStatus) -> None:
        self.face = status.face

    def on_gaze(self, gaze: Gaze) -> None:
        if self.stage == "dot" and self.elapsed >= SETTLE_SECONDS:
            self.samples.append((gaze.x, gaze.y))

    def on_tick(self, now: float) -> None:
        if self.stage != "dot":
            return
        last, self.last_tick = self.last_tick, now
        if last is None or not self.face:
            return
        self.elapsed += now - last
        if (self.elapsed >= SETTLE_SECONDS + RECORD_SECONDS
                and len(self.samples) >= MIN_SAMPLES):
            self._dot_measured()

    def _dot_measured(self) -> None:
        size = self.ctx.desktop.size()
        median = (statistics.median(x for x, _ in self.samples),
                  statistics.median(y for _, y in self.samples))
        point = self._point(size)
        self.misses.append(math.dist(median, point))
        self.shifts.append((median[0] - point[0], median[1] - point[1]))
        self.wobbles.append(statistics.median(math.dist(s, median) for s in self.samples))
        self.rates.append(len(self.samples) / (self.elapsed - SETTLE_SECONDS))
        self._restart_clock()
        self.index += 1
        if self.index == len(CHECK_POINTS):
            self._finish(size[0])

    def _finish(self, width: int) -> None:
        miss = statistics.fmean(self.misses)
        share = miss / width
        self.stage = "result"
        self.result = (f"Average miss: {miss:.0f} px, "
                       f"{share * 100:.1f}% of the screen width.")
        if self.dev:
            self.result += " (developer mode: this is the mouse, not your eyes)"
        # What the miss is made of: a common shift, or wobble, or neither (wrong scale).
        self.ctx.log(EVENT, miss_px=round(miss, 1), miss_share=round(share, 4),
                     shift_x=round(statistics.fmean(x for x, _ in self.shifts), 1),
                     shift_y=round(statistics.fmean(y for _, y in self.shifts), 1),
                     wobble_px=round(statistics.median(self.wobbles), 1),
                     per_second=round(statistics.fmean(self.rates), 1),
                     screen_w=width, dots=len(self.misses), dev=int(self.dev))

    # --- eye actions ------------------------------------------------------------

    def _close(self) -> None:
        if self.stage == "closed":
            return
        self.stage = "closed"
        self.ctx.close(self)
        self.on_done()

    def on_blink(self, blink: Blink) -> bool:
        if self.stage in ("result", "not_set_up"):
            self._close()
            return True
        return False        # while measuring there is no button, so nothing happens

    def on_select(self, button_id: str) -> None:
        if button_id == "close":
            self._close()

    def on_widen(self, button_id: str | None) -> bool:
        self._close()
        return True

    # --- drawing ------------------------------------------------------------------

    def view(self, w: int, h: int) -> View:
        lay = Layout(w, h)

        def text(words: str, y: float, size: int = 36, soft: bool = False) -> Text:
            return Text(words, lay.centred(y, 1500, 64), lay.font(size), soft=soft)

        close = (Button("close", "Long blink to close",
                        lay.centred(620, 600, 170), "primary"),)
        if self.stage == "result":
            dots = ", ".join(f"{miss:.0f}" for miss in self.misses)
            return View(buttons=close, texts=(
                text("Gaze check", 200, 64), text(self.result, 360, 40),
                text(f"Each dot, in px: {dots}", 450, 30, True)))
        if self.stage == "not_set_up":
            return View(buttons=close, texts=(text(NOT_SET_UP, 360, 40),))
        if self.stage == "closed":
            return View()
        # The words sit between the dots, so a dot never covers them.
        texts = [text("Look at the dot until it moves.", 420),
                 text(f"{self.index + 1} of {len(CHECK_POINTS)}. Widen your eyes to stop.",
                      490, 28, True)]
        if not self.face or self.elapsed >= SETTLE_SECONDS + HINT_SECONDS:
            texts.append(text(NO_GAZE, 560, 32))
        return View(texts=tuple(texts), full=True, dot=self._point((w, h)))
