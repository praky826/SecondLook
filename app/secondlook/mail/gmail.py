"""Reading Gmail in Chrome from a Page, and typing a draft into its reply box.

Gmail's class names ("a3s" mail body, "hP" subject, "Am" reply box) are used
where Chrome shows them. Nothing here clicks Send.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable

from ..contracts import Desktop, Page, PageNode, Point, Rect

MAX_MAIL_CHARS = 6000
SETTLE_SECONDS = 0.3
FOCUS_SECONDS = 4.0
SAVED_SECONDS = 6.0
POLL_SECONDS = 0.25

# Results of insert_draft.
SAVED = "saved"             # typed and Gmail showed "Draft saved"
TYPED = "typed"             # typing started, "Draft saved" was not seen
NOT_GMAIL = "not_gmail"     # nothing typed: Gmail is not in front
NO_REPLY = "no_reply"       # nothing typed: no reply box and no Reply button
NO_FOCUS = "no_focus"       # nothing typed: the box never had the keyboard

_TITLE = re.compile(
    r"^(?P<subject>.*) - [^\s@]+@[^\s@]+ - Gmail(?: - Google Chrome)?(?: - .*)?$")


def is_gmail(window) -> bool:
    """window is a Page or a Snapshot (anything with title and process)."""
    return window.process.lower() == "chrome.exe" and bool(_TITLE.match(window.title))


def subject(page) -> str:
    """The first part of the window title: the open mail's subject."""
    match = _TITLE.match(page.title)
    return match.group("subject") if match else ""


def _classes(node: PageNode) -> set[str]:
    return set(node.class_name.split())


def _is_reply_box(node: PageNode) -> bool:
    classes = _classes(node)
    return node.role in ("edit", "document", "group") and (
        (node.role == "edit" and node.name.strip() == "Message Body")
        or {"Am", "editable"} <= classes)


def _bodies(page: Page) -> list[int]:
    return [i for i, n in enumerate(page.nodes)
            if "a3s" in _classes(n) and n.rect.w > 0 and n.rect.h > 0]


def _inside(node: PageNode, box: Rect) -> bool:
    return box.contains(node.rect.centre)


def _join(nodes: list[PageNode]) -> str:
    lines: list[str] = []
    for node in nodes:
        text = node.name.strip()
        # A link and the text inside it say the same thing.
        if node.role in ("text", "link") and text and (not lines or lines[-1] != text):
            lines.append(text)
    return "\n".join(lines)[:MAX_MAIL_CHARS]


def mail_text(page: Page) -> str:
    """The open (newest expanded) mail's text, or "" if no mail is open."""
    if not is_gmail(page):
        return ""
    nodes = page.nodes
    bodies = _bodies(page)
    if bodies:
        start = bodies[-1]
        body = nodes[start]
        text = _join([n for n in nodes[start + 1:] if _inside(n, body.rect)])
        return text or (body.value or body.name).strip()[:MAX_MAIL_CHARS]
    # No class names: what follows the subject heading, in its column.
    title = subject(page)
    for i, node in enumerate(nodes):
        if node.role in ("heading", "text") and (
                "hP" in _classes(node) or node.name.strip() == title):
            after = []
            for other in nodes[i + 1:]:
                if _is_reply_box(other) or (other.role in ("button", "link")
                                            and other.name.strip() == "Reply"
                                            and other.rect.y > node.rect.bottom + 60):
                    break
                if other.rect.x >= node.rect.x - 80 and other.rect.y >= node.rect.bottom:
                    after.append(other)
            return _join(after)
    return ""


def reply_button(page: Page, size: tuple[int, int] | None = None) -> PageNode | None:
    """The last button or link named exactly Reply that is on the screen."""
    found = None
    for node in page.nodes:
        if (node.role in ("button", "link") and node.name.strip() == "Reply"
                and node.rect.w > 0 and node.rect.h > 0
                and (size is None or Rect(0, 0, *size).contains(node.rect.centre))
                and not any(_inside(node, page.nodes[i].rect) for i in _bodies(page))):
            found = node
    return found


def reply_box(page: Page) -> PageNode | None:
    boxes = [n for n in page.nodes
             if _is_reply_box(n) and n.rect.w > 0 and n.rect.h > 0]
    return boxes[-1] if boxes else None


def draft_saved(page: Page) -> bool:
    """Gmail's own "Draft saved", not those words inside a mail or the box."""
    covered = [page.nodes[i].rect for i in _bodies(page)]
    box = reply_box(page)
    if box is not None:
        covered.append(box.rect)
    return any(n.role == "text" and n.name.strip() == "Draft saved"
               and not any(_inside(n, r) for r in covered) for n in page.nodes)


def _end_point(page: Page, box: PageNode, size: tuple[int, int]) -> Point | None:
    """A point low and right inside the box, where a click puts the caret at the
    end. Never on a button or link (Gmail's toolbar can lie over the box)."""
    screen = Rect(0, 0, *size)
    r = box.rect
    bottom = min(r.bottom, size[1])
    blocked = [n.rect for n in page.nodes
               if n.role in ("button", "link", "menuitem", "toolbar")]
    for up in (8, 40, 80, 120):
        p = (min(r.right, size[0]) - 8, bottom - up)
        if r.contains(p) and screen.contains(p) and not any(
                b.contains(p) for b in blocked):
            return p
    return None


def _wait(desktop: Desktop, found: Callable[[Page], bool], seconds: float,
          sleep: Callable[[float], None], clock: Callable[[], float]) -> Page | None:
    end = clock() + seconds
    while True:
        page = desktop.read_page()
        if found(page):
            return page
        if clock() >= end:
            return None
        sleep(POLL_SECONDS)


def insert_draft(desktop: Desktop, text: str,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic) -> str:
    """Put text into Gmail's reply box. Slow: call through Ctx.run."""
    sleep(SETTLE_SECONDS)          # let our own screen disappear
    page = desktop.read_page()
    if not is_gmail(page):
        return NOT_GMAIL
    box = reply_box(page)
    was_open = box is not None
    if not was_open:
        button = reply_button(page, desktop.size())
        if button is None:
            return NO_REPLY
        desktop.click(button.rect.centre)
        page = _wait(desktop, lambda p: reply_box(p) is not None, FOCUS_SECONDS,
                     sleep, clock)
        if page is None:
            return NO_FOCUS
        box = reply_box(page)
    # Keep what is already there: put the caret after it.
    if was_open or box.value.strip():
        point = _end_point(page, box, desktop.size())
        if point is None:
            return NO_FOCUS
        desktop.click(point)

    def focused(p: Page) -> bool:
        current = reply_box(p)
        return is_gmail(p) and current is not None and current.focused

    if _wait(desktop, focused, FOCUS_SECONDS, sleep, clock) is None:
        return NO_FOCUS
    # From here some or all of the words may be in the box. An error must not
    # look like "nothing was typed", or Done would type them a second time.
    try:
        desktop.type_text(text)
        saved = _wait(desktop, draft_saved, SAVED_SECONDS, sleep, clock) is not None
    except Exception:
        return TYPED
    return SAVED if saved else TYPED
