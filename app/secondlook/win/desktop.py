"""WindowsDesktop: the real-Windows Desktop adapter.

A scanner thread reads the open menus, the window in front, the desktop icons
and the taskbar about every 0.4 s; snapshot() returns the last result at once.
Importing this file is safe anywhere.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

from ..contracts import Page, PageNode, Point, Snapshot
from . import actions, filters, uia, windows

SCAN_SECONDS = 0.4      # from the start of one scan to the start of the next
REFRESH_DELAY = 0.15    # after refresh(): give Windows time to redraw
MIN_GAP = 0.1           # rest between scans even when they are slow

log = logging.getLogger(__name__)

EMPTY = Snapshot(targets=(), title="", process="", window_rect=None,
                 menu_open=False, taken_at=0.0, scan_ms=0.0)


@dataclass(frozen=True)
class RootReport:
    """What one scanned window gave, for the checking tool."""

    kind: str           # "popup", "front", "taskbar" or "desktop"
    process: str
    class_name: str
    found: int          # clickable elements, before duplicates are removed
    ms: float
    error: str = ""     # type of the error if the window was skipped


def scan(reader, keeper: filters.IdKeeper) -> tuple[Snapshot, list[RootReport]]:
    """One scan. reader belongs to the calling thread."""
    began = time.monotonic()
    screen = windows.screen_size()
    listed = windows.list_windows()
    front, popups = windows.pick_roots(listed, windows.foreground())

    # (kind, window, handle to scan), front-most first
    roots = [("popup", w, w.hwnd) for w in popups]
    if front is not None and front.class_name not in (
            *windows.DESKTOP_CLASSES, windows.TASKBAR_CLASS):
        roots.append(("front", front, front.hwnd))
    roots += [("taskbar", w, w.hwnd) for w in listed
              if w.class_name == windows.TASKBAR_CLASS]
    icons = windows.desktop_icons(listed)
    if icons is not None:
        roots.append(("desktop", *icons))

    found, reports, menu_open = [], [], False
    for kind, window, handle in roots:
        start = time.monotonic()
        try:
            items = filters.candidates(
                reader.elements(handle), screen, window.rect,
                windows.covers_for(listed, window.hwnd), scope=window.hwnd,
                open_by_double_click=(kind == "desktop" or
                                      window.class_name == windows.EXPLORER_CLASS))
        except Exception as error:      # this window only is skipped
            reports.append(RootReport(kind, window.process, window.class_name, 0,
                                      (time.monotonic() - start) * 1000,
                                      type(error).__name__))
            continue
        if window.class_name == "#32768" or (
                (kind == "popup" or window.class_name in windows.MENU_CLASSES)
                and any(t.role == "menuitem" for _, t in items)):
            menu_open = True
        found += items
        reports.append(RootReport(kind, window.process, window.class_name,
                                  len(items), (time.monotonic() - start) * 1000))

    targets = keeper.assign(filters.drop_duplicates(filters.drop_cells(found)))
    ended = time.monotonic()
    snapshot = Snapshot(
        targets=targets,
        title=front.title if front else "",
        process=front.process if front else "",
        window_rect=front.rect if front else None,
        menu_open=menu_open, taken_at=ended, scan_ms=(ended - began) * 1000)
    return snapshot, reports


def read_front_page(reader) -> Page:
    """The window in front, element by element, in document order."""
    listed = windows.list_windows()
    front, _ = windows.pick_roots(listed, windows.foreground())
    if front is None:
        return Page(title="", process="", nodes=())
    nodes = tuple(
        PageNode(role=filters.page_role(e.control_type, e.heading), name=e.name,
                 value=e.value, class_name=e.class_name, rect=e.rect,
                 focused=e.focused)
        for e in reader.elements(front.hwnd, everything=True))
    return Page(title=front.title, process=front.process, nodes=nodes)


class WindowsDesktop:
    """The Desktop interface of contracts.py on real Windows."""

    def __init__(self) -> None:
        self._snapshot = EMPTY
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._scanning = True
        self._last_error = ""

    def size(self) -> tuple[int, int]:
        return windows.screen_size()

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stop,),
                                        name="scanner", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

    def set_scanning(self, on: bool) -> None:
        self._scanning = on
        if on:
            self._wake.set()

    def snapshot(self) -> Snapshot:
        return self._snapshot

    def refresh(self) -> None:
        self._wake.set()

    def click(self, p: Point, double: bool = False) -> None:
        actions.click(p, double)
        self.refresh()

    def right_click(self, p: Point) -> None:
        actions.right_click(p)
        self.refresh()

    def scroll(self, p: Point, steps: int) -> None:
        actions.scroll(p, steps)
        self.refresh()

    def back(self) -> None:
        actions.back()
        self.refresh()

    def escape(self) -> None:
        actions.escape()
        self.refresh()

    def press_enter(self) -> None:
        actions.press_enter()
        self.refresh()

    def type_text(self, text: str) -> None:
        actions.type_text(text)
        self.refresh()

    def read_page(self) -> Page:
        return read_front_page(uia.reader())

    def _run(self, stop: threading.Event) -> None:
        keeper = filters.IdKeeper()
        while not stop.is_set():
            began = time.monotonic()
            if self._scanning:
                try:
                    self._snapshot, _ = scan(uia.reader(), keeper)
                    self._last_error = ""
                except Exception as error:      # keep the last result, try again
                    name = type(error).__name__
                    if name != self._last_error:    # no screen text in the log
                        log.warning("scan failed: %s", name)
                        self._last_error = name
            stop.wait(MIN_GAP)
            rest = SCAN_SECONDS - (time.monotonic() - began)
            if self._wake.wait(max(rest, 0.0)):
                self._wake.clear()
                stop.wait(REFRESH_DELAY)
