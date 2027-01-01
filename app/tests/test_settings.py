"""Settings screen, autostart and tray, on fakes. No registry, no real tray."""
import sys

import pytest

from secondlook.__main__ import parse_args
from secondlook.app import FINISH_SETUP, build
from secondlook.config import Settings
from secondlook.core.engine import Engine
from secondlook.screens.first_run import SetupGame
from secondlook.screens.settings import NO_KEY, SettingsScreen, provider_line
from secondlook.ui import tray
from secondlook.win import autostart

KEYS = ("OPENAI_API_KEY", "INFERENCE_API_KEY", "INFERENCE_BASE_URL",
        "INFERENCE_MODEL", "SECONDLOOK_AI_PROVIDER")


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for name in KEYS:
        monkeypatch.delenv(name, raising=False)


class FakeAutostart:
    def __init__(self):
        self.on = False

    def available(self):
        return True

    def is_on(self):
        return self.on

    def set_on(self, on):
        self.on = on


@pytest.fixture
def parts(desktop, source, clock):
    engine = Engine(desktop, source, Settings(), lambda *a: None,
                    lambda *a, **k: None, clock)
    redone = []
    screen = SettingsScreen(lambda: redone.append(True), FakeAutostart())
    engine.open(screen)
    return engine, screen, redone


def value(engine, button_id):
    return next(b.value for b in engine.tick().view.buttons if b.id == button_id)


def test_start_with_windows_is_off_until_turned_on(parts):
    engine, screen, _ = parts
    assert value(engine, "autostart") == "Off"
    engine.select("autostart")
    assert screen.autostart.on and value(engine, "autostart") == "On"
    engine.select("autostart")
    assert not screen.autostart.on


@pytest.mark.parametrize("name, values", [
    ("blink", ["long", "short", "medium"]),
    ("widen", ["firm", "easy", "normal"]),
    ("colour", ["blue", "green", "yellow"]),
    ("size", ["large", "normal"]),
    ("ai", [False, True]),
])
def test_every_setting_changes_is_saved_and_applied(parts, source, name, values):
    engine, _, _ = parts
    for expected in values:
        engine.select(name)
        assert getattr(engine.settings, name) == expected
        assert getattr(Settings.load(), name) == expected
        if name in ("blink", "widen"):
            loaded = Settings.load()
            assert source.options == (loaded.blink_seconds, loaded.widen_factor)


def test_redo_and_close(parts):
    engine, _, redone = parts
    engine.select("redo")
    assert redone == [True] and engine.tick().view is None
    engine.open(SettingsScreen(lambda: None, FakeAutostart()))
    engine.select("close")
    assert engine.tick().view is None


def test_provider_is_named_but_never_the_key(monkeypatch):
    assert provider_line() == f"Provider: {NO_KEY}"
    monkeypatch.setenv("OPENAI_API_KEY", "sk-very-secret")
    assert "OpenAI" in provider_line() and "secret" not in provider_line()


@pytest.mark.skipif(sys.platform == "win32", reason="would touch the real registry")
def test_autostart_says_it_is_not_available_elsewhere():
    assert not autostart.available() and not autostart.is_on()
    with pytest.raises(OSError):
        autostart.set_on(True)


def test_app_starts_without_a_tray_and_does_not_stack_screens(monkeypatch):
    monkeypatch.setattr(tray, "available", lambda: False)
    Settings(first_run_done=True).save()
    app = build(parse_args(["--dev", "--fake"]))
    try:
        assert app.start()
        if sys.platform != "win32":
            assert app._tray is None
        app._open_settings()
        app._open_settings()
        assert len(app.engine._screens) == 1
        app._offer_setup()                  # replaces settings
        app._offer_setup()
        assert [type(s) for s in app.engine._screens] == [SetupGame]
        app._open_settings()
        app.step()
        assert app.overlay._frame.message == FINISH_SETUP
    finally:
        app.stop()


def test_tray_menu_calls():
    build(parse_args(["--dev", "--fake"])).overlay.close()     # makes the QApplication
    called = []
    icon = tray.Tray(*(lambda n=n: called.append(n)
                       for n in ("settings", "pause", "redo", "quit")))
    for action in (icon.settings_action, icon.pause_action, icon.redo_action,
                   icon.quit_action):
        action.trigger()
    assert called == ["settings", "pause", "redo", "quit"]
    icon.set_paused(True)
    assert icon.pause_action.text() == "Resume"
    icon.open_menu()                    # the Helper button: the icon is not shown
    assert icon.menu.isVisible()
    icon.close()
    assert not icon.menu.isVisible()


def test_helper_is_connected_to_the_tray_menu(monkeypatch):
    monkeypatch.setattr(tray, "available", lambda: True)
    Settings(first_run_done=True).save()
    app = build(parse_args(["--dev", "--fake"]))
    try:
        assert app.start()
        assert app.overlay.on_helper == app._tray.open_menu
    finally:
        app.stop()
