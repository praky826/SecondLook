"""Developer input: the mouse is the gaze; blink() and widen() come from two keys."""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from ..contracts import Blink, Emit, EyeStatus, Gaze, Point, SetupResult, Widen

log = logging.getLogger(__name__)

POLL_SECONDS = 1 / 30
STATUS_SECONDS = 0.2


class DevSource:
    """An InputSource without a camera.

    position() returns the mouse position in physical pixels (or None). It is
    called from this source's own thread, so it must be safe to call there.
    """

    def __init__(self, position: Callable[[], Point | None]) -> None:
        self._position = position
        self._emit: Emit | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self, emit: Emit) -> None:
        if self._thread is not None:
            return
        self._emit = emit
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(emit, self._stop),
                                        name="dev-input", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)
        self._thread = self._emit = None

    def blink(self) -> None:
        """A long blink that began now: it clicks what is glowing now."""
        if self._emit is not None:
            now = time.monotonic()
            self._emit(Blink(now, now))

    def widen(self) -> None:
        if self._emit is not None:
            self._emit(Widen(time.monotonic()))

    def set_options(self, blink_seconds: float, widen_factor: float) -> None:
        pass

    def calibrated(self) -> bool:
        return True

    def begin_setup(self) -> None:
        pass

    def begin_sample(self, kind: str, point: Point | None = None) -> None:
        pass

    def end_sample(self) -> bool:
        return True

    def finish_setup(self) -> SetupResult:
        return SetupResult(True, True, "")

    def fix_offset(self, point: Point, began: float) -> bool:
        return True

    def learn(self, point: Point, began: float, corrected: bool) -> None:
        pass

    def _run(self, emit: Emit, stop: threading.Event) -> None:
        last_status = float("-inf")
        while not stop.is_set():
            now = time.monotonic()
            # Status first: it must keep coming even if the mouse cannot be read.
            try:
                if now - last_status >= STATUS_SECONDS:
                    last_status = now
                    emit(EyeStatus(now, True, True, True, False, False, ""))
                point = self._position()
                if point is not None:
                    emit(Gaze(float(point[0]), float(point[1]), now))
            except Exception:  # keep the keys and the mouse working
                log.exception("developer input")
            stop.wait(POLL_SECONDS)
