import json

import pytest

from secondlook import config, contracts as c, paths
from secondlook.__main__ import main, parse_args
from secondlook.fake.desktop import GMAIL_ICON, FakeDesktop
from secondlook.fake.source import ScriptedSource


def test_rect_maths():
    r = c.Rect(10, 20, 100, 40)
    assert (r.cx, r.cy, r.right, r.bottom) == (60, 40, 110, 60)
    assert r.centre == (60, 40)
    assert r.contains((10, 20)) and not r.contains((110, 40))
    assert r.distance((60, 40)) == 0
    assert r.distance((113, 64)) == pytest.approx(5)


def test_zoom_there_and_back():
    zoom = c.Zoom(500, 400, 2.0)
    assert zoom.to_screen(c.Rect(510, 410, 20, 10)) == c.Rect(520, 420, 40, 20)
    assert zoom.from_screen((520, 420)) == (510, 410)
    assert c.Zoom(0, 0).factor == 1.7


def test_every_contract_type_builds():
    rect = c.Rect(0, 0, 1, 1)
    target = c.Target("a", "A", rect, "button")
    assert (target.origin, target.double_click) == ("windows", False)
    c.Snapshot((target,), "t", "p.exe", None, False, 0.0, 1.0)
    node = c.PageNode("text", "hi", "", "", rect, False)
    c.Page("t", "p.exe", (node,))
    c.Gaze(1, 2, 0)
    c.Blink(1, 0.5)
    c.Widen(1)
    c.EyeStatus(0, True, True, True, False, False, "")
    c.SetupResult(True, True, "")
    view = c.View((c.Button("ok", "OK", rect),), (c.Text("hi", rect),))
    assert view.full and view.dot is None
    c.Frame(rect, (), view, None, c.FLASH_BLINK, c.Zoom(0, 0), "", None, False)


def test_screen_defaults_are_harmless():
    screen = c.Screen()
    screen.on_open(None)
    assert screen.view(1920, 1080) == c.View()
    screen.on_select("x")
    assert screen.on_blink(c.Blink(1, 0)) is False
    assert screen.on_widen("x") is False
    screen.on_tick(0)
    screen.on_close()


def test_fakes_match_the_interfaces():
    assert isinstance(FakeDesktop(), c.Desktop)
    assert isinstance(ScriptedSource(), c.InputSource)


def test_tuning_numbers():
    assert config.T.candidate_radius == 260
    assert config.Settings().blink_seconds == 0.45
    assert config.Settings().widen_factor == 0.65


def test_settings_survive_missing_and_broken_files(tmp_path):
    assert config.Settings.load(tmp_path / "none.json") == config.Settings()
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert config.Settings.load(broken) == config.Settings()
    odd = tmp_path / "odd.json"
    odd.write_text(json.dumps({"blink": "huge", "widen": [], "ai": "yes", "size": "large"}),
                   encoding="utf-8")
    assert config.Settings.load(odd) == config.Settings(size="large")


def test_settings_save_and_load():
    settings = config.Settings(blink="long", ai=False, consent={"openai": True})
    settings.save()
    assert config.Settings.load() == settings


def test_data_folder_override(data_folder):
    assert paths.data_dir() == data_folder
    assert data_folder.is_dir()


def test_options(capsys):
    args = parse_args(["--dev", "--fake", "--show-gaze", "--no-learning"])
    assert args.dev and args.fake and args.show_gaze and args.no_learning
    with pytest.raises(SystemExit):
        main(["--help"])
    shown = capsys.readouterr().out
    for option in ("--dev", "--fake", "--show-gaze", "--no-learning"):
        assert option in shown


def test_desktop_to_saved_draft(desktop):
    desktop.click_on(GMAIL_ICON)
    assert desktop.place == "inbox"
    desktop.click_on("Asha, Are you free on Sunday?")
    desktop.click_on("Reply")
    desktop.type_text("Yes,\nI would love to come.")
    page = desktop.read_page()
    assert any(node.name == "Draft saved" for node in page.nodes)
    assert desktop.reply_text == "Yes, I would love to come."
    assert desktop.sent == [] and "Send" not in desktop.clicked


def test_desktop_icons_need_a_double_click(desktop):
    desktop.click(desktop.target(GMAIL_ICON).rect.centre)
    assert desktop.place == "desktop"


def test_desktop_menu_text_field_and_scroll(desktop):
    desktop.right_click(desktop.target("Notes").rect.centre)
    assert desktop.snapshot().menu_open
    assert desktop.target("Rename").role == "menuitem"
    desktop.escape()
    assert not desktop.snapshot().menu_open
    desktop.click_on("Search")
    desktop.type_text("lab")
    assert desktop.search_text == "lab"
    desktop.scroll((900, 500), -3)
    assert desktop.scroll_y > 0
    desktop.scroll((900, 500), 5)
    assert desktop.scroll_y == 0


def test_scripted_source_records(source):
    seen = []
    source.start(seen.append)
    source.push(c.Widen(1))
    assert seen == [c.Widen(1)]
    source.learn((1, 2), 0.5, True)
    source.sample_results = [False]
    source.begin_sample("dot", (3, 4))
    assert source.end_sample() is False and source.end_sample() is True
    assert source.learned == [((1, 2), 0.5, True)]
