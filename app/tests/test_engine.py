"""The rules of SECONDLOOK section 4 and the side bar, on FakeDesktop."""
import pytest

from secondlook.config import Settings, T
from secondlook.contracts import Blink, Button, Gaze, Rect, Screen, View, Widen
from secondlook.core import sidebar
from secondlook.core.engine import MOVED, STALE, Engine


class Rig:
    def __init__(self, desktop, source, clock):
        self.desktop, self.source, self.clock = desktop, source, clock
        self.logged = []
        self.engine = Engine(desktop, source, Settings(), self.run,
                             lambda event, **n: self.logged.append((event, n)), clock)

    @staticmethod
    def run(work, done, failed=None):
        done(work())

    def events(self):
        return [event for event, _ in self.logged]

    def look(self, point):
        for _ in range(3):
            self.engine.handle(Gaze(*point, self.clock()))
            self.clock.advance(0.15)
        return self.engine.tick()

    def look_at(self, name):
        return self.look(self.desktop.target(name).rect.centre)

    def blink(self):
        began = self.clock()
        self.clock.advance(0.5)
        self.engine.handle(Blink(self.clock(), began))
        self.clock.advance(0.2)
        return self.engine.tick()

    def widen(self):
        self.clock.advance(0.2)
        self.engine.handle(Widen(self.clock()))
        return self.engine.tick()

    def side(self, button_id):
        button = next(b for b in sidebar.buttons(1920, 1080) if b.id == button_id)
        self.look(button.rect.centre)
        return self.blink()

    def to_mail(self):
        self.desktop.click_on("Gmail (SecondLook)")
        self.desktop.click_on("Asha, Are you free on Sunday?")
        self.desktop.actions.clear()
        self.desktop.clicked.clear()

    def done(self, kind):
        return [a for a in self.desktop.actions if a[0] == kind]


@pytest.fixture
def rig(desktop, source, clock):
    return Rig(desktop, source, clock)


# --- look and blink -----------------------------------------------------------

def test_looking_glows_and_does_nothing_else(rig):
    frame = rig.look_at("Notes")
    assert frame.glow == rig.desktop.target("Notes").rect
    assert not rig.done("click") and len(frame.side) == 6


def test_blink_clicks_and_icons_get_a_double_click(rig):
    rig.look_at("Notes")
    rig.blink()
    assert rig.done("click") == [("click", (75.0, 205.0), True)]
    assert rig.source.learned and not rig.source.learned[0][2]
    assert rig.events() == ["click"]


def test_flash_colours(rig):
    rig.look_at("Notes")
    rig.engine.handle(Widen(rig.clock()))
    assert rig.engine.tick().flash == "orange"
    rig.clock.advance(0.4)
    assert rig.engine.tick().flash is None
    rig.engine.handle(Blink(rig.clock(), rig.clock()))
    assert rig.engine.tick().flash == "green"


def test_blink_takes_what_glowed_before_the_eyes_closed(rig):
    rig.look_at("Notes")
    began = rig.clock()
    rig.look_at("This PC")              # the gaze drags down while closing
    rig.engine.handle(Blink(rig.clock(), began))
    assert rig.desktop.clicked == ["Notes"]


def test_a_target_that_left_the_scan_is_not_clicked(rig):
    rig.look_at("Notes")
    began = rig.clock()
    rig.desktop.icons.remove("Notes")
    rig.clock.advance(0.5)
    rig.engine.handle(Blink(rig.clock(), began))
    assert not rig.done("click")
    assert rig.engine.tick().message == MOVED


def age_scans(rig, seconds):
    """From now on every scan reads as this old."""
    rig.desktop.clock = lambda: rig.clock() - seconds


def test_an_old_scan_is_not_clicked(rig):
    age_scans(rig, T.scan_max_age_seconds + 0.1)
    rig.look_at("Notes")
    assert rig.blink().message == STALE
    assert not rig.done("click") and rig.done("refresh")


def test_a_slow_scan_is_still_clicked(rig):
    age_scans(rig, T.scan_max_age_seconds - 0.1)
    rig.look_at("Notes")
    rig.blink()
    assert rig.desktop.clicked == ["Notes"]


def test_confirm_does_not_click_from_an_old_scan(rig):
    rig.to_mail()
    rig.look_at("Send")
    rig.blink()
    age_scans(rig, T.scan_max_age_seconds + 0.1)
    assert rig.blink().message == STALE
    assert not rig.done("click") and not rig.desktop.sent


def test_nothing_glows_far_from_everything(rig):
    assert rig.look((1200, 500)).glow is None
    rig.blink()
    assert not rig.done("click")


def test_before_click_can_take_over_and_after_click_runs(rig):
    after = []
    rig.engine.before_click(lambda t: t.name == "Notes")
    rig.engine.after_click(lambda t: after.append(t.name))
    rig.look_at("Notes")
    rig.blink()
    assert not rig.done("click") and not after
    rig.look_at("This PC")
    rig.blink()
    assert after == ["This PC"]


# --- risky actions ------------------------------------------------------------

@pytest.mark.parametrize("name", ["Send", "Delete"])
def test_risky_buttons_need_a_second_blink(rig, name):
    rig.to_mail()
    rig.look_at(name)
    frame = rig.blink()
    assert frame.popup is not None and not rig.done("click")
    rig.blink()
    assert rig.desktop.clicked == [name]


def test_the_same_blink_cannot_confirm(rig):
    rig.to_mail()
    rig.look_at("Send")
    began = rig.clock()
    rig.clock.advance(0.5)
    event = Blink(rig.clock(), began)
    rig.engine.handle(event)
    rig.engine.handle(event)
    rig.engine.handle(Blink(rig.clock(), rig.clock() - 0.1))
    assert not rig.done("click") and not rig.desktop.sent


def test_widen_and_time_cancel_a_confirm(rig):
    rig.to_mail()
    rig.look_at("Send")
    rig.blink()
    assert rig.widen().popup is None
    rig.look_at("Send")
    rig.blink()                 # asks again, does not send
    rig.clock.advance(5.1)
    assert rig.engine.tick().popup is None
    assert rig.events().count("cancel") == 2
    assert not rig.desktop.sent and not rig.done("click")


def test_no_setting_skips_the_risk_check(rig):
    rig.engine.settings.ai = False
    rig.to_mail()
    rig.look_at("Delete")
    assert rig.blink().popup is not None


# --- widen --------------------------------------------------------------------

def test_widen_moves_to_the_next_and_zooms_at_two(rig):
    first = rig.look((75, 140)).glow
    assert rig.widen().glow != first
    frame = rig.widen()
    assert frame.zoom is not None and frame.zoom.factor == 1.7
    assert rig.events() == ["widen", "widen", "zoom"]


def test_zoomed_click_lands_on_the_real_spot(rig):
    rig.look((75, 140))
    rig.widen()
    zoom = rig.widen().zoom
    notes = rig.desktop.target("Notes").rect
    frame = rig.look(zoom.to_screen(notes).centre)
    assert frame.glow == zoom.to_screen(notes)
    assert rig.blink().zoom is None
    assert rig.done("click")[0][1] == notes.centre
    assert rig.source.learned[0][0] == pytest.approx(zoom.to_screen(notes).centre)
    assert rig.source.learned[0][2]


def test_zoom_ends_after_eight_seconds(rig):
    rig.look((75, 140))
    rig.widen()
    assert rig.widen().zoom is not None
    rig.clock.advance(8.1)
    assert rig.engine.tick().zoom is None


def test_zoom_ends_on_looking_away(rig):
    rig.look((75, 140))
    rig.widen()
    assert rig.widen().zoom is not None
    rig.engine.handle(Gaze(1500, 900, rig.clock()))
    assert rig.engine.tick().zoom is not None       # only just looked away
    rig.clock.advance(0.45)
    assert rig.engine.tick().zoom is None


def test_one_dot_after_five_misses_then_setup(rig):
    offered = []
    rig.engine.offer_one_dot = lambda: offered.append("dot")
    rig.engine.offer_setup = lambda: offered.append("setup")
    rig.look((75, 140))
    for _ in range(4):
        rig.widen()
    assert not offered
    for _ in range(6):
        rig.widen()
    assert offered == ["dot", "setup"]
    assert rig.events().count("one_dot") == 2


def test_widen_closes_a_menu_after_two_misses(rig):
    rig.side(sidebar.RIGHT)
    rig.look_at("Notes")
    rig.blink()
    assert rig.done("right_click") and rig.desktop.menu_open
    rig.look_at("Open")
    rig.widen()
    rig.widen()
    assert not rig.done("escape")
    rig.widen()
    assert rig.done("escape") and not rig.desktop.menu_open


def test_right_click_is_used_once(rig):
    rig.side(sidebar.RIGHT)
    rig.look_at("Notes")
    rig.blink()
    rig.desktop.menu_open = False
    rig.look_at("This PC")
    rig.blink()
    assert len(rig.done("right_click")) == 1 and len(rig.done("click")) == 1


# --- side bar -----------------------------------------------------------------

def test_side_bar_is_on_the_right_edge_and_scales():
    at_1080 = sidebar.panel(1920, 1080)
    assert (at_1080.w, at_1080.right) == (128, 1920)
    assert sidebar.panel(2560, 1440).w == pytest.approx(128 * 4 / 3)
    assert len(sidebar.buttons(1920, 1080)) == 6


@pytest.mark.parametrize("button, sign", [(sidebar.UP, 1), (sidebar.DOWN, -1)])
def test_scroll_mode(rig, button, sign):
    rig.side(button)
    rig.blink()
    rig.blink()
    assert [a[2] for a in rig.done("scroll")] == [3 * sign] * 2
    assert not rig.done("click")
    rig.widen()
    rig.look_at("Notes")
    rig.blink()
    assert rig.done("click")


def test_scroll_mode_times_out(rig):
    rig.side(sidebar.DOWN)
    rig.clock.advance(10.1)
    assert not any(b.on for b in rig.engine.tick().side)


def test_back(rig):
    rig.side(sidebar.BACK)
    assert rig.done("back")


def test_pause_leaves_only_resume(rig):
    frame = rig.side(sidebar.PAUSE)
    assert frame.paused
    frame = rig.look_at("Notes")
    resume = next(b for b in frame.side if b.id == sidebar.PAUSE)
    assert resume.label == "Resume" and frame.glow == resume.rect
    assert rig.widen().flash is None
    assert not rig.blink().paused
    assert not rig.done("click")


def test_settings(rig):
    opened = []
    rig.engine.open_settings = lambda: opened.append(True)
    rig.side(sidebar.SETTINGS)
    assert opened


# --- screens, busy ------------------------------------------------------------

class Two(Screen):
    def __init__(self, full=True):
        self.full, self.selected = full, []

    def view(self, w, h):
        return View(buttons=(Button("left", "Left", Rect(100, 500, 300, 200)),
                             Button("right", "Right", Rect(1500, 500, 300, 200))),
                    full=self.full)

    def on_select(self, button_id):
        self.selected.append(button_id)


class Bare(Screen):
    blinks = 0

    def on_blink(self, blink):
        self.blinks += 1
        return True


def test_full_screen_stops_scanning_and_ignores_the_radius(rig):
    screen = Two()
    rig.engine.open(screen)
    assert not rig.desktop.scanning
    frame = rig.look((960, 100))
    assert frame.glow is not None and not frame.side and frame.view is not None
    rig.blink()
    assert screen.selected
    rig.engine.close(screen)
    assert rig.desktop.scanning


def test_screen_is_offered_the_blink_first(rig):
    screen = Bare()
    rig.engine.open(screen)
    rig.blink()
    assert screen.blinks == 1


def test_helper_mouse(rig):
    screen = Two(full=False)
    rig.engine.open(screen)
    assert rig.engine.tick().popup is not None
    rig.engine.select("right")
    assert screen.selected == ["right"]


def test_busy_ignores_eyes_and_hides_screens(rig):
    rig.engine.open(Two())
    rig.engine.busy("Reading the mail")
    rig.look((200, 600))
    frame = rig.blink()
    assert frame.view is None and frame.glow is None and frame.message == "Reading the mail"
    rig.engine.busy(None)
    assert rig.engine.tick().view is not None


def test_message_lasts_four_seconds(rig):
    rig.engine.say("Hello")
    rig.clock.advance(3.9)
    assert rig.engine.tick().message == "Hello"
    rig.clock.advance(0.2)
    assert rig.engine.tick().message == ""
