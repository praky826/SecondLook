"""Gmail reading on made-up pages, and typing the draft on the fake desktop."""
import pytest

from secondlook.contracts import Page, PageNode, Rect
from secondlook.fake.desktop import ADDRESS, MAILS, FakeDesktop
from secondlook.mail import gmail


def node(role, name, x=400, y=300, w=300, h=30, class_name="", focused=False):
    return PageNode(role, name, "", class_name, Rect(x, y, w, h), focused)


def page(*nodes, title=f"Hello - {ADDRESS} - Gmail - Google Chrome"):
    return Page(title, "chrome.exe", nodes)


def test_is_gmail_and_subject():
    assert gmail.is_gmail(page()) and gmail.subject(page()) == "Hello"
    assert not gmail.is_gmail(page(title="Gmail help - Google Search - Google Chrome"))
    assert not gmail.is_gmail(Page(page().title, "notepad.exe", ()))


def test_mail_text_skips_toolbar_and_side_list():
    found = page(node("button", "Archive", 290, 90), node("link", "Inbox", 20, 160),
                 node("group", "", 320, 260, 1200, 200, "a3s aiL"),
                 node("text", "First line", 320, 260), node("text", "Second", 320, 300),
                 node("text", "Footer", 320, 900))
    assert gmail.mail_text(found) == "First line\nSecond"


def test_mail_text_without_class_names():
    found = page(node("link", "Inbox", 20, 160), node("heading", "Hello", 320, 150),
                 node("text", "Starred", 20, 260), node("text", "Body", 320, 260),
                 node("button", "Reply", 320, 860), node("text", "After", 320, 900))
    assert gmail.mail_text(found) == "Body"


def test_the_newest_mail_and_the_limit():
    found = page(node("group", "", 320, 200, 900, 50, "a3s"), node("text", "old", 320, 210),
                 node("group", "", 320, 300, 900, 50, "a3s"),
                 node("text", "n" * 7000, 320, 310))
    assert gmail.mail_text(found) == "n" * 6000


def test_on_the_fake_desktop():
    desktop = FakeDesktop()
    desktop.place = "inbox"
    assert gmail.mail_text(desktop.read_page()) == ""
    desktop.place = "mail"
    shown = desktop.read_page()
    assert gmail.mail_text(shown) == "\n".join(MAILS[0][2])
    assert gmail.reply_button(shown).name == "Reply"
    assert gmail.reply_box(shown) is None and not gmail.draft_saved(shown)


def test_draft_saved_words_inside_a_mail_do_not_count():
    found = page(node("group", "", 320, 260, 1200, 200, "a3s"),
                 node("text", "Draft saved", 320, 270))
    assert not gmail.draft_saved(found)


def test_insert_draft(clock):
    desktop = FakeDesktop(clock=clock)
    desktop.place = "mail"
    assert gmail.insert_draft(desktop, "Yes", clock.advance, clock) == gmail.SAVED
    assert desktop.reply_text == "Yes"
    assert desktop.clicked == ["Reply"] and not desktop.sent


def test_insert_draft_types_nothing_outside_gmail(clock):
    desktop = FakeDesktop(clock=clock)
    assert gmail.insert_draft(desktop, "Yes", clock.advance, clock) == gmail.NOT_GMAIL
    assert not [a for a in desktop.actions if a[0] in ("click", "type_text")]


@pytest.mark.parametrize("step", ["type_text", "read_page"])
def test_an_error_once_typing_has_started_counts_as_typed(step, clock):
    desktop = FakeDesktop(clock=clock)
    desktop.place = "mail"
    real_type, real_read = desktop.type_text, desktop.read_page

    def broken(*args):
        raise OSError("gone")

    def type_then_break(text):
        real_type(text)
        if step == "type_text":
            broken()
        desktop.read_page = broken

    desktop.type_text = type_then_break
    assert gmail.insert_draft(desktop, "Yes", clock.advance, clock) == gmail.TYPED
    desktop.read_page = real_read
    assert desktop.reply_text == "Yes" and not desktop.sent
