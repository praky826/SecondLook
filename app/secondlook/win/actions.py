"""Real mouse and keyboard input through SendInput.

Importing this file is safe anywhere; Windows is only touched when an action
runs. One lock keeps actions from different threads apart. Points are physical
pixels on the primary screen.

Windows ignores this input for programs running as administrator and on the
lock screen; that is not worked around.
"""
from __future__ import annotations

import threading
import time
import unicodedata
from typing import NamedTuple

from ..contracts import Point

MOVE, LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP = 0x1, 0x2, 0x4, 0x8, 0x10
WHEEL, ABSOLUTE = 0x800, 0x8000
EXTENDED, KEY_UP, UNICODE = 0x1, 0x2, 0x4
VK_ENTER, VK_ESCAPE, VK_ALT, VK_LEFT = 0x0D, 0x1B, 0x12, 0x25
WHEEL_NOTCH = 120

_SETTLE = 0.05          # let the app take the events before the pointer moves back
_BATCH = 40             # characters typed per SendInput call
_BATCH_PAUSE = 0.01

_lock = threading.Lock()


class KeyEvent(NamedTuple):
    vk: int             # virtual key, 0 for a Unicode character
    scan: int           # UTF-16 code unit for a Unicode character, else 0
    flags: int


class MouseEvent(NamedTuple):
    flags: int
    dx: int = 0
    dy: int = 0
    data: int = 0


# --- pure: building events ------------------------------------------------------

def absolute(p: Point, size: tuple[int, int]) -> tuple[int, int]:
    """A pixel as SendInput's 0..65535 position on the primary screen.

    Rounds up, so that Windows' (value * size) // 65536 gives the same pixel.
    """
    out = []
    for value, length in zip(p, size):
        pixel = min(max(int(round(value)), 0), length - 1)
        out.append((pixel * 65536 + length - 1) // length)
    return (out[0], out[1])


def clean(text: str) -> str:
    """Control characters (new lines, tabs) become spaces: typing never sends."""
    return "".join(" " if unicodedata.category(c) in ("Cc", "Cs") else c
                   for c in text)


def text_events(text: str) -> list[KeyEvent]:
    """Press and release for every UTF-16 code unit (emoji take two)."""
    data = clean(text).encode("utf-16-le")
    events = []
    for i in range(0, len(data), 2):
        unit = data[i] | data[i + 1] << 8
        events.append(KeyEvent(0, unit, UNICODE))
        events.append(KeyEvent(0, unit, UNICODE | KEY_UP))
    return events


def text_batches(text: str, size: int = _BATCH) -> list[list[KeyEvent]]:
    """text_events in groups of whole characters."""
    text = clean(text)
    return [text_events(text[i:i + size]) for i in range(0, len(text), size)]


def key_events(vk: int, extended: bool = False) -> list[KeyEvent]:
    flags = EXTENDED if extended else 0
    return [KeyEvent(vk, 0, flags), KeyEvent(vk, 0, flags | KEY_UP)]


def back_events() -> list[KeyEvent]:
    """Alt+Left."""
    alt_down, alt_up = key_events(VK_ALT)
    return [alt_down, *key_events(VK_LEFT, extended=True), alt_up]


def click_events(right: bool = False, double: bool = False) -> list[MouseEvent]:
    down, up = (RIGHT_DOWN, RIGHT_UP) if right else (LEFT_DOWN, LEFT_UP)
    return [MouseEvent(down), MouseEvent(up)] * (2 if double else 1)


# --- Windows calls -----------------------------------------------------------------

def _send(events: list) -> None:
    import ctypes
    from ctypes import wintypes as wt

    extra = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                    ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", extra)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                    ("time", wt.DWORD), ("dwExtraInfo", extra)]

    class UNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wt.DWORD), ("u", UNION)]

    array = (INPUT * len(events))()
    for item, event in zip(array, events):
        if isinstance(event, MouseEvent):
            item.type = 0
            item.mi = MOUSEINPUT(event.dx, event.dy, event.data & 0xFFFFFFFF,
                                 event.flags, 0, 0)
        else:
            item.type = 1
            item.ki = KEYBDINPUT(event.vk, event.scan, event.flags, 0, 0)
    ctypes.WinDLL("user32").SendInput(len(array), array, ctypes.sizeof(INPUT))


def _at(p: Point, events: list[MouseEvent]) -> None:
    """Move to p, send events, put the pointer back."""
    import ctypes
    from ctypes import wintypes as wt

    user32 = ctypes.WinDLL("user32")
    size = (user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
    with _lock:
        before = wt.POINT()
        known = user32.GetCursorPos(ctypes.byref(before))
        _send([MouseEvent(MOVE | ABSOLUTE, *absolute(p, size))])
        try:
            _send(events)
            time.sleep(_SETTLE)
        finally:
            if known:
                user32.SetCursorPos(before.x, before.y)


def click(p: Point, double: bool = False) -> None:
    _at(p, click_events(double=double))


def right_click(p: Point) -> None:
    _at(p, click_events(right=True))


def scroll(p: Point, steps: int) -> None:
    """+ is up."""
    if steps:
        _at(p, [MouseEvent(WHEEL, data=int(steps) * WHEEL_NOTCH)])


def _keys(events: list[KeyEvent]) -> None:
    with _lock:
        _send(events)


def back() -> None:
    _keys(back_events())


def escape() -> None:
    _keys(key_events(VK_ESCAPE))


def press_enter() -> None:
    _keys(key_events(VK_ENTER))


def type_text(text: str) -> None:
    with _lock:
        for batch in text_batches(text):
            _send(batch)
            time.sleep(_BATCH_PAUSE)
