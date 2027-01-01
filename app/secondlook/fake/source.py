"""An input source driven by a test: push events, then read what was asked."""
from __future__ import annotations

from ..contracts import Emit, Event, Point, SetupResult


class ScriptedSource:
    """An InputSource for tests. Set the *_result attributes to script failures."""

    def __init__(self, calibrated: bool = True) -> None:
        self.is_calibrated = calibrated
        self.emit: Emit | None = None
        self.options: tuple[float, float] | None = None     # blink_seconds, widen_factor
        self.setup_calls: list[tuple] = []                  # ("begin_setup",), ...
        self.learned: list[tuple[Point, float, bool]] = []  # point, began, corrected
        self.fixes: list[tuple[Point, float]] = []          # point, began
        self.sample_results: list[bool] = []                # used in order, then True
        self.setup_result = SetupResult(True, True, "")
        self.fix_result = True

    def push(self, event: Event) -> None:
        """Send an event, as the camera would."""
        if self.emit is None:
            raise RuntimeError("the source has not been started")
        self.emit(event)

    def start(self, emit: Emit) -> None:
        self.emit = emit

    def stop(self) -> None:
        self.emit = None

    def set_options(self, blink_seconds: float, widen_factor: float) -> None:
        self.options = (blink_seconds, widen_factor)

    def calibrated(self) -> bool:
        return self.is_calibrated

    def begin_setup(self) -> None:
        self.setup_calls.append(("begin_setup",))

    def begin_sample(self, kind: str, point: Point | None = None) -> None:
        self.setup_calls.append(("begin_sample", kind, point))

    def end_sample(self) -> bool:
        self.setup_calls.append(("end_sample",))
        return self.sample_results.pop(0) if self.sample_results else True

    def finish_setup(self) -> SetupResult:
        self.setup_calls.append(("finish_setup",))
        if self.setup_result.ok:
            self.is_calibrated = True
        return self.setup_result

    def fix_offset(self, point: Point, began: float) -> bool:
        self.fixes.append((point, began))
        return self.fix_result

    def learn(self, point: Point, began: float, corrected: bool) -> None:
        self.learned.append((point, began, corrected))
