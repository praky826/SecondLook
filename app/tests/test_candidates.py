from secondlook.contracts import Rect, Target
from secondlook.core.candidates import Candidates, rank
from secondlook.core.risk import is_risky, risky_at_click


def box(id, x, y=0, w=50, h=50, role="button", name=""):
    return Target(id, name or id, Rect(x, y, w, h), role)


ROW = [box("a", 0), box("b", 100), box("c", 200), box("d", 300), box("e", 400),
       box("f", 500)]


def test_rank_by_distance_at_most_five_within_the_radius():
    assert [t.id for t in rank(ROW, (25, 25), None)] == ["a", "b", "c", "d", "e"]
    assert [t.id for t in rank(ROW, (25, 25), 260)] == ["a", "b", "c"]
    assert rank(ROW, (2000, 2000), 260) == []


def test_glow_is_immediate_but_switches_after_a_delay():
    c = Candidates()
    c.update(ROW, (25, 25), 0.0, 260)
    assert c.current == "a"
    c.update(ROW, (225, 25), 1.0, 260)
    assert c.current == "a"
    c.update(ROW, (225, 25), 1.08, 260)
    assert c.current == "a"
    c.update(ROW, (225, 25), 1.12, 260)
    assert c.current == "c"


def test_widen_freezes_cycles_and_releases():
    c = Candidates()
    gaze = (25, 25)
    c.update(ROW, gaze, 0.0, 260)
    assert [c.widen(gaze) for _ in range(4)] == ["b", "c", "a", "b"]
    assert c.frozen
    c.update(ROW, (225, 25), 1.0, 260)          # near: still frozen
    assert c.current == "b" and c.frozen
    assert not c.update(ROW, (500, 25), 2.0, 260)
    assert not c.update(ROW, (500, 25), 2.3, 260)
    assert c.update(ROW, (500, 25), 2.4, 260)
    assert not c.frozen


def test_frozen_list_survives_a_target_disappearing():
    c = Candidates()
    c.update(ROW, (25, 25), 0.0, 260)
    c.widen((25, 25))
    c.update([t for t in ROW if t.id != "b"], (25, 25), 0.1, 260)
    assert c.current == "c"


def test_risky_names():
    for name in ("Send", "Delete forever", "Move to trash", "Place order", "Buy now"):
        assert is_risky(box("x", 0, name=name)), name
    for name in ("Sent", "Sender", "Reply", "Payment history"):
        assert not is_risky(box("x", 0, name=name)), name
    assert not is_risky(box("x", 0, name="Delete me", role="row"))
    assert not is_risky(box("x", 0, name="Trash", role="listitem"))


def test_a_risky_button_under_the_click_point_counts():
    row = box("row", 0, 0, 200, 50, role="row", name="Mail")
    delete = box("del", 80, 10, 40, 30, name="Delete")
    assert risky_at_click(row, (row, delete)) == delete
    assert risky_at_click(row, (row, box("del", 150, 10, 40, 30, name="Delete"))) is None
