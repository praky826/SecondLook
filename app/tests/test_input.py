"""Input layer on made-up numbers: no camera, no MediaPipe, no real screen."""
import json
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

from secondlook.contracts import Blink, EyeStatus, Gaze, InputSource, Widen
from secondlook.input import features, headpose, store, webcam
from secondlook.input.detector import COOLDOWN_SECONDS, Detector, head_turned
from secondlook.input.dev import DevSource
from secondlook.input.features import FEATURE_COUNT
from secondlook.input.gazemodel import (KEEP_CLICKS, Fixation, GazeModel, Geometry)
from secondlook.input.webcam import Reading, WebcamSource

NORMAL, WIDE, SHUT = 0.30, 0.42, 0.05
STEP = 1 / 30


def feed(detector, value, start, seconds):
    """Feed a steady value; return [(time, event)]."""
    out = []
    for i in range(int(round(seconds / STEP)) + 1):
        now = start + i * STEP
        event = detector.update(value, now)
        if event:
            out.append((now, event))
    return out


@pytest.mark.parametrize("seconds", [0.35, 0.45, 0.7])
def test_blink_timing(seconds):
    assert feed(Detector(NORMAL, WIDE, seconds), SHUT, 10.0, seconds - 0.05) == []
    events = feed(Detector(NORMAL, WIDE, seconds), SHUT, 10.0, 2.0)
    assert [e for _, e in events] == ["blink"]
    assert seconds - 1e-9 <= events[0][0] - 10.0 <= seconds + 2 * STEP


def test_widen_timing_and_once():
    events = feed(Detector(NORMAL, WIDE), WIDE, 10.0, 2.0)
    assert [e for _, e in events] == ["widen"]
    assert events[0][0] - 10.0 >= 0.45 - 1e-9


def test_widen_factor():
    value = NORMAL + 0.7 * (WIDE - NORMAL)
    assert feed(Detector(NORMAL, WIDE, widen_factor=0.65), value, 0.0, 1.0)
    assert not feed(Detector(NORMAL, WIDE, widen_factor=0.8), value, 0.0, 1.0)


def test_cooldown_after_blink():
    detector = Detector(NORMAL, WIDE)
    feed(detector, SHUT, 10.0, 0.6)
    assert feed(detector, WIDE, 10.7, COOLDOWN_SECONDS - 0.1) == []
    assert [e for _, e in feed(detector, WIDE, 11.6, 0.6)] == ["widen"]


def test_head_turn_limits():
    assert not head_turned((0.6, 0.5), (0.5, 0.5))
    assert head_turned((0.63, 0.5), (0.5, 0.5))
    assert head_turned((0.5, 0.37), (0.5, 0.5))


HOME = np.array([0.1, 0.0, 0.0, 10.0, -20.0, 580.0])    # turn (radians), place (mm)
GEOMETRY = Geometry((1920, 1080))


def row_for(point, head=HOME, gap=0.0):
    """Features that follow the direction in the head, as a perfect eye would."""
    right, down = GEOMETRY.direction(point, head)
    row = np.zeros(FEATURE_COUNT)
    row[0], row[2], row[1], row[3] = right, right, down, down
    row[4], row[5] = -gap / 2, gap / 2
    return row


def reading(value=NORMAL, point=(960, 540), pose=(0.5, 0.5), head=HOME):
    return Reading(value, pose, row_for(point, head, value), head)


def test_model_weight_equals_repeats():
    rng = np.random.default_rng(1)
    rows, aims = rng.normal(0, 0.1, (20, FEATURE_COUNT)), rng.normal(0, 0.1, (20, 2))
    weighted = GazeModel(rows, aims, [3] + [1] * 19)
    repeated = GazeModel(np.vstack([rows[:1], rows[:1], rows]),
                         np.vstack([aims[:1], aims[:1], aims]), [1] * 22)
    assert np.allclose(weighted(rows[5]), repeated(rows[5]))


DOTS = [(x, y) for y in (86, 540, 994) for x in (115, 960, 1805)]


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def run(source, clock, seconds, **kwargs):
    events = []
    for _ in range(int(round(seconds / STEP))):
        clock.now += STEP
        events += source.process(reading(**kwargs), clock.now)
    return events


def set_up(source, clock, wide=WIDE):
    source.begin_setup()
    for dot in DOTS:
        source.begin_sample("dot", dot)
        run(source, clock, 0.5, point=dot)
        assert source.end_sample()
    source.begin_sample("wide")
    run(source, clock, 0.5, value=wide)
    assert source.end_sample()
    return source.finish_setup()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def source(clock, tmp_path):
    return WebcamSource(screen=(1920, 1080), path=tmp_path / "cal.json", clock=clock)


def of(events, kind):
    return [e for e in events if isinstance(e, kind)]


def test_blink_before_setup_no_gaze_no_widen(source, clock):
    events = run(source, clock, 1.0) + run(source, clock, 1.5, value=WIDE)
    assert not of(events, Widen) and not of(events, Gaze)
    run(source, clock, 1.0)
    blinks = of(run(source, clock, 1.0, value=SHUT), Blink)
    assert len(blinks) == 1
    assert blinks[0].t - blinks[0].began >= 0.45 - 1e-9


def test_status_about_five_times_a_second(source, clock):
    assert 4 <= len(of(run(source, clock, 1.0), EyeStatus)) <= 6


def test_short_sample_is_repeated(source):
    source.begin_sample("dot", (100, 100))
    assert not source.end_sample()
    assert not source.finish_setup().ok


def test_setup_gives_gaze_and_widen(source, clock):
    result = set_up(source, clock)
    assert result.ok and result.widen_ok and source.calibrated()
    run(source, clock, 1.5)
    gaze = of(run(source, clock, 1.0, point=(500, 300)), Gaze)[-1]
    assert abs(gaze.x - 500) < 120 and abs(gaze.y - 300) < 120
    assert of(run(source, clock, 1.0, value=WIDE), Widen)


def test_weak_widen_can_be_retried(source, clock):
    result = set_up(source, clock, wide=NORMAL * 1.02)
    assert result.ok and not result.widen_ok
    source.begin_sample("wide")
    run(source, clock, 0.5, value=WIDE)
    assert source.end_sample() and source.finish_setup().widen_ok


def test_no_gaze_while_closing_or_turned(source, clock):
    set_up(source, clock)
    closing = NORMAL * 0.55 * 1.2
    assert not of(run(source, clock, 0.5, value=closing), Gaze)
    events = run(source, clock, 1.0, value=SHUT, pose=(0.8, 0.5))
    assert not of(events, Gaze) and not of(events, Blink)
    assert of(events, EyeStatus)[-1].turned


def test_moved_note(source, clock):
    set_up(source, clock)
    near = HOME + [0, 0, 0, 30, 0, -50]
    assert not of(run(source, clock, 0.5, head=near), EyeStatus)[-1].moved
    for change in ([0, 0, 0, 90, 0, 0], [0, 0, 0, 0, 0, -200], [0, 0, 0.3, 0, 0, 0]):
        status = of(run(source, clock, 0.5, head=HOME + change), EyeStatus)[-1]
        assert status.moved and status.note == webcam.NOTE_MOVED
    assert source.fix_offset((960, 540), clock.now)             # a fix is the new normal
    assert not of(run(source, clock, 0.5, head=HOME + change), EyeStatus)[-1].moved


def gaze_at(source, clock, point, **kwargs):
    run(source, clock, 1.0, point=point, **kwargs)
    last = of(run(source, clock, 0.2, point=point, **kwargs), Gaze)[-1]
    return np.array([last.x, last.y])


def test_offset(source, clock):
    set_up(source, clock)
    run(source, clock, 1.5)
    assert not source.fix_offset((960, 540), clock.now - 10)      # no rows
    assert not source.fix_offset((1600, 900), clock.now)          # too far
    before = gaze_at(source, clock, (960, 540))
    assert source.fix_offset((1260, 540), clock.now)              # clearly off: mostly believed
    assert 230 < (gaze_at(source, clock, (960, 540)) - before)[0] <= 300
    assert source.fix_offset((980, 540), clock.now)               # nearly right: hardly changed
    assert abs((gaze_at(source, clock, (960, 540)) - before)[0]) < 20


def test_moved_head_is_calculated(source, clock):
    set_up(source, clock)
    for change in ([0, 0, 0, 0, 0, -100], [0, 0.09, 0, 0, 0, 0], [0.09, 0, 0, 0, 0, 0],
                   [0, 0, 0.17, 0, 0, 0], [0, 0, 0, 50, 20, 0]):
        for point in ((300, 200), (1500, 900)):
            assert np.linalg.norm(gaze_at(source, clock, point, head=HOME + change) - point) < 40


@pytest.mark.parametrize("missed", [(2,), (1, 8)])
def test_bad_dots_are_left_out(source, clock, missed):
    source.begin_setup()
    dots = DOTS + [(500, 300), (1400, 300), (500, 800), (1400, 800)]
    for k, dot in enumerate(dots):
        source.begin_sample("dot", dot)
        run(source, clock, 0.5, point=dots[k - 1] if k in missed else dot)  # eyes still there
        assert source.end_sample()
    source.begin_sample("wide")
    run(source, clock, 0.5, value=WIDE)
    assert source.end_sample()
    result = source.finish_setup()
    assert result.ok and webcam.NOTE_DOT in result.note
    for k in missed:
        assert np.linalg.norm(gaze_at(source, clock, dots[k]) - dots[k]) < 60


def test_setup_without_looking_is_refused(source, clock):
    set_up(source, clock)
    old = source._model
    rng = np.random.default_rng(3)
    source.begin_setup()
    for dot in DOTS:
        source.begin_sample("dot", dot)
        run(source, clock, 0.5, point=rng.uniform((0, 0), (1920, 1080)))
        assert source.end_sample()
    result = source.finish_setup()
    assert not result.ok and result.note == webcam.NOTE_HOPELESS
    assert source._model is old                                 # the old one stays in use


def test_widening_holds_the_gaze(source, clock):
    set_up(source, clock)
    run(source, clock, 2.0)
    before = gaze_at(source, clock, (960, 540))
    # The lids pull the estimate up while they widen.
    events = run(source, clock, 0.8, value=WIDE, point=(1000, 250))
    assert of(events, Widen)
    assert all(np.linalg.norm(np.array([g.x, g.y]) - before) < 1 for g in of(events, Gaze))
    late = of(run(source, clock, 2.0, value=WIDE, point=(1000, 250)), Gaze)[-1]
    assert late.y < 400                                         # not held for ever


def test_a_gaze_from_before_a_pause_is_not_held(source, clock):
    set_up(source, clock)
    run(source, clock, 2.0, point=(960, 900))
    for _ in range(90):                                         # away for 3 seconds
        clock.now += STEP
        source.process(None, clock.now)
    back = of(run(source, clock, 0.2, value=WIDE, point=(960, 300)), Gaze)[-1]
    assert back.y < 500


def test_learning_and_limit(source, clock):
    set_up(source, clock)
    for _ in range(KEEP_CLICKS + 2):
        run(source, clock, 1.0)
        source.learn((1000, 560), clock.now, corrected=True)
    assert len(source._looks) == KEEP_CLICKS


def test_learning_ignores_the_look_before(source, clock):
    set_up(source, clock)
    for k in range(6):
        run(source, clock, 1.0, point=(300, 200))
        run(source, clock, 0.4, point=(1500, 900))              # a quick, correct click
        source.learn((1500, 900), clock.now, corrected=False)
    assert np.linalg.norm(gaze_at(source, clock, (960, 540)) - (960, 540)) < 30


def test_one_wrong_click_does_little(source, clock):
    set_up(source, clock)
    for k, dot in enumerate(DOTS[:5]):
        run(source, clock, 1.0, point=dot)
        told = dot if k < 4 else (dot[0] - 300, dot[1])
        source.learn(told, clock.now, corrected=k == 4)
    assert np.linalg.norm(gaze_at(source, clock, (960, 540)) - (960, 540)) < 40


def test_learning_off(clock, tmp_path):
    source = WebcamSource(False, (1920, 1080), tmp_path / "cal.json", clock)
    set_up(source, clock)
    run(source, clock, 1.0)
    source.learn((1000, 560), clock.now, False)
    assert source._looks == []


def test_save_and_load(source, clock, tmp_path):
    set_up(source, clock)
    run(source, clock, 1.0)
    source.learn((1000, 560), clock.now, False)
    again = WebcamSource(screen=(1920, 1080), path=tmp_path / "cal.json", clock=clock)
    assert again.calibrated()
    row = row_for((500, 300))
    assert np.allclose(again._model(row), source._model(row))
    assert np.allclose(again._home, source._home)
    before = gaze_at(source, clock, (500, 300))
    assert np.allclose(gaze_at(again, clock, (500, 300)), before, atol=2)


def test_old_calibration_asks_for_setup(tmp_path, clock):
    path = tmp_path / "cal.json"
    path.write_text(json.dumps({
        "version": 1, "screen": [1920, 1080], "normal": 0.3, "wide": 0.4,
        "straight": [0.5, 0.5], "place": [0.5, 0.5], "offset": [0, 0],
        "rows": [[0.0] * 15] * 9, "targets": [[0, 0]] * 9, "learned": []}))
    source = WebcamSource(screen=(1920, 1080), path=path, clock=clock)
    assert not source.calibrated()
    assert not of(run(source, clock, 1.0), Gaze)
    assert set_up(source, clock).ok and store.load(path)["version"] == 2


@pytest.mark.parametrize("now_mm, kept", [(344, True), (350, True), (531, False),
                                          (webcam.DEFAULT_WIDTH_MM, True)])
def test_a_screen_of_another_width_needs_setup(source, clock, tmp_path, monkeypatch,
                                               now_mm, kept):
    source._width_mm = 344.0
    set_up(source, clock)
    again = WebcamSource(path=tmp_path / "cal.json", clock=clock)
    monkeypatch.setattr(webcam, "screen_size", lambda: (1920, 1080))
    monkeypatch.setattr(webcam, "screen_width_mm", lambda: float(now_mm))
    monkeypatch.setattr(again, "_run", lambda emit, stop: None)
    again.start(lambda event: None)
    again.stop()
    assert again.calibrated() == kept


class WindowsCall:
    """A made-up Windows function: it can be called and its types can be set."""

    def __init__(self, answer):
        self.answer = answer

    def __call__(self, *args):
        return self.answer(*args)


@pytest.mark.parametrize("reported, used", [(0, 320), (5000, 320), (344, 344)])
def test_screen_width_from_windows(monkeypatch, reported, used):
    released = []
    user32 = SimpleNamespace(
        GetDC=WindowsCall(lambda window: 7),
        ReleaseDC=WindowsCall(lambda window, dc: released.append(dc)))
    gdi32 = SimpleNamespace(GetDeviceCaps=WindowsCall(
        lambda dc, what: reported if (dc, what) == (7, 4) else -1))
    monkeypatch.setitem(sys.modules, "ctypes", SimpleNamespace(
        WinDLL={"user32": user32, "gdi32": gdi32}.__getitem__,
        c_void_p=object, c_int=int))
    monkeypatch.setattr(webcam.sys, "platform", "win32")
    assert webcam.reported_width_mm() == reported
    assert webcam.screen_width_mm() == used
    assert released == [7, 7]


def test_screen_width_when_windows_cannot_be_asked(monkeypatch):
    def broken(name):
        raise OSError(name)

    monkeypatch.setitem(sys.modules, "ctypes", SimpleNamespace(WinDLL=broken))
    monkeypatch.setattr(webcam.sys, "platform", "win32")
    assert webcam.reported_width_mm() is None
    assert webcam.screen_width_mm() == webcam.DEFAULT_WIDTH_MM


def test_smoothing_does_not_depend_on_camera_speed():
    for fps in (10, 30):
        smooth, now = Fixation(), 0.0
        for _ in range(fps):
            now += 1 / fps
            smooth(np.array([300.0, 500.0]), now, 1920)
        smooth(np.array([900.0, 500.0]), now + 0.01, 1920)          # one stray picture
        assert smooth.value[0] == 300
        smooth(np.array([300.0, 500.0]), now + 0.02, 1920)
        for k in (1, 2):
            smooth(np.array([900.0, 500.0]), now + 0.02 + k / fps, 1920)
        assert smooth.value[0] == 900                               # two in a row: a jump


def picture(turn=(0, 0, 0), place=(0, 0, 580), iris=0.0):
    """Landmarks of the canonical face, seen by the camera."""
    matrix, points = headpose.rotation(np.array(turn, float)), {}
    for i, p in zip(headpose.RIGID, headpose.MODEL):
        points[i] = p
    for (a, b, *pairs), centre in zip(features.EYES, features.IRIS):
        middle = (points[a] + points[b]) / 2 + [0, 0, features.EYE_DEPTH]
        points[centre] = middle + [iris, 0, 0]
        for top, bottom in pairs:
            points[top], points[bottom] = middle + [0, -5, 0], middle + [0, 4, 0]
    out, focal = {}, headpose.focal(640)
    for i, p in points.items():
        x, y, z = matrix @ p + place
        out[i] = SimpleNamespace(x=0.5 + focal * x / z / 640, y=0.5 + focal * y / z / 480, z=0)
    return out


def test_head_is_found_and_taken_out_of_the_features():
    straight = features.head(picture(iris=2), 640, 480)
    rest = features.features(picture(iris=2), {}, 640, 480, straight)
    for turn, place in (((0.1, 0, 0), (0, 0, 580)), ((0, -0.15, 0.1), (60, -30, 480)),
                        ((0, 0, 0.2), (0, 0, 700))):
        face = picture(turn, place, 2)
        found = features.head(face, 640, 480)
        assert np.allclose(found[:3], turn, atol=1e-3) and np.allclose(found[3:], place, atol=1)
        assert np.allclose(features.features(face, {}, 640, 480, found)[:6], rest[:6], atol=6e-3)
    face = {i: SimpleNamespace(x=0.5, y=0.5, z=0) for i in picture()}
    assert features.head(face, 640, 480) is None


def test_broken_file_is_ignored(tmp_path):
    path = tmp_path / "cal.json"
    for text in ("", "[1]", '{"version": 1}', '{"version": 2}'):
        path.write_text(text)
        assert store.load(path) is None


def wait_for(events, wanted, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if any(wanted(e) for e in list(events)):
            return True
        time.sleep(0.02)
    return False


def test_starts_without_a_camera(source, monkeypatch):
    cv2 = pytest.importorskip("cv2")

    class NoCamera:
        def __init__(self, *args):
            pass

        def isOpened(self):
            return False

        def release(self):
            pass

    monkeypatch.setattr(cv2, "VideoCapture", NoCamera)
    source._clock = time.monotonic
    events = []
    source.start(events.append)
    try:
        assert wait_for(events, lambda e: getattr(e, "note", "") == webcam.NOTE_NO_CAMERA)
    finally:
        source.stop()


def test_dev_source():
    source, events = DevSource(lambda: (12, 34)), []
    assert isinstance(source, InputSource) and isinstance(WebcamSource(), InputSource)
    source.start(events.append)
    try:
        assert wait_for(events, lambda e: isinstance(e, Gaze) and (e.x, e.y) == (12, 34))
        assert of(events, EyeStatus)
        source.blink()
        source.widen()
        assert of(events, Blink) and of(events, Widen)
    finally:
        source.stop()
    assert source.calibrated() and source.finish_setup().ok and source.end_sample()
