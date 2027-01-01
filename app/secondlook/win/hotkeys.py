"""Developer mode: B = long blink, W = widen, claimed system-wide while it runs.

Importing this file is safe anywhere; on other systems start() does nothing.
"""
from __future__ import annotations

import logging
import sys
import threading
from typing import Callable

_NOREPEAT = 0x4000
_WM_QUIT, _WM_HOTKEY = 0x0012, 0x0312

log = logging.getLogger(__name__)


class DevKeys:
    """on_blink and on_widen are called with no arguments, on the keys' thread."""

    def __init__(self, on_blink: Callable[[], None],
                 on_widen: Callable[[], None]) -> None:
        self._actions = {1: ("B", on_blink), 2: ("W", on_widen)}
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self.failed: tuple[str, ...] = ()       # keys another program holds

    def start(self) -> bool:
        """True if both keys were claimed."""
        if sys.platform != "win32":
            return False
        if self._thread is None:
            self._ready.clear()
            self._thread = threading.Thread(target=self._run, name="devkeys",
                                            daemon=True)
            self._thread.start()
            self._ready.wait(timeout=3)
        return not self.failed

    def stop(self) -> None:
        """Give the keys back."""
        if self._thread is None:
            return
        import ctypes

        ctypes.WinDLL("user32").PostThreadMessageW(self._thread_id, _WM_QUIT, 0, 0)
        self._thread.join(timeout=3)
        self._thread = None

    def _run(self) -> None:
        import ctypes
        from ctypes import wintypes as wt

        user32 = ctypes.WinDLL("user32")
        message = wt.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)   # make the queue
        self._thread_id = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        claimed, failed = [], []
        for number, (key, _) in self._actions.items():
            if user32.RegisterHotKey(None, number, _NOREPEAT, ord(key)):
                claimed.append(number)
            else:
                failed.append(key)
                log.warning("the %s key is already taken", key)
        self.failed = tuple(failed)
        self._ready.set()
        try:
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == _WM_HOTKEY and message.wParam in self._actions:
                    try:
                        self._actions[message.wParam][1]()
                    except Exception:
                        log.exception("key action failed")
        finally:
            for number in claimed:
                user32.UnregisterHotKey(None, number)
