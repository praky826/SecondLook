"""The interaction rules: eye events and the latest scan in, clicks and one
Frame per tick out.

No Qt, no Windows code; time comes only from the injected clock. Call every
method from one thread.

While zoomed, targets keep their real coordinates: the gaze is mapped back with
Zoom.from_screen, and Frame.glow is given magnified with Zoom.to_screen.

Logged events (numbers only): click, widen, zoom, one_dot, cancel, scroll.
"""
from __future__ import annotations

import math
from typing import Any, Callable

from ..config import T, Settings
from ..contracts import (FLASH_BLINK, FLASH_WIDEN, Blink, Clock, Desktop, Event,
                         EyeStatus, Frame, Gaze, InputSource, Log, Point, Rect,
                         Run, Screen, Target, View, Widen, Zoom)
from . import sidebar
from .candidates import Candidates
from .confirm import YES, Confirm
from .risk import risky_at_click

MOVED = "That moved. Look again."
NOTHING = "Nothing to click there."
STALE = "Screen not read yet. Look again."


class Engine:
    """Implements contracts.Ctx and passes itself to screens."""

    def __init__(self, desktop: Desktop, source: InputSource, settings: Settings,
                 run: Run, log: Log, clock: Clock) -> None:
        self.desktop = desktop
        self.source = source
        self.settings = settings
        self._run = run
        self._log = log
        self._clock = clock
        # Set by the app. Each takes no arguments and opens a screen.
        self.open_settings: Callable[[], None] | None = None
        self.offer_one_dot: Callable[[], None] | None = None
        self.offer_setup: Callable[[], None] | None = None

        self._before: list[Callable[[Target], bool]] = []
        self._after: list[Callable[[Target], None]] = []
        self._screens: list[Screen] = []
        self._confirm: Confirm | None = None
        self._busy: str | None = None
        self._paused = False
        self._scroll = 0                    # +1 up, -1 down, 0 off
        self._scroll_used = 0.0
        self._right = False
        self._zoom: Zoom | None = None
        self._zoom_since = 0.0
        self._gaze: Point | None = None     # on the screen, never mapped
        self._misses = 0                    # reset by a click or by looking away
        self._streak = 0                    # reset only by a click
        self._one_dot_at: float | None = None
        self._one_dot_screens: list[Screen] = []
        self._cands = Candidates()
        self._history: list[tuple[float, Target | None]] = []   # what glowed, when
        self._layer: tuple | None = None
        self._layer_since = -math.inf
        self._last_began = -math.inf
        self._scanning = True
        self._message = ""
        self._message_until = 0.0
        self._flash: str | None = None
        self._flash_until = 0.0
        self._note = ""

    # --- what the app calls ---------------------------------------------------

    def before_click(self, fn: Callable[[Target], bool]) -> None:
        """fn(target) runs before a left click; True means it dealt with it."""
        self._before.append(fn)

    def after_click(self, fn: Callable[[Target], None]) -> None:
        """fn(target) runs after a left click was made."""
        self._after.append(fn)

    def handle(self, event: Event) -> None:
        if isinstance(event, Gaze):
            self._gaze = (event.x, event.y)
            if self._busy is None:
                if self._screens:
                    self._screens[-1].on_gaze(event)
                self._update(event.t)
        elif isinstance(event, Blink):
            self._blink(event)
        elif isinstance(event, Widen):
            self._widen()
        elif isinstance(event, EyeStatus):
            self._status(event)

    def tick(self) -> Frame:
        now = self.now()
        self._expire(now)
        if self._busy is None and self._screens:
            self._screens[-1].on_tick(now)
        self._sync_scanning()
        if self._busy is None:
            self._update(now)
        return self._frame(now)

    def select(self, button_id: str) -> None:
        """A helper clicked one of our own buttons with the mouse."""
        if self._busy is not None:
            return
        if self._confirm is not None:
            if button_id == YES:
                self._yes()
        elif button_id.startswith("side."):
            if not self._paused or button_id == sidebar.PAUSE:
                self._side(button_id)
        elif self._screens and not self._paused:
            if any(b.id == button_id for b in self._view().buttons):
                self._screens[-1].on_select(button_id)

    def toggle_pause(self) -> None:
        self._paused = not self._paused
        self._end_modes()
        self.say("Paused. Only Resume works." if self._paused else "Resumed.")

    # --- Ctx, for screens -----------------------------------------------------

    def open(self, screen: Screen) -> None:
        self._end_modes()
        self._paused = False
        self._misses = 0
        self._screens.append(screen)
        screen.on_open(self)
        self._sync_scanning()

    def close(self, screen: Screen) -> None:
        if screen not in self._screens:
            return
        self._screens.remove(screen)
        if screen in self._one_dot_screens:
            self._one_dot_screens.remove(screen)
            self._one_dot_at = self.now()       # the 60 s run from the fix
        screen.on_close()
        self._sync_scanning()

    def say(self, message: str) -> None:
        self._message = message
        self._message_until = self.now() + T.message_seconds

    def confirm(self, question: str, action: Callable[[], None]) -> None:
        self._end_modes()
        self._confirm = Confirm(question, action, self.now())

    def run(self, work: Callable[[], Any], done: Callable[[Any], None],
            failed: Callable[[Exception], None] | None = None) -> None:
        self._run(work, done, failed)

    def busy(self, message: str | None) -> None:
        if message is not None:
            self._end_modes()
        self._busy = message
        self._sync_scanning()

    def log(self, event: str, **numbers: float) -> None:
        self._log(event, **numbers)

    def now(self) -> float:
        return self._clock()

    # --- blink ----------------------------------------------------------------

    def _blink(self, blink: Blink) -> None:
        if self._busy is not None or blink.began <= self._last_began:
            return
        self._last_began = blink.began
        now = self.now()
        self._expire(now)
        self._update(now)
        # Whatever appeared after the eyes closed was not what the user chose.
        if blink.began < self._layer_since:
            return
        self._flash_for(FLASH_BLINK)

        if self._confirm is not None:
            if blink.began > self._confirm.opened_at:
                self.log("click", confirm=1)
                self._yes()
            return
        # A screen is offered every blink first; False means "select the glow".
        if self._screens and not self._paused and self._screens[-1].on_blink(blink):
            self.log("click", screen=1)
            return
        if self._paused:
            if self._glowing_at(blink.began) is not None:
                self.log("click", side=1)
                self._side(sidebar.PAUSE)
        elif self._scroll:
            self._scroll_step()
        elif not self._screens or self._view().buttons:
            self._click_glow(blink)

    def _glowing_at(self, began: float) -> Target | None:
        """What glowed just before the eyes closed: closing lids drag the gaze."""
        when = began - T.blink_lookback_seconds
        found = self._history[0][1] if self._history else None
        for t, target in self._history:
            if t > when:
                break
            found = target
        return found

    def _shown(self, rect: Rect) -> Rect:
        """Where a real box appears on the screen."""
        return self._zoom.to_screen(rect) if self._zoom else rect

    def _mapped(self) -> Point | None:
        """The real point the user is looking at."""
        if self._zoom is None or self._gaze is None:
            return self._gaze
        return self._zoom.from_screen(self._gaze)

    def _click_glow(self, blink: Blink) -> None:
        chosen = self._glowing_at(blink.began)
        if chosen is None:
            self.say(NOTHING)
            return
        if chosen.origin == "windows":
            if self._refuse_stale():
                return
            pool: tuple[Target, ...] | list[Target] = self.desktop.snapshot().targets
        else:
            pool = self._layer_targets()
        target = next((t for t in pool if t.id == chosen.id), None)
        if target is None:
            self.say(MOVED)
            self.desktop.refresh()
            return
        looked_at = self._shown(chosen.rect).centre
        corrected = self._misses > 0
        zoomed = self._zoom is not None
        self._misses = self._streak = 0
        self._end_zoom()
        self._cands.anchor = None
        self._cands.unfreeze()

        def learn() -> None:
            if max(chosen.rect.w, chosen.rect.h) < T.small_target_px:
                self.source.learn(looked_at, blink.began, corrected)

        numbers = {"corrected": int(corrected), "zoomed": int(zoomed)}
        if chosen.origin == "side":
            self.log("click", side=1, **numbers)
            self._side(target.id)
            learn()
        elif chosen.origin == "screen":
            self.log("click", screen=1, **numbers)
            self._screens[-1].on_select(target.id)
            learn()
        else:
            self._activate(target, learn, numbers)

    def _refuse_stale(self) -> bool:
        """True, and say so, if the scan is too old to click from: what it found
        may have moved, and something else may be there now."""
        age = self.now() - self.desktop.snapshot().taken_at
        if age <= T.scan_max_age_seconds:
            return False
        self.say(STALE)
        self.desktop.refresh()
        return True

    def _activate(self, target: Target, learn: Callable[[], None],
                  numbers: dict[str, int]) -> None:
        """before_click, risk check, the real click, after_click, learn, refresh."""
        if not self._right and any(fn(target) for fn in list(self._before)):
            self.log("click", **numbers)
            learn()
            self.desktop.refresh()
            return
        risky = None if self._right else risky_at_click(target, self.desktop.snapshot().targets)
        if risky is None:
            self._press(target, learn, numbers)
            return

        def confirmed() -> None:
            if self._refuse_stale():
                return
            newest = next((t for t in self.desktop.snapshot().targets
                           if t.id == target.id), None)
            if newest is None or newest.name != target.name:
                self.say(MOVED)
                self.desktop.refresh()
            else:
                self._press(newest, learn, numbers)

        name = " ".join(risky.name.split())[:40]
        self.confirm(f"Click “{name}”?", confirmed)

    def _press(self, target: Target, learn: Callable[[], None],
               numbers: dict[str, int]) -> None:
        if self._right:
            self._right = False
            self.desktop.right_click(target.rect.centre)
            self.log("click", right=1, **numbers)
        else:
            self.desktop.click(target.rect.centre, target.double_click)
            self.log("click", **numbers)
            for fn in list(self._after):
                fn(target)
        learn()
        self.desktop.refresh()

    def _yes(self) -> None:
        confirm = self._confirm
        if confirm is None:
            return
        self._confirm = None
        if confirm.expired(self.now()):
            self._cancelled()
        else:
            confirm.action()

    def _cancelled(self) -> None:
        self.log("cancel", timeout=1)
        self.say("Cancelled after 5 seconds.")

    def _scroll_step(self) -> None:
        window = self.desktop.snapshot().window_rect
        w, h = self.desktop.size()
        steps = self._scroll * T.scroll_notches
        self.desktop.scroll(window.centre if window else (w / 2, h / 2), steps)
        self.desktop.refresh()
        self.log("scroll", steps=steps)
        self._scroll_used = self.now()
        self._misses = self._streak = 0
        self.say("Scrolled one step. Widen to leave scroll mode.")

    # --- side bar -------------------------------------------------------------

    def _side(self, button_id: str) -> None:
        if button_id in (sidebar.UP, sidebar.DOWN):
            self._end_modes()
            self._scroll = 1 if button_id == sidebar.UP else -1
            self._scroll_used = self.now()
            self.say("Scroll mode: every long blink scrolls one step. Widen to stop.")
        elif button_id == sidebar.BACK:
            self._end_zoom()
            if self._screens:
                self.close(self._screens[-1])
            else:
                self.desktop.back()
                self.desktop.refresh()
        elif button_id == sidebar.RIGHT:
            on = not self._right
            self._end_modes()
            self._right = on
            self.say("Right click is on. Long blink on an item." if on else "Right click off.")
        elif button_id == sidebar.PAUSE:
            self.toggle_pause()
        elif button_id == sidebar.SETTINGS:
            self._end_modes()
            if self.open_settings is None:
                self.say("Settings are not available yet.")
            else:
                self.open_settings()

    # --- widen ----------------------------------------------------------------

    def _widen(self) -> None:
        if self._busy is not None:
            return
        if self._paused:
            self.say("Paused: widening is ignored.")
            return
        now = self.now()
        self._expire(now)
        self._update(now)
        self._flash_for(FLASH_WIDEN)
        self.log("widen")

        if self._confirm is not None:
            self._confirm = None
            self.log("cancel", widen=1)
            self.say("Cancelled.")
            return
        if self._scroll:
            self._scroll = 0
            self.say("Left scroll mode.")
            return
        screen = self._screens[-1] if self._screens else None
        if screen is not None:
            dot_box = screen in self._one_dot_screens
            if screen.on_widen(self._cands.current):
                if dot_box and screen not in self._screens:
                    self._one_dot_at = None     # closed without a fix
                return
        kind = self._layer[0] if self._layer else None
        if kind == "menu" and self._misses >= T.menu_close_misses:
            self._misses = 0
            self._cands.anchor = None
            self._cands.unfreeze()
            self.desktop.escape()
            self.desktop.refresh()
            self.say("Menu closed.")
            return
        if screen is None:      # our own screens never count towards one-dot
            self._misses += 1
            self._streak += 1
        if kind == "desktop" and self._streak >= T.one_dot_misses and self._offer_fix(now):
            return
        self._cands.widen(self._mapped())
        self._history.clear()       # never click what was just rejected
        self._remember(now, self._layer_targets())
        if (kind == "desktop" and self._misses == T.zoom_misses and self._zoom is None
                and self._gaze is not None):
            centre = self._gaze
            self._zoom = Zoom(*centre, T.zoom_factor)
            self._zoom_since = now
            self.log("zoom")
            self._update(now)
            self._cands.anchor = centre     # the centre maps to itself
            self.say("Zoomed in. Look again.")
        else:
            self.say("Not that one. Next one.")

    def _offer_fix(self, now: float) -> bool:
        """One-dot box; full setup if as many misses come again soon after."""
        again = (self._one_dot_at is not None
                 and now - self._one_dot_at <= T.setup_offer_seconds)
        offer = self.offer_setup if again and self.offer_setup else self.offer_one_dot
        if offer is None:
            return False
        setup = offer is self.offer_setup
        self._misses = self._streak = 0
        self._end_zoom()
        self.log("one_dot", setup=int(setup))
        before = list(self._screens)
        self._one_dot_at = None if setup else now
        offer()
        if not setup:
            self._one_dot_screens = [s for s in self._screens if s not in before]
        return True

    # --- state ----------------------------------------------------------------

    def _status(self, status: EyeStatus) -> None:
        if self._busy is not None:
            return
        if self._screens:
            self._screens[-1].on_status(status)
        elif status.note and status.note != self._note:
            self.say(status.note)
        self._note = status.note

    def _end_zoom(self) -> None:
        self._zoom = None

    def _end_modes(self) -> None:
        self._confirm = None
        self._scroll = 0
        self._right = False
        self._end_zoom()

    def _flash_for(self, colour: str) -> None:
        self._flash = colour
        self._flash_until = self.now() + T.flash_seconds

    def _expire(self, now: float) -> None:
        if self._confirm is not None and self._confirm.expired(now):
            self._confirm = None
            self._cancelled()
        if self._scroll and now - self._scroll_used >= T.scroll_idle_seconds:
            self._scroll = 0
            self.say("Scroll mode turned off after 10 seconds.")
        if self._zoom is not None and now - self._zoom_since >= T.zoom_seconds:
            centre = (self._zoom.cx, self._zoom.cy)
            self._end_zoom()
            if self._busy is None:
                self._update(now)
                self._cands.anchor = centre

    def _view(self) -> View:
        return self._screens[-1].view(*self.desktop.size())

    def _sync_scanning(self) -> None:
        on = not (self._busy is None and self._screens and self._view().full)
        if on != self._scanning:
            self._scanning = on
            self.desktop.set_scanning(on)
            if on:
                self.desktop.refresh()

    def _current_layer(self) -> tuple:
        """Which set of things can glow right now."""
        if self._confirm is not None:
            return ("confirm", self._confirm.opened_at)
        if self._paused:
            return ("paused",)
        if self._screens:
            return ("screen", id(self._screens[-1]))
        snapshot = self.desktop.snapshot()
        if snapshot.menu_open and any(t.role == "menuitem" for t in snapshot.targets):
            return ("menu",)
        return ("desktop", self._zoom)

    def _layer_targets(self) -> list[Target]:
        """The things that can glow, in real coordinates."""
        kind = self._current_layer()[0]
        w, h = self.desktop.size()
        if kind in ("confirm", "screen"):
            view = self._confirm.view(w, h) if kind == "confirm" else self._view()
            return [Target(b.id, b.label, b.rect, "button", origin="screen")
                    for b in view.buttons]
        side = [Target(b.id, b.label, b.rect, "button", origin="side")
                for b in sidebar.buttons(w, h)]
        if kind == "paused":
            return [t for t in side if t.id == sidebar.PAUSE]
        targets = list(self.desktop.snapshot().targets)
        if kind == "menu":
            return [t for t in targets if t.role == "menuitem"]
        covered = sidebar.panel(w, h)
        targets = [t for t in targets if not covered.contains(t.rect.centre)] + side
        if self._zoom is not None:
            whole = Rect(0, 0, w, h)
            targets = [t for t in targets if whole.contains(self._shown(t.rect).centre)]
        return targets

    def _update(self, now: float) -> None:
        """Bring the glow up to date."""
        layer = self._current_layer()
        if layer != self._layer:
            if self._layer is not None:
                self._layer_since = self.now()
            self._layer = layer
            self._cands.reset()
            self._history.clear()
        targets = self._layer_targets()
        released = self._cands.update(
            targets, self._mapped(), now,
            T.candidate_radius if layer[0] == "desktop" else None)
        if released:
            self._misses = 0
            if self._zoom is not None:
                self._end_zoom()
                self._update(now)
                return
        self._remember(now, targets)

    def _remember(self, now: float, targets: list[Target]) -> None:
        glowing = next((t for t in targets if t.id == self._cands.current), None)
        if self._history:
            now = max(now, self._history[-1][0])
            if self._history[-1][1] == glowing:
                return
        self._history.append((now, glowing))
        while len(self._history) > 1 and self._history[1][0] < now - 5.0:
            del self._history[0]

    def _frame(self, now: float) -> Frame:
        w, h = self.desktop.size()
        view = popup = glow = None
        side: tuple = ()
        if self._busy is None:
            shown = self._view() if self._screens else None
            full = shown is not None and shown.full
            view = shown if full else None
            popup = shown if shown is not None and not full else None
            if self._confirm is not None:
                popup = self._confirm.view(w, h)
            if self._paused or not full:
                side = sidebar.buttons(w, h, self._paused, self._scroll, self._right)
            glow = next((self._shown(t.rect) for t in self._layer_targets()
                         if t.id == self._cands.current), None)
        message = self._busy if self._busy is not None else (
            self._message if now < self._message_until else "")
        return Frame(glow=glow, side=side, view=view, popup=popup,
                     flash=self._flash if now < self._flash_until else None,
                     zoom=self._zoom if self._busy is None else None,
                     message=message, gaze=self._gaze, paused=self._paused)
