"""Which scanned elements are clickable. Plain Python: no Windows calls.

All rectangles are physical pixels.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from ..contracts import Rect, Target

MIN_SIDE = 8                # px; anything thinner or shorter is dropped
MAX_SCREEN_SHARE = 0.4      # of the screen's area
SAME_EDGE = 6               # px; all four edges this close: the same thing
SAME_OVERLAP = 0.85         # or this much intersection over union
MOVED_PX = 40               # how far a target may move and keep its id
STAR_NAMES = ("Starred", "Not starred")     # Gmail's star, on and off

# Windows UI Automation control type ids.
BUTTON, CHECKBOX, COMBOBOX, EDIT, HYPERLINK = 50000, 50002, 50003, 50004, 50005
IMAGE, LISTITEM, LIST, MENUITEM, RADIOBUTTON = 50006, 50007, 50008, 50011, 50013
TABITEM, TEXT, TOOLBAR, TREEITEM, GROUP = 50019, 50020, 50021, 50024, 50026
DATAGRID, DATAITEM, DOCUMENT, SPLITBUTTON = 50028, 50029, 50030, 50031
WINDOW, PANE, TABLE = 50032, 50033, 50036

# Control types that can be clicked, with their Target.role.
_TARGET_ROLE = {
    BUTTON: "button", SPLITBUTTON: "button", HYPERLINK: "link", EDIT: "edit",
    LISTITEM: "listitem", MENUITEM: "menuitem", DATAITEM: "row", TABITEM: "tab",
    CHECKBOX: "checkbox", COMBOBOX: "other", RADIOBUTTON: "other",
    TREEITEM: "other",
}
# Control types that are only read (PageNode.role).
_READ_ROLE = {
    TEXT: "text", DOCUMENT: "document", GROUP: "group", PANE: "pane",
    WINDOW: "window", LIST: "list", TOOLBAR: "toolbar", TABLE: "table",
    DATAGRID: "table", IMAGE: "image",
}


@dataclass(frozen=True)
class Element:
    """One element as read from Windows."""

    control_type: int
    name: str
    rect: Rect
    class_name: str = ""
    enabled: bool = True
    offscreen: bool = False
    focused: bool = False
    value: str = ""
    heading: bool = False


def target_role(control_type: int) -> str | None:
    """The Target.role, or None if this kind of element is not clickable."""
    return _TARGET_ROLE.get(control_type)


def page_role(control_type: int, heading: bool = False) -> str:
    """The PageNode.role."""
    if heading:
        return "heading"
    return _TARGET_ROLE.get(control_type) or _READ_ROLE.get(control_type, "other")


def covered(point: tuple[float, float], covers: tuple[Rect, ...] | list[Rect]) -> bool:
    return any(r.contains(point) for r in covers)


def candidates(elements, screen: tuple[int, int], window: Rect,
               covers: tuple[Rect, ...] = (), scope: int = 0,
               open_by_double_click: bool = False) -> list[tuple[int, Target]]:
    """The clickable elements of one window, as (scope, Target) with empty ids.

    covers: the boxes of the windows further in front.
    open_by_double_click: this window's list items are desktop or Explorer icons.
    """
    elements = list(elements)       # read twice
    screen_box = Rect(0, 0, screen[0], screen[1])
    too_large = MAX_SCREEN_SHARE * screen[0] * screen[1]
    found = []
    for element in elements:
        role = target_role(element.control_type)
        box = element.rect
        if role is None or not element.enabled or element.offscreen:
            continue
        if box.w < MIN_SIDE or box.h < MIN_SIDE or box.w * box.h > too_large:
            continue
        # The click goes to the centre, so the centre must be reachable.
        if not screen_box.contains(box.centre) or not window.contains(box.centre):
            continue
        if covered(box.centre, covers):
            continue
        double = open_by_double_click and role == "listitem"
        found.append((scope, Target("", element.name.strip(), box, role,
                                    double_click=double)))
    return _one_per_mail(found, elements)


def _is_mail_row(row: Rect, class_name: str, elements) -> bool:
    """A Gmail inbox row: class zA, or a checkbox and a star control inside.
    Rows of other tables often hold links the user needs, so they do not count."""
    if "zA" in class_name.split():
        return True
    inside = [e for e in elements if _inside(e.rect, row)]
    return (any(e.control_type == CHECKBOX for e in inside)
            and any(e.name.strip() in STAR_NAMES for e in inside))


def _one_per_mail(found: list[tuple[int, Target]], elements) -> list[tuple[int, Target]]:
    """Leave out what is clickable inside a kept Gmail row, so that a mail is one
    candidate. A button or checkbox over the row's centre stays: a click on the
    row would press it, and the risk check has to see that."""
    kept = {t.rect for _, t in found if t.role == "row"}
    mails = {e.rect for e in elements
             if e.control_type == DATAITEM and e.rect in kept
             and _is_mail_row(e.rect, e.class_name, elements)}

    def hidden(t: Target) -> bool:
        if t.role == "row" and t.rect in mails:
            return False
        return any(_inside(t.rect, row)
                   and not (t.role in ("button", "checkbox")
                            and t.rect.contains(row.centre))
                   for row in mails)

    return [(s, t) for s, t in found if not hidden(t)]


def near_identical(a: Rect, b: Rect) -> bool:
    if (abs(a.x - b.x) <= SAME_EDGE and abs(a.y - b.y) <= SAME_EDGE
            and abs(a.right - b.right) <= SAME_EDGE
            and abs(a.bottom - b.bottom) <= SAME_EDGE):
        return True
    w = min(a.right, b.right) - max(a.x, b.x)
    h = min(a.bottom, b.bottom) - max(a.y, b.y)
    if w <= 0 or h <= 0:
        return False
    common = w * h
    return common / (a.w * a.h + b.w * b.h - common) > SAME_OVERLAP


def _inside(inner: Rect, outer: Rect) -> bool:
    return (inner.x >= outer.x - 2 and inner.y >= outer.y - 2
            and inner.right <= outer.right + 2 and inner.bottom <= outer.bottom + 2)


def drop_cells(found: list[tuple[int, Target]]) -> list[tuple[int, Target]]:
    """A browser reports table cells as rows too; keep only the whole row."""
    rows = [(s, t.rect) for s, t in found if t.role == "row"]

    def is_cell(scope: int, t: Target) -> bool:
        return t.role == "row" and any(
            s == scope and _inside(t.rect, r) and r.w * r.h > 1.2 * t.rect.w * t.rect.h
            for s, r in rows)

    return [(s, t) for s, t in found if not is_cell(s, t)]


def drop_duplicates(found: list[tuple[int, Target]]) -> list[tuple[int, Target]]:
    """Of near-identical boxes keep the first, or the first that has a name."""
    kept: list[tuple[int, Target]] = []
    for scope, target in found:
        for i, (_, other) in enumerate(kept):
            if near_identical(target.rect, other.rect):
                if target.name and not other.name:
                    kept[i] = (scope, target)
                break
        else:
            kept.append((scope, target))
    return kept


class IdKeeper:
    """Gives a target the same id scan after scan. Use from one thread."""

    def __init__(self) -> None:
        self._last: list[tuple[tuple, Rect, str]] = []    # (key, rect, id)
        self._next = 0

    def assign(self, found: list[tuple[int, Target]]) -> tuple[Target, ...]:
        keys = [(scope, t.role, t.name) for scope, t in found]
        rects = [t.rect for _, t in found]
        ids: list[str | None] = [None] * len(found)
        free = dict(enumerate(self._last))

        def take(i: int, j: int) -> None:
            ids[i] = free.pop(j)[2]

        def nearest(i: int, limit: float, usable) -> None:
            best, best_d = None, limit
            for j, (key, rect, _) in free.items():
                d = math.dist(rects[i].centre, rect.centre)
                if d <= best_d and usable(key, rect):
                    best, best_d = j, d
            if best is not None:
                take(i, best)

        # 1. Same name, same place.
        for i in range(len(found)):
            nearest(i, MOVED_PX, lambda k, r: k == keys[i] and near_identical(r, rects[i]))
        # 2. Same name, moved: any distance if it is the only one of its name.
        for i in range(len(found)):
            if ids[i] is None:
                alone = (keys[i][2] != "" and keys.count(keys[i]) == 1
                         and sum(k == keys[i] for k, _, _ in self._last) == 1)
                nearest(i, math.inf if alone else MOVED_PX, lambda k, r: k == keys[i])
        # 3. Same place, new name (a clock, an unread count).
        new_keys, old_keys = set(keys), {k for k, _, _ in self._last}
        for i in range(len(found)):
            if ids[i] is None and keys[i] not in old_keys:
                nearest(i, MOVED_PX, lambda k, r: (
                    k[:2] == keys[i][:2] and k not in new_keys
                    and near_identical(r, rects[i])))

        out = []
        for i, (_, target) in enumerate(found):
            if ids[i] is None:
                self._next += 1
                ids[i] = f"w{self._next}"
            out.append(replace(target, id=ids[i]))
        self._last = [(keys[i], rects[i], ids[i]) for i in range(len(found))]
        return tuple(out)
