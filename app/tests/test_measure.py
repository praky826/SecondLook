"""Measuring: the report from a made-up metrics file, and the five check dots."""
import json

import pytest

from secondlook.contracts import Blink, Gaze
from secondlook.screens.gaze_check import (CHECK_POINTS, RECORD_SECONDS, SETTLE_SECONDS,
                                           GazeCheck)
from secondlook.tools import report


def line(session, event, t, learning=True, **numbers):
    return json.dumps({"time": t, "event": event, "numbers": numbers,
                       "session": session, "learning": learning})


def one_session(name, start, learning):
    return [
        line(name, "reply_start", start, learning),
        line(name, "click", start + 0.1, learning, corrected=0, zoomed=0),
        line(name, "widen", start + 5, learning),
        line(name, "click", start + 8, learning, screen=1, corrected=1, zoomed=0),
        line(name, "scroll", start + 9, learning, steps=-3),
        line(name, "one_dot", start + 10, learning, setup=0),
        line(name, "draft_saved", start + 30, learning, confirmed=1),
        line(name, "gaze_check", start + 40, learning, miss_px=192, miss_share=0.1,
             screen_w=1920, dots=5, dev=0),
    ]


def write(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_missing_and_empty_files_say_there_is_no_data(tmp_path):
    assert report.build_report(tmp_path / "none.jsonl") == report.NO_DATA
    assert report.build_report(write(tmp_path / "empty.jsonl", [])) == report.NO_DATA


def test_main_without_data_says_so(capsys):
    assert report.main([]) == 0
    assert report.NO_DATA in capsys.readouterr().out


def test_counts_of_one_session(tmp_path):
    path = write(tmp_path / "m.jsonl",
                 ["not json", "[1]"] + one_session("a", 1000.0, True))
    [s] = report.sessions(report.read_events(path))
    assert (s.actions, s.widens, s.corrected, s.one_dots) == (4, 1, 1, 1)
    assert s.drafts == [(30.0, 4)]
    assert s.miss_px == 192
    text = report.build_report(path, people=1)
    assert "192 px, 10.0% of the screen width" in text
    assert "rest on 1 sessions" in text and "People: 1." in text
    assert report.NOT_ENOUGH in text


def test_compares_with_three_sessions_on_each_side(tmp_path):
    lines = []
    for i in range(3):
        lines += one_session(f"on{i}", 1000.0 + 100 * i, True)
        lines += one_session(f"off{i}", 5000.0 + 100 * i, False)
    text = report.build_report(write(tmp_path / "m.jsonl", lines))
    assert "seconds per draft: on 30 (from 3), off 30 (from 3)" in text
    assert report.NOT_ENOUGH not in text


def test_a_run_of_only_the_gaze_check_is_not_a_session_of_use(tmp_path):
    path = write(tmp_path / "m.jsonl", [
        line("c", "gaze_check", 1.0, miss_px=100, miss_share=0.05, dev=0),
        line("c", "click", 2.0, screen=1),
        line("d", "gaze_check", 3.0, miss_px=2, miss_share=0.001, dev=1)])
    check, dev = report.sessions(report.read_events(path))
    assert not check.used and not dev.used
    assert dev.miss_px is None
    assert "Latest gaze miss: 100 px" in report.build_report(path)


class Ctx:
    def __init__(self, calibrated=True):
        self.logged, self.closed = [], []
        self.source = type("S", (), {"calibrated": lambda _: calibrated})()
        self.desktop = type("D", (), {"size": lambda _: (1000, 500)})()

    def log(self, event, **numbers):
        self.logged.append((event, numbers))

    def close(self, screen):
        self.closed.append(screen)


def look(screen, off_by, now):
    """Look off_by px to the right of the current dot until it moves."""
    index = screen.index
    x, y = screen.view(1000, 500).dot
    screen.on_tick(now)
    now += SETTLE_SECONDS
    screen.on_tick(now)
    for _ in range(6):
        screen.on_gaze(Gaze(x + off_by, y, now))
    now += RECORD_SECONDS + 0.01
    screen.on_tick(now)
    assert screen.index == index + 1
    return now


def test_five_dots_give_the_average_miss_and_log_it():
    ctx, done = Ctx(), []
    screen = GazeCheck(lambda: done.append(True))
    screen.on_open(ctx)
    now = 0.0
    for i in range(len(CHECK_POINTS)):
        assert not screen.on_blink(Blink(now, now))
        now = look(screen, 10 * (i + 1), now + 1)
    [(event, numbers)] = ctx.logged
    assert event == "gaze_check"
    assert numbers["miss_px"] == 30 and numbers["miss_share"] == 0.03
    assert "30 px, 3.0%" in screen.result
    assert screen.on_blink(Blink(now, now))
    assert done == [True] and ctx.closed == [screen]


def test_the_log_says_what_the_miss_is_made_of():
    ctx = Ctx()
    screen = GazeCheck(lambda: None)
    screen.on_open(ctx)
    now = 0.0
    for _ in CHECK_POINTS:
        now = look(screen, 10, now + 1)
    [(_, numbers)] = ctx.logged
    assert (numbers["shift_x"], numbers["shift_y"]) == (10, 0)
    assert numbers["wobble_px"] == 0
    assert numbers["per_second"] == pytest.approx(6 / RECORD_SECONDS, abs=0.1)


def test_without_setup_it_only_says_so():
    ctx, done = Ctx(calibrated=False), []
    screen = GazeCheck(lambda: done.append(True))
    screen.on_open(ctx)
    screen.on_tick(1.0)
    screen.on_select("close")
    assert done == [True] and ctx.logged == []
