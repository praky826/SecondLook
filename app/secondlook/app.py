"""Puts the parts together and runs them.

Threads: the input source, the scanner and four workers only put things in
queues. The engine and Qt are used on the main thread alone, 30 times a second.
"""
from __future__ import annotations

import argparse
import dataclasses
import logging
import queue
import re
import signal
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QLockFile, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from . import paths
from .config import T, Settings
from .contracts import Event, Point, Screen, Target
from .core.engine import Engine
from .mail.reply_flow import ReplyFlow
from .metrics import Metrics
from .screens.first_run import FirstRun, SetupGame
from .screens.one_dot import OneDot
from .screens.settings import SettingsScreen
from .ui import tray

log = logging.getLogger(__name__)

WORKERS = 4
STOP_SECONDS = 1.8          # Ctrl+C and closing must finish within 2 s
ERROR_LOG = "error.log"
HELPER_SECONDS = 15.0       # windows are not lifted this long after the taskbar

NOT_WINDOWS = ("SecondLook controls Windows, and this computer is not running it.\n"
               "To try it here, use the made-up desktop: python -m secondlook --dev --fake")
ALREADY = "SecondLook is already running."
PROBLEM = ("SecondLook hit a problem and has stopped. Your mouse and keyboard work "
           "as usual.")
FINISH_SETUP = "Finish setup first."
KEYS_TAKEN = "Another program holds the B or W key."


class CannotRun(RuntimeError):
    """This computer cannot do what was asked; the text says why."""


def write_error(error: BaseException) -> Path | None:
    """Note what failed and where: no messages, so no screen or mail text."""
    where = "".join(f"  {Path(f.filename).name}:{f.lineno} in {f.name}\n"
                    for f in traceback.extract_tb(error.__traceback__))
    try:
        target = paths.data_dir() / ERROR_LOG
        with open(target, "a", encoding="utf-8") as out:
            out.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {type(error).__name__}\n{where}")
    except OSError:
        return None
    return target


class Workers:
    """Runs slow work on four daemon threads; results wait in a queue.

    Daemon threads, so an AI request still on its way never delays closing.
    """

    def __init__(self, count: int = WORKERS) -> None:
        self.results: queue.SimpleQueue = queue.SimpleQueue()
        self._jobs: queue.SimpleQueue = queue.SimpleQueue()
        self._count = count
        self._threads: list[threading.Thread] = []

    def __call__(self, work: Callable[[], Any], done: Callable[[Any], None],
                 failed: Callable[[Exception], None] | None = None) -> None:
        if not self._threads:
            self._threads = [threading.Thread(target=self._loop, name=f"worker-{i}",
                                              daemon=True) for i in range(self._count)]
            for thread in self._threads:
                thread.start()
        self._jobs.put((work, done, failed))

    def stop(self) -> None:
        for _ in self._threads:
            self._jobs.put(None)
        self._threads = []

    def _loop(self) -> None:
        while (job := self._jobs.get()) is not None:
            work, done, failed = job
            try:
                result = work()
            except Exception as error:
                self.results.put((failed or _reraise, error))
            else:
                self.results.put((done, result))


def _reraise(error: Exception) -> None:
    raise error


class App:
    """One running SecondLook. build() makes it; run() shows it."""

    def __init__(self, args: argparse.Namespace, first_screen: Screen | None = None) -> None:
        fake = args.fake
        if not fake and sys.platform != "win32":
            raise CannotRun(NOT_WINDOWS)
        self.args = args
        self.first_screen = first_screen
        self.qt = QApplication.instance() or QApplication(sys.argv[:1])
        self.qt.setQuitOnLastWindowClosed(False)
        self._events: queue.SimpleQueue = queue.SimpleQueue()
        self._workers = Workers()
        self._pointer: Point | None = None      # replaced whole, read by DevSource
        self._keys: Any = None
        self._lock: QLockFile | None = None
        self._started = False
        self.failed = False
        self._tray: tray.Tray | None = None
        self._up: dict[str, Screen] = {}        # screens that must not be opened twice
        self._helper_until = 0.0

        if fake:
            from .fake.desktop import FakeDesktop
            self.desktop: Any = FakeDesktop()
        else:
            from .win.desktop import WindowsDesktop
            self.desktop = WindowsDesktop()
        if args.dev:
            from .input.dev import DevSource
            self.source: Any = DevSource(lambda: self._pointer)
        else:
            from .input.webcam import WebcamSource
            self.source = WebcamSource(learning=not args.no_learning)

        self.settings = Settings.load()
        self.metrics = Metrics(learning=not args.no_learning)
        self.engine = Engine(self.desktop, self.source, self.settings, self._workers,
                             self.metrics.log, time.monotonic)
        if fake:
            from .fake.window import FakeWindow
            self.overlay: Any = FakeWindow(
                self.desktop, self.qt.quit,
                self.source.blink if args.dev else None,
                self.source.widen if args.dev else None)
        else:
            from .ui.overlay import Overlay
            self.overlay = Overlay(self.desktop.size())
        self.overlay.on_mouse = self.engine.select

        self.flow = ReplyFlow(self.engine, self._open_keyboard)
        self.engine.before_click(self._before_click)
        self.engine.after_click(self._after_click)
        self.engine.offer_one_dot = self._offer_one_dot
        self.engine.offer_setup = self._offer_setup
        self.engine.open_settings = self._open_settings

        self._timer = QTimer()
        self._timer.timeout.connect(self.step)

    # --- running --------------------------------------------------------------

    def emit(self, event: Event) -> None:
        """An input event, from any thread."""
        self._events.put(event)

    def start(self) -> bool:
        """Start the threads and open the first screen. False: already running."""
        self._lock = QLockFile(str(paths.data_dir() / "secondlook.lock"))
        self._lock.setStaleLockTime(0)          # stale only if its program is gone
        if not self._lock.tryLock(100):
            self._lock = None
            return False
        self._started = True
        if self.args.fake and not self.args.dev:
            self.overlay.showFullScreen()       # webcam gaze is in screen pixels
        elif self.args.fake:
            self.overlay.show()
        self.desktop.start()
        self.source.set_options(self.settings.blink_seconds, self.settings.widen_factor)
        self.source.start(self.emit)
        if self.args.dev and sys.platform == "win32":
            from .win.hotkeys import DevKeys
            self._keys = DevKeys(self.source.blink, self.source.widen)
            if self._keys.start():
                if self.args.fake:              # or each press would count twice
                    self.overlay.on_blink = self.overlay.on_widen = None
            else:
                self.engine.say(KEYS_TAKEN)
        self._open_first()
        self._start_tray()
        self._timer.start(round(1000 / T.ticks_per_second))
        return True

    def step(self) -> None:
        """One turn of the main loop: events, worker results, tick, draw."""
        if self.failed:
            return
        try:
            self._pointer = self._read_pointer()
            for _ in range(self._events.qsize()):
                self.engine.handle(self._events.get())
            for _ in range(self._workers.results.qsize()):
                callback, value = self._workers.results.get()
                callback(value)
            frame = self.engine.tick()
            if not (self.args.show_gaze or self.args.dev):
                frame = dataclasses.replace(frame, gaze=None)
            self.overlay.show_frame(frame, self.settings)
            if self._tray is not None:
                self._tray.set_paused(frame.paused)
                self._make_way()
        except Exception as error:
            self.crash(error)

    def stop(self) -> None:
        """Free the screen first, then stop every thread. Safe to call twice."""
        if not self._started:
            return
        self._started = False
        self._timer.stop()
        if self._tray is not None:
            _quietly(self._tray.close)
            self._tray = None
        _quietly(self.overlay.close)
        self._workers.stop()
        parts = [self.source.stop, self.desktop.stop]
        if self._keys is not None:
            parts.insert(0, self._keys.stop)
        threads = [threading.Thread(target=_quietly, args=(part,), daemon=True)
                   for part in parts]
        for thread in threads:
            thread.start()
        deadline = time.monotonic() + STOP_SECONDS
        for thread in threads:
            thread.join(max(0.0, deadline - time.monotonic()))
        if self._lock is not None:
            self._lock.unlock()

    def run(self) -> int:
        previous_hook = sys.excepthook
        sys.excepthook = lambda kind, error, trace: self.crash(error.with_traceback(trace))
        previous_signal = signal.signal(signal.SIGINT, lambda *_: self.qt.quit())
        try:
            try:
                if not self.start():
                    print(ALREADY)
                    _message(ALREADY)
                    return 1
            except Exception as error:
                self.crash(error)
            self.qt.exec()
        finally:
            self.stop()
            sys.excepthook = previous_hook
            signal.signal(signal.SIGINT, previous_signal)
        return 1 if self.failed else 0

    def crash(self, error: BaseException) -> None:
        """An unexpected error: log it, give the screen back, say so, quit."""
        if self.failed:
            return
        self.failed = True
        where = write_error(error)
        self.stop()
        text = PROBLEM + (f"\nDetails: {where}" if where else "")
        print(text, file=sys.stderr)

        def tell() -> None:             # not from inside a paint or mouse event
            _message(text)
            self.qt.quit()

        QTimer.singleShot(0, tell)

    def _read_pointer(self) -> Point | None:
        """The mouse in physical pixels, for developer mode."""
        if not self.args.dev:
            return None
        if self.args.fake:
            return self.overlay.pointer()
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return None
        at = QCursor.pos() - screen.geometry().topLeft()
        ratio = screen.devicePixelRatio()
        return (at.x() * ratio, at.y() * ratio)

    # --- the screens ----------------------------------------------------------

    def _open_first(self) -> None:
        webcam = not self.args.dev
        screen = self.first_screen
        if screen is None:
            if not self.settings.first_run_done:
                screen = FirstRun(lambda: None)
            elif webcam and self.source.calibrated():
                screen = self._one_dot()
            elif webcam:    # first run was done without a camera, or the screen changed
                screen = SetupGame(lambda: None)
        if isinstance(screen, (FirstRun, SetupGame)):
            self._open_once("setup", screen)
        elif screen is not None:
            self.engine.open(screen)

    def _open_once(self, name: str, screen: Screen) -> None:
        """Open a screen and remember it until it closes."""
        if name in self._up:
            return
        screen.on_close = lambda: self._up.pop(name, None)
        self._up[name] = screen
        self.engine.open(screen)

    def _one_dot(self) -> OneDot:
        return OneDot(lambda: self.engine.say("Aim corrected."),
                      lambda: self.engine.say("Could not correct the aim."))

    def _offer_one_dot(self) -> None:
        self.engine.open(self._one_dot())

    def _offer_setup(self) -> None:
        """The setup game: offered after misses, or "Redo setup"."""
        if "setup" in self._up:
            return
        if "settings" in self._up:
            self.engine.close(self._up["settings"])
        self._open_once("setup", SetupGame(lambda: None))

    def _open_settings(self) -> None:
        if "setup" in self._up:             # it would spoil the measuring
            self.engine.say(FINISH_SETUP)
            return
        self._open_once("settings", SettingsScreen(self._offer_setup))

    # --- the helper's tray icon -----------------------------------------------

    def _start_tray(self) -> None:
        # At sign-in the tray may not be ready yet; on Windows Qt adds it later.
        if not (tray.available() or sys.platform == "win32"):
            return
        self._tray = tray.Tray(self._open_settings, self.engine.toggle_pause,
                               self._offer_setup, self.quit)
        self._tray.show()
        window = getattr(self.overlay, "screen_window", None)   # not with --fake
        if window is not None:
            tray.uncover_taskbar(window)

    def _make_way(self) -> None:
        """While a helper uses the taskbar or our menu, stop lifting our windows
        above everything, or they would cover the menu and the hidden icons."""
        raiser = getattr(self.overlay, "_raiser", None)         # not with --fake
        if raiser is None:
            return
        now = time.monotonic()
        if self._tray.menu_open() or tray.on_taskbar():
            self._helper_until = now + HELPER_SECONDS
        if now < self._helper_until:
            raiser.stop()
        elif not raiser.isActive():
            raiser.start()

    def quit(self) -> None:
        """Leave at once; run() then frees the screen and stops the threads."""
        self.qt.exit(0)

    def _before_click(self, target: Target) -> bool:
        if not self.flow.handles(target):
            return False
        self.flow.start()
        return True

    def _after_click(self, target: Target) -> None:
        """A text field, or Rename in a right-click menu, opens the keyboard."""
        rename = (re.match(r"rename\b", target.name.strip(), re.IGNORECASE) is not None
                  and (target.role == "menuitem" or self.desktop.snapshot().menu_open))
        if not rename and target.role != "edit":
            return

        def done(text: str) -> None:
            if not text:
                return
            self.desktop.type_text(text)
            if rename:
                self.desktop.press_enter()
            self.desktop.refresh()

        self._open_keyboard("", done, lambda: None)

    def _open_keyboard(self, text: str, on_done: Callable[[str], None],
                       on_close: Callable[[], None]) -> None:
        from .screens.keyboard import Keyboard
        self.engine.open(Keyboard(text, on_done, on_close))


def _quietly(part: Callable[[], Any]) -> None:
    try:
        part()
    except Exception as error:
        log.warning("could not stop: %s", type(error).__name__)


def _message(text: str) -> None:
    """A plain message box on top, where there is a real screen."""
    if QGuiApplication.platformName() in ("offscreen", "minimal"):
        return
    box = QMessageBox(QMessageBox.Icon.Warning, "SecondLook", text)
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    box.exec()


def build(args: argparse.Namespace, first_screen: Screen | None = None) -> App:
    """args as from __main__.parse_args. first_screen replaces the usual first one."""
    return App(args, first_screen)
