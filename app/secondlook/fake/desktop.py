"""A small made-up desktop and inbox that behaves like the Desktop adapter.

Places: "desktop" -> "inbox" -> "mail" -> reply box open (``reply_open``).
Every call is appended to ``actions``; the names of clicked things to
``clicked``. Nothing here touches the real computer.
"""
from __future__ import annotations

import time
import unicodedata

from ..contracts import Clock, Page, PageNode, Point, Rect, Snapshot, Target

GMAIL_ICON = "Gmail (SecondLook)"
ADDRESS = "secondlook.test@gmail.com"

MAILS = (
    ("Asha", "Are you free on Sunday?",
     ("Hi! We are all meeting at my place on Sunday evening.",
      "Are you free to join? It would be lovely to see you.")),
    ("College", "Lab timings changed",
     ("The lab will now start at 2 pm on Fridays.", "Please note the change.")),
    ("Ravi", "Photos from the trip",
     ("I have uploaded the photos from last week.",
      "Tell me which ones you want printed.")),
)

_ICONS = (GMAIL_ICON, "Notes", "This PC", "Recycle Bin")
_SIDE_LIST = ("Inbox", "Starred", "Sent", "Drafts")
_SCROLL_STEP = 100


def _clean(text: str) -> str:
    return "".join(" " if unicodedata.category(c) == "Cc" else c for c in text)


class FakeDesktop:
    """A Desktop for tests and for ``--fake``.

    saves_draft=False: "Draft saved" never appears.
    focuses_reply=False: the reply box opens but never gets the keyboard focus.
    """

    def __init__(self, clock: Clock = time.monotonic, saves_draft: bool = True,
                 focuses_reply: bool = True) -> None:
        self.clock = clock
        self.saves_draft = saves_draft
        self.focuses_reply = focuses_reply
        self.place = "desktop"
        self.mail = 0                   # which of MAILS is open
        self.reply_open = False
        self.reply_text = ""
        self.draft_saved = False
        self.search_text = ""
        self.focus: str | None = None   # "search", "reply", "rename" or None
        self.icons = list(_ICONS)
        self.selected: str | None = None
        self.rename_text = ""
        self.menu_for: str | None = None  # icon whose right-click menu is open
        self.menu_open = False
        self.menu_at: Point = (0, 0)
        self.scroll_y = 0
        self.sent: list[str] = []
        self.deleted: list[str] = []
        self.actions: list[tuple] = []
        self.clicked: list[str] = []
        self.running = False
        self.scanning = True

    # --- helpers for tests ----------------------------------------------------

    def target(self, name: str) -> Target:
        """The first clickable thing with this name (KeyError if none)."""
        for item in self._targets():
            if item.name == name:
                return item
        raise KeyError(name)

    def click_on(self, name: str) -> None:
        """Click the named thing, double if it needs a double click."""
        item = self.target(name)
        self.click(item.rect.centre, item.double_click)

    # --- Desktop --------------------------------------------------------------

    def size(self) -> tuple[int, int]:
        return (1920, 1080)

    def start(self) -> None:
        self.actions.append(("start",))
        self.running = True

    def stop(self) -> None:
        self.actions.append(("stop",))
        self.running = False

    def set_scanning(self, on: bool) -> None:
        self.actions.append(("set_scanning", on))
        self.scanning = on

    def refresh(self) -> None:
        self.actions.append(("refresh",))

    def snapshot(self) -> Snapshot:
        title, process = self._title()
        return Snapshot(targets=tuple(self._targets()), title=title, process=process,
                        window_rect=Rect(0, 0, 1920, 1032), menu_open=self.menu_open,
                        taken_at=self.clock(), scan_ms=1.0)

    def click(self, p: Point, double: bool = False) -> None:
        self.actions.append(("click", p, double))
        hit = self._hit(p)
        if hit is None:
            self.menu_open, self.selected = False, None
            return
        self.clicked.append(hit.name)
        if self.menu_open:
            self._menu_choice(hit.id)
            return
        kind, _, key = hit.id.partition(":")
        if kind == "icon":
            self.selected = key
            if double:
                self._open(key)
        elif hit.id == "bar:search":
            self.focus = "search"
        elif hit.id == "gmail:close":
            self._go("desktop")
        elif kind == "row":
            if int(key) != self.mail:
                self.mail = int(key)
                self.reply_text, self.draft_saved = "", False
            self._go("mail")
        elif hit.id in ("side:Inbox", "gmail:archive"):
            self._go("inbox")
        elif hit.id == "mail:delete":
            self.deleted.append(MAILS[self.mail][1])
            self._go("inbox")
        elif hit.id == "mail:reply":
            self.reply_open = True
            self.focus = "reply" if self.focuses_reply else None
        elif hit.id == "mail:box":
            self.focus = "reply"
        elif hit.id == "mail:send":
            self.sent.append(self.reply_text)
            self.reply_text, self.reply_open, self.draft_saved = "", False, False
            self.focus = None

    def right_click(self, p: Point) -> None:
        self.actions.append(("right_click", p))
        hit = self._hit(p)
        self.menu_open = True
        self.menu_for = hit.id.partition(":")[2] if hit and hit.id.startswith("icon:") else None
        self.menu_at = p

    def scroll(self, p: Point, steps: int) -> None:
        self.actions.append(("scroll", p, steps))
        self.scroll_y = max(0, self.scroll_y - steps * _SCROLL_STEP)

    def back(self) -> None:
        self.actions.append(("back",))
        self.menu_open = False
        self._go({"mail": "inbox", "inbox": "desktop"}.get(self.place, self.place))

    def escape(self) -> None:
        self.actions.append(("escape",))
        if self.menu_open:
            self.menu_open = False
        else:
            self.focus = None

    def press_enter(self) -> None:
        self.actions.append(("press_enter",))
        if self.focus == "rename" and self.rename_text and self.menu_for in self.icons:
            self.icons[self.icons.index(self.menu_for)] = self.rename_text
            self.focus = None

    def type_text(self, text: str) -> None:
        self.actions.append(("type_text", text))
        text = _clean(text)
        if self.focus == "reply":
            self.reply_text += text
            self.draft_saved = self.saves_draft
        elif self.focus == "search":
            self.search_text += text
        elif self.focus == "rename":
            self.rename_text += text

    def read_page(self) -> Page:
        self.actions.append(("read_page",))
        title, process = self._title()
        return Page(title=title, process=process, nodes=tuple(self._nodes()))

    # --- the made-up world ----------------------------------------------------

    def _go(self, place: str) -> None:
        if place != self.place:
            self.place = place
            self.scroll_y = 0
            self.reply_open = False
            self.focus = None

    def _open(self, name: str) -> None:
        if name == GMAIL_ICON:
            self._go("inbox")

    def _menu_choice(self, item_id: str) -> None:
        self.menu_open = False
        name = self.menu_for
        if name is None:
            return
        if item_id == "menu:open":
            self._open(name)
        elif item_id == "menu:rename":
            self.focus, self.rename_text = "rename", ""
        elif item_id == "menu:delete" and name in self.icons:
            self.icons.remove(name)
            self.deleted.append(name)

    def _hit(self, p: Point) -> Target | None:
        # Later targets are drawn on top, so look at them first.
        for item in reversed(self._targets()):
            if item.rect.contains(p):
                return item
        return None

    def _title(self) -> tuple[str, str]:
        if self.place == "desktop":
            return "Program Manager", "explorer.exe"
        first = "Inbox (3)" if self.place == "inbox" else MAILS[self.mail][1]
        return f"{first} - {ADDRESS} - Gmail - Google Chrome", "chrome.exe"

    def _targets(self) -> list[Target]:
        items: list[Target] = []

        def add(id: str, name: str, rect: Rect, role: str, double: bool = False) -> None:
            items.append(Target(id, name, rect, role, double_click=double))

        if self.place == "desktop":
            for i, name in enumerate(self.icons):
                add(f"icon:{name}", name, Rect(20, 20 + i * 130, 110, 110), "listitem", True)
            add("bar:start", "Start", Rect(600, 1032, 56, 48), "button")
            add("bar:search", "Search", Rect(664, 1034, 272, 44), "edit")
        else:
            add("gmail:close", "Close", Rect(1700, 12, 60, 40), "button")
            for i, name in enumerate(_SIDE_LIST):
                add(f"side:{name}", name, Rect(24, 160 + i * 56, 200, 44), "link")
            if self.place == "inbox":
                for i, (sender, subject, _) in enumerate(MAILS):
                    add(f"row:{i}", f"{sender}, {subject}",
                        Rect(280, 150 + i * 80, 1400, 72), "row")
            else:
                add("gmail:archive", "Archive", Rect(290, 90, 60, 44), "button")
                add("mail:reply", "Reply", Rect(320, 860, 160, 56), "button")
                add("mail:delete", "Delete", Rect(620, 860, 160, 56), "button")
                add("mail:send", "Send", Rect(920, 860, 160, 56), "button")
                if self.reply_open:
                    add("mail:box", "Message Body", Rect(320, 640, 1200, 180), "edit")
        if self.menu_open:
            # Kept left of the side bar and above the taskbar.
            x = min(self.menu_at[0], 1500)
            y = min(self.menu_at[1], 880)
            for i, name in enumerate(("Open", "Rename", "Delete")):
                add(f"menu:{name.lower()}", name, Rect(x, y + i * 48, 240, 44), "menuitem")
        return items

    def _nodes(self) -> list[PageNode]:
        nodes: list[PageNode] = []

        def add(role: str, name: str, rect: Rect, class_name: str = "",
                value: str = "", focused: bool = False) -> None:
            nodes.append(PageNode(role, name, value, class_name, rect, focused))

        if self.place != "desktop":
            add("document", self._title()[0].removesuffix(" - Google Chrome"),
                Rect(0, 80, 1920, 952))
        if self.place == "mail":
            sender, subject, lines = MAILS[self.mail]
            add("heading", subject, Rect(320, 150, 1200, 44), "hP")
            add("text", sender, Rect(320, 210, 300, 30), "gD")
            add("group", "", Rect(320, 260, 1200, 40 * len(lines)), "a3s aiL")
            for i, line in enumerate(lines):
                add("text", line, Rect(320, 260 + i * 40, 1200, 32))
        for item in self._targets():
            if item.id == "mail:box":
                add("edit", item.name, item.rect, "Am aiL Al editable", self.reply_text,
                    self.focus == "reply")
            elif item.id == "bar:search":
                add("edit", item.name, item.rect, "", self.search_text,
                    self.focus == "search")
            else:
                add(item.role, item.name, item.rect)
        if self.place == "mail" and self.reply_open and self.draft_saved:
            add("text", "Draft saved", Rect(320, 826, 160, 28))
        return nodes
