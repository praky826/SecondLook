"""The demo path, put together: desktop -> Gmail -> mail -> Reply -> pick ->
Done -> "Draft saved", with a correction on the way. Offscreen, the real engine
and the made-up desktop; the test stands in for the eyes. No AI key, so the
general replies are used and nothing goes over the network."""
import json
import sys
import time

import pytest

from secondlook.__main__ import main, parse_args
from secondlook.app import NOT_WINDOWS, build
from secondlook.config import Settings
from secondlook.contracts import Blink, Gaze, Widen
from secondlook.fake.desktop import GMAIL_ICON
from secondlook.screens.first_run import FirstRun
from secondlook.screens.settings import SettingsScreen


@pytest.fixture
def app(monkeypatch):
    for name in ("OPENAI_API_KEY", "INFERENCE_API_KEY", "INFERENCE_BASE_URL",
                 "INFERENCE_MODEL", "SECONDLOOK_AI_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    Settings(first_run_done=True).save()
    made = build(parse_args(["--dev", "--fake"]))
    yield made          # not started: no input thread competes with the test
    made.stop()
    made.overlay.close()


def pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.step()
        time.sleep(0.01)
    assert not app.failed


def until(app, condition, seconds=10.0):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timed out"
        pump(app, 0.02)


def frame(app):
    return app.overlay._frame


def look(app, point):
    """Look at a point long enough for the glow to settle."""
    pump(app, 0.05)
    app.emit(Gaze(*point, time.monotonic()))
    pump(app, 0.35)


def blink(app):
    now = time.monotonic()
    app.emit(Blink(now, now))
    pump(app, 0.05)


def button(app, button_id):
    view = frame(app).view
    return next((b for b in view.buttons if b.id == button_id), None) if view else None


def choose(app, button_id):
    until(app, lambda: button(app, button_id) is not None)
    look(app, button(app, button_id).rect.centre)
    blink(app)


def test_demo_path(app, data_folder):
    desktop = app.desktop
    app.step()

    look(app, (75, 190))                    # aimed a little high: Notes glows
    assert frame(app).glow == desktop.target("Notes").rect
    app.emit(Widen(time.monotonic()))       # the correction
    pump(app, 0.2)
    assert frame(app).glow == desktop.target(GMAIL_ICON).rect
    blink(app)
    assert desktop.place == "inbox"

    look(app, desktop.target("Asha, Are you free on Sunday?").rect.centre)
    blink(app)
    assert desktop.place == "mail"

    look(app, desktop.target("Reply").rect.centre)
    blink(app)
    choose(app, "reply1")
    choose(app, "done")
    until(app, lambda: frame(app).message == "Draft saved")

    assert desktop.reply_text == "Yes, that works for me."
    assert desktop.draft_saved and not desktop.sent
    lines = [json.loads(line) for line in
             (data_folder / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    events = [line["event"] for line in lines]
    assert "widen" in events and "draft_saved" in events
    assert all(line["learning"] and line["session"] for line in lines)
    assert "Sunday" not in json.dumps(lines)


def test_text_field_opens_the_keyboard(app):
    app.step()
    look(app, app.desktop.target("Search").rect.centre)
    blink(app)
    until(app, lambda: frame(app).view is not None)


def test_settings_opens_and_closes(app):
    app.step()
    app.engine.select("side.settings")
    app.step()
    assert isinstance(app.engine._screens[-1], SettingsScreen)
    app.engine.select("close")
    app.step()
    assert not app.engine._screens and frame(app).view is None


def test_start_shows_first_run_and_stops_quickly():
    made = build(parse_args(["--dev", "--fake"]))
    try:
        assert made.start()
        assert isinstance(made.engine._screens[-1], FirstRun)
        second = build(parse_args(["--dev", "--fake"]))
        assert not second.start()           # only one copy
        second.overlay.close()
        pump(made, 0.2)
        began = time.monotonic()
    finally:
        made.stop()
    assert time.monotonic() - began < 2.0


def test_error_stops_without_its_message(app, data_folder):
    app.crash(ValueError("words from a mail"))
    written = (data_folder / "error.log").read_text(encoding="utf-8")
    assert app.failed and "ValueError" in written and "mail" not in written


@pytest.mark.skipif(sys.platform == "win32", reason="not Windows only")
def test_linux_needs_the_made_up_desktop(capsys):
    assert main(["--dev"]) == 1
    assert NOT_WINDOWS in capsys.readouterr().out
