"""Input layer on made-up numbers: no camera, no MediaPipe, no real screen."""
import time

import numpy as np
import pytest

from secondlook.config import T
from secondlook.contracts import Blink, EyeStatus, Gaze, InputSource, Widen
from secondlook.input import store, webcam
from secondlook.input.detector import COOLDOWN_SECONDS, Detector, head_turned
from secondlook.input.dev import DevSource
from secondlook.input.features import FEATURE_COUNT
from secondlook.input.mapper import Mapper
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


def row_for(point):
    row = np.zeros(FEATURE_COUNT)
    row[0], row[1] = (point[0] - 960) / 9600, (point[1] - 540) / 5400
    return row


def reading(value=NORMAL, point=(960, 540), pose=(0.5, 0.5), place=(0.5, 0.5)):
    return Reading(value, pose, place, row_for(point))


def test_mapper_weight_equals_repeats():
    rng = np.random.default_rng(1)
    rows, targets = rng.normal(0, 0.1, (20, FEATURE_COUNT)), rng.normal(500, 100, (20, 2))
    weighted = Mapper(rows, targets, [3] + [1] * 19)
    repeated = Mapper(np.vstack([rows[:1], rows[:1], rows]),
                      np.vstack([targets[:1], targets[:1], targets]))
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
    status = of(run(source, clock, 0.5, place=(0.6, 0.5)), EyeStatus)[-1]
    assert status.moved and status.note == webcam.NOTE_MOVED


def test_offset(source, clock):
    set_up(source, clock)
    run(source, clock, 1.5)
    assert not source.fix_offset((960, 540), clock.now - 10)      # no rows
    assert not source.fix_offset((1600, 900), clock.now)          # too far
    assert source.fix_offset((1060, 540), clock.now)
    assert abs(of(run(source, clock, 1.0), Gaze)[-1].x - 1060) < 30


def test_learning_and_limit(source, clock):
    set_up(source, clock)
    for _ in range(12):
        run(source, clock, 1.0)
        source.learn((1000, 560), clock.now, corrected=True)
    assert len(source._learned) == T.max_examples
    assert source._learned[-1][2] == T.correction_weight


def test_learning_off(clock, tmp_path):
    source = WebcamSource(False, (1920, 1080), tmp_path / "cal.json", clock)
    set_up(source, clock)
    run(source, clock, 1.0)
    source.learn((1000, 560), clock.now, False)
    assert source._learned == []


def test_save_and_load(source, clock, tmp_path):
    set_up(source, clock)
    run(source, clock, 1.0)
    source.learn((1000, 560), clock.now, False)
    again = WebcamSource(screen=(1920, 1080), path=tmp_path / "cal.json", clock=clock)
    assert again.calibrated()
    assert np.allclose(again._mapper(row_for((500, 300))),
                       source._mapper(row_for((500, 300))))


def test_broken_file_is_ignored(tmp_path):
    path = tmp_path / "cal.json"
    for text in ("", "[1]", '{"version": 1}'):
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
