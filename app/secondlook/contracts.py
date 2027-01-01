"""The interfaces every part of SecondLook shares (plan section 4).

All positions are physical pixels on the primary screen. Only ``ui/`` converts
to Qt's logical units. All times are ``time.monotonic()`` seconds.

This module is plain Python: no Qt, no Windows code, no camera code.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Protocol, runtime_checkable

Point = tuple[float, float]

# Values of Target.role.
TARGET_ROLES = ("button", "link", "edit", "listitem", "menuitem", "row", "tab",
                "checkbox", "other")
# Values of PageNode.role: the Target roles plus the things that are only read.
# From Windows UI Automation control types: Hyperlink -> "link",
# DataItem -> "row", TabItem -> "tab", anything not listed -> "other".
PAGE_ROLES = TARGET_ROLES + ("text", "document", "group", "pane", "window",
                             "list", "toolbar", "table", "image", "heading")
# Values of Target.origin.
TARGET_ORIGINS = ("windows", "side", "screen")
# Values of Button.kind.
BUTTON_KINDS = ("normal", "primary", "key", "row", "danger", "side")
# Values of Frame.flash (None means no flash).
FLASH_BLINK = "green"
FLASH_WIDEN = "orange"


# --- geometry ----------------------------------------------------------------

@dataclass(frozen=True)
class Rect:
    """A box: left, top, width, height."""

    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    @property
    def centre(self) -> Point:
        return (self.cx, self.cy)

    def contains(self, p: Point) -> bool:
        """True if p is inside. The right and bottom edges are outside."""
        return self.x <= p[0] < self.right and self.y <= p[1] < self.bottom

    def distance(self, p: Point) -> float:
        """Distance from p to the nearest edge; 0 inside the box."""
        dx = max(self.x - p[0], 0, p[0] - self.right)
        dy = max(self.y - p[1], 0, p[1] - self.bottom)
        return math.hypot(dx, dy)


@dataclass(frozen=True)
class Zoom:
    """A magnified view around (cx, cy): p' = c + (p - c) * factor."""

    cx: float
    cy: float
    factor: float = 1.7

    def to_screen(self, rect: Rect) -> Rect:
        """Where a real box appears on screen while zoomed."""
        return Rect(self.cx + (rect.x - self.cx) * self.factor,
                    self.cy + (rect.y - self.cy) * self.factor,
                    rect.w * self.factor, rect.h * self.factor)

    def from_screen(self, p: Point) -> Point:
        """The real point shown at screen point p while zoomed."""
        return (self.cx + (p[0] - self.cx) / self.factor,
                self.cy + (p[1] - self.cy) / self.factor)


# --- what is on the screen ---------------------------------------------------

@dataclass(frozen=True)
class Target:
    """Something clickable."""

    id: str                     # stable between scans
    name: str
    rect: Rect
    role: str                   # one of TARGET_ROLES
    origin: str = "windows"     # one of TARGET_ORIGINS
    double_click: bool = False  # desktop and Explorer icons


@dataclass(frozen=True)
class Snapshot:
    """The result of one finished scan."""

    targets: tuple[Target, ...]
    title: str                  # title of the window in front
    process: str                # its program file, for example "chrome.exe"
    window_rect: Rect | None
    menu_open: bool
    taken_at: float
    scan_ms: float


@dataclass(frozen=True)
class PageNode:
    """One element of the window in front, as read by Desktop.read_page."""

    role: str                   # one of PAGE_ROLES
    name: str                   # for a "text" node, the text itself
    value: str                  # content of an edit box, else ""
    class_name: str             # in Chrome, the HTML class attribute
    rect: Rect
    focused: bool


@dataclass(frozen=True)
class Page:
    title: str
    process: str
    nodes: tuple[PageNode, ...]  # in document order


# --- events from the input layer ---------------------------------------------

@dataclass(frozen=True)
class Gaze:
    """Where the user is looking."""

    x: float
    y: float
    t: float


@dataclass(frozen=True)
class Blink:
    """A long blink."""

    t: float                    # when it counted
    began: float                # when the eyes closed


@dataclass(frozen=True)
class Widen:
    """Eyes held wide: "no, next one"."""

    t: float


@dataclass(frozen=True)
class EyeStatus:
    """How well the eyes can be seen right now."""

    t: float
    face: bool                  # a face is in the picture
    bright: bool                # the picture is light enough
    eyes: bool                  # the eyes can be measured
    turned: bool                # head turned: eye actions are paused
    moved: bool                 # sitting differently from setup
    note: str                   # plain words for the user


Event = Gaze | Blink | Widen | EyeStatus
Emit = Callable[[Event], None]


@dataclass(frozen=True)
class SetupResult:
    ok: bool
    widen_ok: bool
    note: str


# --- the two adapters --------------------------------------------------------

@runtime_checkable
class InputSource(Protocol):
    """Webcam or developer mode."""

    def start(self, emit: Emit) -> None:
        """Begin sending events. emit may be called from any thread."""

    def stop(self) -> None: ...

    def set_options(self, blink_seconds: float, widen_factor: float) -> None: ...

    def calibrated(self) -> bool: ...

    def begin_setup(self) -> None: ...

    def begin_sample(self, kind: str, point: Point | None = None) -> None:
        """Start measuring. kind is "dot" (with its point) or "wide"."""

    def end_sample(self) -> bool:
        """False: too few good frames, repeat this one."""

    def finish_setup(self) -> SetupResult:
        """Fit from the samples and save the numbers."""

    def fix_offset(self, point: Point, began: float) -> bool:
        """One-dot fix from the frames just before the blink that began then."""

    def learn(self, point: Point, began: float, corrected: bool) -> None:
        """The user was looking at point when the blink began."""


@runtime_checkable
class Desktop(Protocol):
    """Real Windows or the made-up desktop."""

    def size(self) -> tuple[int, int]: ...

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def set_scanning(self, on: bool) -> None: ...

    def snapshot(self) -> Snapshot:
        """The latest finished scan. Returns at once."""

    def refresh(self) -> None:
        """Ask for a scan soon."""

    def click(self, p: Point, double: bool = False) -> None: ...

    def right_click(self, p: Point) -> None: ...

    def scroll(self, p: Point, steps: int) -> None:
        """Turn the wheel over p by steps notches. + is up."""

    def back(self) -> None: ...

    def escape(self) -> None: ...

    def press_enter(self) -> None: ...

    def type_text(self, text: str) -> None:
        """Type into the focused field. Control characters become spaces."""

    def read_page(self) -> Page:
        """Read the window in front. Slow: call only through Ctx.run."""


# --- what screens and the engine show ----------------------------------------

@dataclass(frozen=True)
class Button:
    id: str
    label: str
    rect: Rect
    kind: str = "normal"        # one of BUTTON_KINDS
    value: str = ""             # shown beside the label, for settings rows
    on: bool = False            # drawn as switched on


@dataclass(frozen=True)
class Text:
    text: str
    rect: Rect
    size: int = 32
    align: str = "center"       # "left", "center" or "right"
    soft: bool = False          # quieter colour


@dataclass(frozen=True)
class View:
    buttons: tuple[Button, ...] = ()
    texts: tuple[Text, ...] = ()
    full: bool = True           # covers the screen and hides the side bar
    dot: Point | None = None    # a dot to look at


@dataclass(frozen=True)
class Frame:
    """Everything to draw for one tick. The overlay decides nothing."""

    glow: Rect | None           # where to draw, already magnified when zoomed
    side: tuple[Button, ...]    # the side bar; empty when hidden
    view: View | None           # a full screen (View.full is True)
    popup: View | None          # a card over the desktop (View.full is False)
    flash: str | None           # FLASH_BLINK, FLASH_WIDEN or None
    zoom: Zoom | None
    message: str                # "" when there is nothing to say
    gaze: Point | None          # gaze estimate; the app drops it if no ring is wanted
    paused: bool


class Screen:
    """Base class for SecondLook's own screens. Every method is optional."""

    def on_open(self, ctx: Ctx) -> None:
        pass

    def on_close(self) -> None:
        pass

    def view(self, w: int, h: int) -> View:
        """What to show on a screen of w by h physical pixels."""
        return View()

    def on_select(self, button_id: str) -> None:
        """A button of this screen was chosen."""

    def on_blink(self, blink: Blink) -> bool:
        """True = handled. Used when there is no gaze yet."""
        return False

    def on_widen(self, button_id: str | None) -> bool:
        """button_id is the glowing button. True = handled, else next candidate."""
        return False

    def on_status(self, status: EyeStatus) -> None:
        pass

    def on_gaze(self, gaze: Gaze) -> None:
        pass

    def on_tick(self, now: float) -> None:
        pass


# --- what the engine gives to screens ----------------------------------------

class Run(Protocol):
    """Do work() on another thread; call done(result) or failed(error) later,
    on the engine's thread."""

    def __call__(self, work: Callable[[], Any], done: Callable[[Any], None],
                 failed: Callable[[Exception], None] | None = None) -> None: ...


class Log(Protocol):
    """Record an event. Names and numbers only, never text from the screen."""

    def __call__(self, event: str, **numbers: float) -> None: ...


Clock = Callable[[], float]


class Ctx(Protocol):
    """The engine implements this and passes itself to screens."""

    desktop: Desktop
    source: InputSource
    settings: Any               # config.Settings

    def open(self, screen: Screen) -> None: ...

    def close(self, screen: Screen) -> None: ...

    def say(self, message: str) -> None: ...

    def confirm(self, question: str, action: Callable[[], None]) -> None:
        """Do action only after a second long blink on Yes; 5 s limit."""

    def run(self, work: Callable[[], Any], done: Callable[[Any], None],
            failed: Callable[[Exception], None] | None = None) -> None: ...

    def busy(self, message: str | None) -> None:
        """Text: ignore eye actions and hide screens. None: resume."""

    def log(self, event: str, **numbers: float) -> None: ...

    def now(self) -> float: ...
