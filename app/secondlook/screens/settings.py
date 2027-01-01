"""Settings: a blink on a row moves to its next value. Each change applies at
once and is saved. Only Close leaves, because widening means "next one"."""
from __future__ import annotations

from typing import Any, Callable

from ..config import BLINK_SECONDS, COLOURS, SIZES, WIDEN_FACTORS
from ..contracts import Button, Ctx, Screen, Text, View
from ..mail import provider
from ..win import autostart as windows_autostart
from .layout import Layout

# button id (also the Settings field) -> label, its values in order
CHOICES = {
    "blink": ("Blink length", tuple(BLINK_SECONDS)),
    "widen": ("Widen strength", tuple(WIDEN_FACTORS)),
    "colour": ("Glow colour", COLOURS),
    "size": ("Glow size", SIZES),
    "ai": ("AI replies", (True, False)),
}
NO_KEY = "no key set"
NOT_SAVED = "Changed, but this could not be saved."

# 1920x1080 units. The last row ends above the taskbar, which stays uncovered.
_TOP, _ROW_W, _ROW_H, _GAP, _NOTE_H = 130, 1100, 96, 12, 38


def _shown(value: Any) -> str:
    if isinstance(value, bool):
        return "On" if value else "Off"
    return value.capitalize()


def provider_line() -> str:
    """Which AI service is in use. Never the key."""
    choice = provider.choose()
    if choice.provider is not None:
        return f"Provider: {choice.provider.label}"
    if choice.reason == "No AI key is set.":
        return f"Provider: {NO_KEY}"
    return f"Provider: {NO_KEY}. {choice.reason}"


class SettingsScreen(Screen):
    """on_redo_setup() is called after the screen has closed itself.

    autostart is win.autostart or a stand-in with available, is_on and set_on.
    """

    def __init__(self, on_redo_setup: Callable[[], None],
                 autostart: Any = windows_autostart) -> None:
        self.on_redo_setup = on_redo_setup
        self.autostart = autostart
        self.ctx: Ctx | None = None
        self._provider = ""
        self._starts = False        # read once: view() is called many times a second

    def on_open(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self._provider = provider_line()
        self._starts = self.autostart.is_on()
        ctx.say("Settings. Blink on a row to change it.")

    def on_select(self, button_id: str) -> None:
        if button_id in CHOICES:
            self._next(button_id)
        elif button_id == "autostart":
            self._toggle_autostart()
        elif button_id == "redo":
            self.ctx.close(self)
            self.on_redo_setup()
        elif button_id == "close":
            self.ctx.close(self)

    def _next(self, name: str) -> None:
        label, values = CHOICES[name]
        settings = self.ctx.settings
        value = values[(values.index(getattr(settings, name)) + 1) % len(values)]
        setattr(settings, name, value)          # the overlay reads it every frame
        if name in ("blink", "widen"):
            self.ctx.source.set_options(settings.blink_seconds, settings.widen_factor)
        try:
            settings.save()
        except OSError:
            self.ctx.say(NOT_SAVED)
        else:
            self.ctx.say(f"{label}: {_shown(value)}.")

    def _toggle_autostart(self) -> None:
        if not self.autostart.available():
            self.ctx.say(windows_autostart.NOT_AVAILABLE)
            return
        try:
            self.autostart.set_on(not self._starts)
        except OSError:
            self.ctx.say("Start with Windows could not be changed.")
        else:
            self.ctx.say(f"Start with Windows: {_shown(not self._starts)}.")
        self._starts = self.autostart.is_on()

    def view(self, w: int, h: int) -> View:
        lay = Layout(w, h)
        values = {name: _shown(getattr(self.ctx.settings, name)) for name in CHOICES}
        rows = [(name, CHOICES[name][0], values[name]) for name in CHOICES]
        rows.append(("autostart", "Start with Windows",
                     _shown(self._starts) if self.autostart.available() else "Not available"))
        rows.append(("redo", "Redo setup", "\u203a"))
        rows.append(("close", "Close settings", "\u2715"))

        buttons: list[Button] = []
        texts = [Text("Settings", lay.centred(62, _ROW_W, 60), lay.font(44))]
        y = _TOP
        for button_id, label, value in rows:
            buttons.append(Button(button_id, label, lay.centred(y, _ROW_W, _ROW_H),
                                  "row", value=value))
            y += _ROW_H
            if button_id == "ai":
                texts.append(Text(self._provider, lay.centred(y, _ROW_W, _NOTE_H),
                                  lay.font(24), soft=True))
                y += _NOTE_H
            y += _GAP
        return View(buttons=tuple(buttons), texts=tuple(texts), full=True)
