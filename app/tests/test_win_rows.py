"""A Gmail inbox row is one candidate."""
from secondlook.contracts import Rect
from secondlook.win import filters

SCREEN = (1920, 1080)
FULL = Rect(0, 0, 1920, 1080)
ROW = Rect(200, 200, 1200, 40)                      # centre (800, 220)


def element(rect, control_type=filters.BUTTON, name="OK", **more):
    return filters.Element(control_type, name, rect, **more)


def row(class_name="", **more):
    return element(ROW, filters.DATAITEM, "A mail", class_name=class_name, **more)


def checkbox(x=210):
    return element(Rect(x, 210, 20, 20), filters.CHECKBOX, "")


def star(name="Not starred"):
    return element(Rect(240, 210, 20, 20), name=name)


def link(name="Open"):
    return element(Rect(700, 205, 300, 30), filters.HYPERLINK, name)


def names(elements, **more):
    return [t.name for _, t in filters.candidates(elements, SCREEN, FULL, **more)]


def test_row_by_class():
    cell = element(Rect(600, 200, 500, 40), filters.DATAITEM, "Subject")
    below = element(Rect(240, 300, 20, 20), name="Elsewhere")
    assert names([row("zA yO"), checkbox(), star(), link(), cell, below]) == [
        "A mail", "Elsewhere"]


def test_row_by_checkbox_and_star():
    for star_name in ("Starred", "Not starred"):
        assert names([row(), checkbox(), star(star_name), link()]) == ["A mail"]


def test_normal_table_row_keeps_its_link():
    assert names([row(), link()]) == ["A mail", "Open"]
    assert names([row(), checkbox(), link()]) == ["A mail", "", "Open"]


def test_opened_mail_keeps_reply():
    reply = element(Rect(300, 700, 90, 36), name="Reply")
    header_star = element(Rect(1300, 120, 20, 20), name="Not starred")
    assert names([header_star, reply]) == ["Not starred", "Reply"]


def test_delete_over_the_row_centre_is_kept():
    delete = element(Rect(780, 205, 40, 30), name="Delete")
    assert names([row("zA"), delete, link()]) == ["A mail", "Delete"]


def test_nothing_is_dropped_when_the_row_is_not():
    hidden = Rect(780, 200, 40, 40)                 # covers the row's centre only
    assert names([row("zA"), checkbox(), star()], covers=(hidden,)) == ["", "Not starred"]
