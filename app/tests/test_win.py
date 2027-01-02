"""The parts of the Windows adapter that run anywhere."""
import sys
from types import SimpleNamespace

import pytest

from secondlook.contracts import Rect, Target
from secondlook.fake.desktop import FakeDesktop
from secondlook.mail import gmail
from secondlook.tools import doctor
from secondlook.win import actions, desktop, filters, hotkeys, uia, windows

SCREEN = (1920, 1080)
FULL = Rect(0, 0, 1920, 1080)


def element(rect, control_type=filters.BUTTON, name="OK", **more):
    return filters.Element(control_type, name, rect, **more)


def found(rect, role="button", name="OK", scope=1):
    return (scope, Target("", name, rect, role))


def test_roles():
    assert filters.target_role(filters.DATAITEM) == "row"
    assert filters.target_role(filters.HYPERLINK) == "link"
    assert filters.target_role(filters.TABITEM) == "tab"
    assert filters.target_role(filters.TEXT) is None
    assert filters.page_role(filters.TEXT) == "text"
    assert filters.page_role(filters.TEXT, heading=True) == "heading"
    assert filters.page_role(12345) == "other"


def test_unusable_elements_are_dropped():
    good = element(Rect(10, 10, 100, 40))
    bad = [
        element(Rect(200, 10, 100, 40), enabled=False),
        element(Rect(400, 10, 100, 40), offscreen=True),
        element(Rect(600, 10, 7, 40)),
        element(Rect(0, 100, 1200, 800)),           # over 40% of the screen
        element(Rect(2000, 10, 100, 40)),           # another monitor
        element(Rect(800, 10, 100, 40), control_type=filters.TEXT),
    ]
    out = filters.candidates([good, *bad], SCREEN, FULL)
    assert [t.rect for _, t in out] == [good.rect]


def test_centre_under_a_window_in_front_is_dropped():
    items = [element(Rect(10, 10, 100, 40)), element(Rect(500, 10, 100, 40))]
    out = filters.candidates(items, SCREEN, FULL, covers=(Rect(0, 0, 200, 200),))
    assert [t.rect.x for _, t in out] == [500]


def test_icons_get_double_click():
    items = [element(Rect(10, 10, 100, 100), filters.LISTITEM),
             element(Rect(200, 10, 100, 40))]
    out = filters.candidates(items, SCREEN, FULL, open_by_double_click=True)
    assert [t.double_click for _, t in out] == [True, False]


def test_near_identical_boxes_keep_the_named_one():
    out = filters.drop_duplicates([
        found(Rect(10, 10, 100, 40), name=""),
        found(Rect(12, 11, 98, 40), name="Send"),
        found(Rect(300, 10, 100, 40)),
    ])
    assert [t.name for _, t in out] == ["Send", "OK"]


def test_table_cells_give_way_to_the_row():
    row = found(Rect(280, 150, 1400, 72), "row")
    cell = found(Rect(300, 150, 200, 72), "row")
    star = found(Rect(290, 170, 30, 30), "button")
    assert filters.drop_cells([row, cell, star]) == [row, star]


def test_ids_stay_between_scans():
    keeper = filters.IdKeeper()
    a = found(Rect(10, 10, 100, 40), name="A")
    b = found(Rect(10, 60, 100, 40), name="")
    first = keeper.assign([a, b])
    assert len({t.id for t in first}) == 2
    assert [t.id for t in keeper.assign([a, b])] == [t.id for t in first]
    moved = found(Rect(10, 400, 100, 40), name="A")
    assert keeper.assign([moved, b])[0].id == first[0].id


def test_ids_follow_names_when_a_list_scrolls():
    keeper = filters.IdKeeper()
    rows = [found(Rect(0, y, 800, 70), "row", n) for y, n in ((0, "one"), (70, "two"))]
    first = keeper.assign(rows)
    scrolled = [found(Rect(0, y, 800, 70), "row", n)
                for y, n in ((0, "two"), (70, "three"))]
    second = keeper.assign(scrolled)
    assert second[0].id == first[1].id
    assert second[1].id not in {t.id for t in first}


def test_a_new_name_in_the_same_place_keeps_the_id():
    keeper = filters.IdKeeper()
    first = keeper.assign([found(Rect(10, 10, 100, 40), name="10:01")])
    assert keeper.assign([found(Rect(10, 10, 100, 40), name="10:02")])[0].id == first[0].id


def window(hwnd, class_name="App", pid=1, rect=FULL, **more):
    return windows.WindowInfo(hwnd, "", "app.exe", class_name, rect, pid, **more)


def test_roots():
    menu = window(1, "#32768", pid=9, popup=True)
    own = window(2, popup=True)
    front = window(3)
    behind = window(4, popup=True)
    picked, popups = windows.pick_roots([menu, own, front, behind], 3)
    assert picked == front and popups == [menu, own]
    picked, _ = windows.pick_roots([window(1, tool=True), front], 999)
    assert picked == front


def test_windows_in_front_cover():
    a, b = Rect(0, 0, 10, 10), Rect(5, 5, 10, 10)
    listed = [window(1, rect=a), window(2, rect=b), window(3, "Progman")]
    assert windows.covers_for(listed, 1) == ()
    assert windows.covers_for(listed, 3) == (a, b)


def test_text_to_key_events():
    events = actions.text_events("a😀")
    assert [e.scan for e in events] == [0x61, 0x61, 0xD83D, 0xD83D, 0xDE00, 0xDE00]
    assert all(e.vk == 0 and e.flags & actions.UNICODE for e in events)
    assert [bool(e.flags & actions.KEY_UP) for e in events] == [False, True] * 3


def test_control_characters_become_spaces():
    assert actions.clean("a\r\nb\tc") == "a  b c"
    assert all(e.vk == 0 and e.scan != 0x0A for e in actions.text_events("x\ny"))


def test_batches_keep_characters_whole():
    batches = actions.text_batches("😀" * 5, size=2)
    assert [len(b) for b in batches] == [8, 8, 4]


def test_back_is_alt_left():
    events = actions.back_events()
    assert [e.vk for e in events] == [actions.VK_ALT, actions.VK_LEFT,
                                      actions.VK_LEFT, actions.VK_ALT]
    assert [bool(e.flags & actions.KEY_UP) for e in events] == [False, False, True, True]


def test_absolute_coordinates_land_on_the_same_pixel():
    for length in (1920, 1080, 2560):
        for pixel in range(length):
            value = actions.absolute((pixel, 0), (length, length))[0]
            assert 0 <= value <= 65535 and value * length // 65536 == pixel
    assert actions.absolute((-5, 5000), SCREEN) == actions.absolute((0, 1079), SCREEN)


@pytest.mark.parametrize("default_opens, tried", [(True, [()]), (False, [(), (700,)])])
def test_camera_check_opens_like_the_app(monkeypatch, default_opens, tried):
    calls = []

    def capture(index, *method):
        calls.append(method)
        opened = default_opens or bool(method)
        return SimpleNamespace(isOpened=lambda: opened, release=lambda: None,
                               read=lambda: (False, None))

    monkeypatch.setitem(sys.modules, "cv2",
                        SimpleNamespace(VideoCapture=capture, CAP_DSHOW=700))
    assert doctor.camera_status() == "opens, but gave no picture"
    assert calls == tried


@pytest.mark.parametrize("reported, words", [
    (344.0, "reported by Windows: 344 mm (34.4 cm)"),
    (5000.0, "SecondLook will use 320 mm"),
    (None, "Windows did not say. SecondLook will use 320 mm")])
def test_screen_width_is_shown_for_a_ruler(reported, words):
    lines = doctor.width_report(reported)
    assert words in lines[0] and "ruler" in lines[1]
    assert ("will use" in lines[0]) == (reported != 344.0)


def test_mail_report_uses_the_reply_reader_and_shows_no_text():
    fake = FakeDesktop()
    assert doctor.mail_report(fake.read_page()) == [
        "Gmail in front: no (mail text not checked)"]
    fake.click_on("Gmail (SecondLook)")
    fake.click(fake.snapshot().targets[5].rect.centre)      # the first mail row
    lines = doctor.mail_report(fake.read_page(), fake.size())
    length = len(gmail.mail_text(fake.read_page()))
    assert length and f"Mail text found: yes, {length} characters" in lines
    assert "Reply button found: yes" in lines
    assert "Sunday" not in " ".join(lines)


def test_imports_and_idle_snapshot():
    assert uia and hotkeys
    assert desktop.WindowsDesktop().snapshot().targets == ()
