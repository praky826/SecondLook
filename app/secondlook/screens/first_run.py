"""The first run: welcome, camera check, setup game and practice.

A finished screen closes itself (ctx.close) and then calls on_done().
Buttons work both ways: by on_blink (no gaze yet) and by on_select (gaze).
"""
from __future__ import annotations

from typing import Callable

from ..config import T
from ..contracts import Blink, Button, Ctx, EyeStatus, Screen, Text, View
from .layout import Layout

# The 13 positions of the proven gaze test, as fractions of the screen.
SETUP_POINTS = tuple(
    [(x, y) for y in (0.08, 0.5, 0.92) for x in (0.06, 0.5, 0.94)]
    + [(x, y) for y in (0.29, 0.71) for x in (0.28, 0.72)])
DOT_TRIES = 3
MIN_GOOD_DOTS = 9

WEAK_WIDEN = "Widening was hard to see. You can change this in Settings."
NO_FACE = "I cannot see your face. Waiting until I can."
READY = "You are ready."

PRACTICE_SKIP_SECONDS = 20.0    # without success in one step, with a face seen
SKIP_SOON = "No hurry. You can skip this in a moment."
SKIP = "Go on without practice"
READY_SKIPPED = "You are ready. If the wrong thing glows, look away and back."


class SetupGame(Screen):
    """13 dots, one long blink, one widen. Also used by "Redo setup"."""

    def __init__(self, on_done: Callable[[], None]) -> None:
        self.on_done = on_done
        self.closes_itself = True   # False when FirstRun shows it as one of its steps
        self.ctx: Ctx | None = None
        self.status: EyeStatus | None = None
        self.warning = ""           # set when the widen stayed weak
        self.reason = ""            # why setup has to be done again
        self._begin()

    def _begin(self) -> None:
        self.stage = "dot"          # "dot", "blink", "wide", "again" or "done"
        self.index = 0
        self.tries = 0
        self.good = 0
        self.wide_retries = 0
        self.warning = ""
        self.hint = ""
        self._restart_clock()

    def _restart_clock(self) -> None:
        self.elapsed = 0.0          # seconds with a face seen, in this step
        self.last_tick: float | None = None
        self.sampling = False

    def on_open(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self.reason = ""
        self._begin()
        ctx.source.begin_setup()

    @property
    def face_seen(self) -> bool:
        return self.status is None or self.status.face

    def on_status(self, status: EyeStatus) -> None:
        self.status = status

    # --- timing ---------------------------------------------------------------

    def on_tick(self, now: float) -> None:
        if self.stage not in ("dot", "wide"):
            return
        last, self.last_tick = self.last_tick, now
        if last is None or not self.face_seen:
            return
        self.elapsed += now - last
        if not self.sampling:
            if self.elapsed >= T.settle_seconds:
                self.sampling = True
                if self.stage == "dot":
                    self.ctx.source.begin_sample("dot", self._point())
                else:
                    self.ctx.source.begin_sample("wide")
        elif self.elapsed >= T.settle_seconds + T.measure_seconds:
            good = self.ctx.source.end_sample()
            if self.stage == "dot":
                self._dot_measured(good)
            else:
                self._wide_measured(good)

    def _point(self) -> tuple[float, float]:
        w, h = self.ctx.desktop.size()
        fx, fy = SETUP_POINTS[self.index]
        return (fx * w, fy * h)

    def _dot_measured(self, good: bool) -> None:
        self._restart_clock()
        if good:
            self.good += 1
        else:
            self.tries += 1
            if self.tries < DOT_TRIES:
                self.hint = "Once more: keep looking at the dot."
                return
        self.hint = ""
        self.tries = 0
        self.index += 1
        if self.index < len(SETUP_POINTS):
            return
        if self.good < MIN_GOOD_DOTS:
            self._again(f"Only {self.good} of {len(SETUP_POINTS)} dots could be measured. "
                        "Face the light and keep your head still.")
        else:
            self.stage = "blink"

    def _wide_measured(self, good: bool) -> None:
        self._restart_clock()
        can_retry = self.wide_retries < T.widen_retries
        if not good and can_retry:
            self._retry_wide()
            return
        result = self.ctx.source.finish_setup()
        if not result.ok:
            self._again(result.note or "Setup did not work.")
            return
        weak = not good or not result.widen_ok
        if weak and can_retry:
            self._retry_wide()
            return
        self.stage = "done"
        if weak:
            self.warning = WEAK_WIDEN
            self.ctx.say(WEAK_WIDEN)
        if self.closes_itself:
            self.ctx.close(self)
        self.on_done()

    def _retry_wide(self) -> None:
        self.wide_retries += 1
        self.hint = "Once more: open your eyes wider and hold them."

    def _again(self, reason: str) -> None:
        self.stage = "again"
        self.reason = reason

    # --- eye actions ------------------------------------------------------------

    def _advance(self) -> None:
        """A long blink, or its button was chosen."""
        if self.stage == "blink":
            self.stage = "wide"
            self.hint = ""
            self._restart_clock()
        elif self.stage == "again":
            self.reason = ""
            self._begin()
            self.ctx.source.begin_setup()

    def on_blink(self, blink: Blink) -> bool:
        self._advance()
        return True

    def on_select(self, button_id: str) -> None:
        if button_id in ("blink", "again"):
            self._advance()

    def on_widen(self, button_id: str | None) -> bool:
        return True

    # --- drawing ------------------------------------------------------------------

    def view(self, w: int, h: int) -> View:
        lay = Layout(w, h)

        def text(words: str, y: float, size: int = 40, soft: bool = False) -> Text:
            return Text(words, lay.centred(y, 1500, 64), lay.font(size), soft=soft)

        # Text sits between the rows of dots, so a dot never covers it.
        texts: list[Text] = []
        buttons: tuple[Button, ...] = ()
        dot = None
        if self.stage == "dot":
            texts.append(text("Look at the dot.", 160))
            texts.append(text(f"{self.index + 1} of {len(SETUP_POINTS)}", 220, 30, True))
            fx, fy = SETUP_POINTS[min(self.index, len(SETUP_POINTS) - 1)]
            dot = (fx * w, fy * h)
        elif self.stage == "blink":
            texts.append(text("Now try a long blink.", 320))
            buttons = (Button("blink", "Long blink", lay.centred(470, 500, 170), "primary"),)
        elif self.stage == "wide":
            texts.append(text("Now widen your eyes and hold them.", 400, 48))
        elif self.stage == "again":
            texts.append(text("Let us set up again.", 220, 56))
            texts.append(text(self.reason, 330, 32))
            buttons = (Button("again", "Long blink to try again",
                              lay.centred(470, 700, 170), "primary"),)
        if self.hint and self.stage in ("dot", "wide"):
            texts.append(text(self.hint, 620, 32))
        if not self.face_seen and self.stage != "done":
            texts.append(text(NO_FACE, 850, 32))
        return View(buttons=buttons, texts=tuple(texts), full=True, dot=dot)


class FirstRun(Screen):
    """Welcome -> camera check -> setup game -> practice."""

    def __init__(self, on_done: Callable[[], None]) -> None:
        self.on_done = on_done
        self.ctx: Ctx | None = None
        self.status: EyeStatus | None = None
        self.step = "welcome"       # "welcome", "camera", "setup", "practice", "done"
        self._practice_step(1)      # 1 blink Box A, 2 widen on Box B, 3 blink a box
        self.setup = SetupGame(self._setup_done)
        self.setup.closes_itself = False

    def on_open(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self.step = "welcome"
        self._practice_step(1)

    def _practice_step(self, number: int) -> None:
        self.practice = number
        self.waited = 0.0           # seconds with a face seen, in this step
        self.last_tick: float | None = None
        self.can_skip = False

    def on_status(self, status: EyeStatus) -> None:
        self.status = status
        self.setup.on_status(status)

    def on_tick(self, now: float) -> None:
        if self.step == "setup":
            self.setup.on_tick(now)
        elif self.step == "practice":
            last, self.last_tick = self.last_tick, now
            if last is not None and (self.status is None or self.status.face):
                self.waited += now - last
                if self.waited >= PRACTICE_SKIP_SECONDS:
                    self.can_skip = True

    def _camera_ok(self) -> bool:
        s = self.status
        return s is not None and s.face and s.bright and s.eyes

    def _advance(self) -> None:
        """A long blink, or its button, on the first two screens."""
        if self.step == "welcome":
            self.step = "camera"
        elif self.step == "camera" and self._camera_ok():
            self.step = "setup"
            self.setup.status = self.status
            self.setup.on_open(self.ctx)

    def _setup_done(self) -> None:
        self.step = "practice"
        self._practice_step(1)

    def on_blink(self, blink: Blink) -> bool:
        if self.step == "setup":
            return self.setup.on_blink(blink)
        if self.step == "practice":
            return False            # the engine chooses the glowing box
        self._advance()
        return True

    def on_select(self, button_id: str) -> None:
        if self.step == "setup":
            self.setup.on_select(button_id)
        elif self.step in ("welcome", "camera"):
            if button_id in ("start", "continue"):
                self._advance()
        elif self.step == "practice":
            if button_id == "skip" and self.can_skip:
                self._finish(READY_SKIPPED)
            elif self.practice == 1 and button_id == "box_a":
                self._practice_step(2)
            elif self.practice == 3 and button_id in ("box_a", "box_b"):
                self._finish()

    def on_widen(self, button_id: str | None) -> bool:
        if self.step != "practice":
            return True
        if self.practice == 2 and button_id == "box_b":
            self._practice_step(3)
        return False                # the engine moves the glow to the next box

    def _finish(self, message: str = READY) -> None:
        self.step = "done"
        self.ctx.settings.first_run_done = True
        try:
            self.ctx.settings.save()
            self.ctx.say(message)
        except OSError:
            self.ctx.say("You are ready, but this could not be saved.")
        self.ctx.close(self)
        self.on_done()

    def view(self, w: int, h: int) -> View:
        if self.step == "setup":
            return self.setup.view(w, h)
        lay = Layout(w, h)

        def text(words: str, y: float, size: int = 36, soft: bool = False) -> Text:
            return Text(words, lay.centred(y, 1600, size * 2), lay.font(size), soft=soft)

        if self.step == "welcome":
            return View(
                buttons=(Button("start", "Long blink to start",
                                lay.centred(630, 620, 180), "primary"),),
                texts=(text("Welcome to SecondLook", 200, 88),
                       text("Use your computer with only your eyes.", 420),
                       text("Your camera picture stays on this laptop.", 880, 30, True)))
        if self.step == "camera":
            return self._camera_view(lay, text)
        if self.step == "practice":
            words = ("Look at Box A and long blink.",
                     "Look at Box B, then widen your eyes: the glow moves away.",
                     "Now long blink on the glowing box to finish.")[self.practice - 1]
            texts = [text(f"Quick practice {self.practice} of 3", 180, 52)]
            if self.can_skip:
                buttons = (Button("skip", SKIP, lay.centred(520, 700, 240), "primary"),)
            else:
                a, b = lay.row(2, 520, 420, 240, 120)
                buttons = (Button("box_a", "Box A", a), Button("box_b", "Box B", b))
                texts += [text(words, 320), text(SKIP_SOON, 420, 30, True)]
            if self.setup.warning:
                texts.append(text(self.setup.warning, 880, 30, True))
            return View(buttons=buttons, texts=tuple(texts))
        return View()

    def _camera_view(self, lay: Layout, text: Callable[..., Text]) -> View:
        s = self.status
        texts = [text("Camera check", 140, 64)]
        if s is None:
            texts.append(text("Waiting for the camera...", 420))
        else:
            checks = (
                (s.face, "Face found", "No face: sit in front of the camera."),
                (s.bright, "Enough light", "Too dark: turn on a light in front of you."),
                (s.eyes, "Eyes visible", "Eyes not clear: face the camera, avoid glare."))
            texts += [text(f"\u2713 {good}" if ok else f"\u2717 {hint}", 320 + 100 * i)
                      for i, (ok, good, hint) in enumerate(checks)]
            if s.note:
                texts.append(text(s.note, 630, 30, True))
        buttons: tuple[Button, ...] = ()
        if self._camera_ok():
            buttons = (Button("continue", "Long blink to continue",
                              lay.centred(750, 700, 180), "primary"),)
        return View(buttons=buttons, texts=tuple(texts))
