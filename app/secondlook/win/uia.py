"""Reading a window through Windows UI Automation (comtypes).

Importing this file is safe anywhere; Windows is only touched inside functions.
Every thread gets its own COM setup and its own objects: use reader().
"""
from __future__ import annotations

import sys
import threading

from ..contracts import Rect
from .filters import EDIT, Element

# UI Automation property ids.
_RECT, _TYPE, _NAME, _FOCUS, _ENABLED = 30001, 30003, 30005, 30008, 30010
_CLASS, _OFFSCREEN, _VALUE, _HEADING = 30012, 30022, 30045, 30173
_NO_HEADING = 80050                  # HeadingLevel_None; 80051.. are levels 1..9
_SUBTREE = 7                         # TreeScope_Subtree
_TIMEOUT_MS = 2000

_local = threading.local()
_setup_lock = threading.Lock()


def _load():
    """Import comtypes, set up COM for this thread, build the type library."""
    with _setup_lock:
        first = "comtypes" not in sys.modules
        main = threading.current_thread() is threading.main_thread()
        if first and not main:
            # comtypes sets up COM on import; a worker thread wants "multithreaded".
            sys.coinit_flags = 0
        try:
            import comtypes
            import comtypes.client
        finally:
            if first and not main:
                del sys.coinit_flags
        if not main:
            try:
                comtypes.CoInitializeEx(0)
            except OSError:
                pass        # this thread already has COM set up another way
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient
    return comtypes, UIAutomationClient


class Reader:
    """UI Automation objects belonging to the thread that made them."""

    def __init__(self) -> None:
        comtypes, api = _load()
        try:
            uia = comtypes.client.CreateObject(api.CUIAutomation8,
                                               interface=api.IUIAutomation2)
            uia.ConnectionTimeout = _TIMEOUT_MS
            uia.TransactionTimeout = _TIMEOUT_MS
        except Exception:       # older Windows: no time limits
            uia = comtypes.client.CreateObject(api.CUIAutomation,
                                               interface=api.IUIAutomation)
        self._uia = uia
        self._cache = uia.CreateCacheRequest()
        for prop in (_RECT, _TYPE, _NAME, _FOCUS, _ENABLED, _CLASS, _OFFSCREEN,
                     _VALUE):
            self._cache.AddProperty(prop)
        try:
            self._cache.AddProperty(_HEADING)
            self._headings = True
        except Exception:
            self._headings = False
        self._clickable_view = uia.ControlViewCondition
        self._everything = uia.CreateTrueCondition()

    def elements(self, hwnd: int, everything: bool = False) -> list[Element]:
        """All elements of one window, in document order, from one bulk query.

        everything=True also returns the plain containers a browser hides from
        the control view (needed for reading a page).
        """
        root = self._uia.ElementFromHandle(hwnd)
        condition = self._everything if everything else self._clickable_view
        array = root.FindAllBuildCache(_SUBTREE, condition, self._cache)
        out = []
        for i in range(array.Length):
            try:
                out.append(self._element(array.GetElement(i)))
            except Exception:       # it vanished while being read
                continue
        return out

    def _element(self, item) -> Element:
        box = item.CachedBoundingRectangle
        control_type = item.CachedControlType
        value = ""
        if control_type == EDIT:
            value = _text(item.GetCachedPropertyValue(_VALUE))
        heading = False
        if self._headings:
            level = item.GetCachedPropertyValue(_HEADING)
            heading = isinstance(level, int) and _NO_HEADING < level <= _NO_HEADING + 9
        return Element(
            control_type=control_type,
            name=item.CachedName or "",
            rect=Rect(box.left, box.top, box.right - box.left, box.bottom - box.top),
            class_name=item.CachedClassName or "",
            enabled=bool(item.CachedIsEnabled),
            offscreen=bool(item.CachedIsOffscreen),
            focused=bool(item.CachedHasKeyboardFocus),
            value=value,
            heading=heading,
        )


def _text(value) -> str:
    return value if isinstance(value, str) else ""


def reader() -> Reader:
    """This thread's Reader."""
    found = getattr(_local, "reader", None)
    if found is None:
        found = _local.reader = Reader()
    return found
