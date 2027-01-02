"""The first run and the one-dot box, driven without an engine."""
import pytest

from secondlook.config import Settings
from secondlook.contracts import Blink, EyeStatus, SetupResult
from secondlook.screens.first_run import (PRACTICE_SKIP_SECONDS, READY,
                                          READY_SKIPPED, SETUP_POINTS, SKIP,
                                          SKIP_SOON, WEAK_WIDEN, FirstRun,
                                          SetupGame)
from secondlook.screens.layout import Layout
from secondlook.screens.one_dot import OneDot


class Ctx:
    """The parts of the engine these screens use."""

    def __init__(self, desktop, source, clock):
        self.desktop, self.source, self.clock = desktop, source, clock
        self.settings = Settings()
        self.said, self.closed = [], []

    def say(self, message):
        self.said.append(message)

    def close(self, screen):
        self.closed.append(screen)

    def now(self):
        return self.clock()


@pytest.fixture
def ctx(desktop, source, clock):
    return Ctx(desktop, source, clock)


def run(screen, ctx, seconds):
    for _ in range(round(seconds * 30)):
        ctx.clock.advance(1 / 30)
        screen.on_tick(ctx.now())


def status(face=True, bright=True, eyes=True):
    return EyeStatus(0.0, face, bright, eyes, False, False, "")


def blink(screen, ctx):
    return screen.on_blink(Blink(ctx.now(), ctx.now() - 0.45))


def words(screen):
    return " ".join(t.text for t in screen.view(1920, 1080).texts)


def samples(source, kind):
    return [c for c in source.setup_calls if c[0] == "begin_sample" and c[1] == kind]


def until(screen, ctx, done, limit=120.0):
    for _ in range(int(limit * 30)):
        if done():
            return
        run(screen, ctx, 1 / 30)
    raise AssertionError("never got there")


def test_whole_first_run(ctx, source):
    finished = []
    screen = FirstRun(lambda: finished.append(True))
    screen.on_open(ctx)
    assert "stays on this laptop" in words(screen)
    blink(screen, ctx)

    blink(screen, ctx)                              # no status yet: stays
    assert screen.step == "camera"
    screen.on_status(status(face=False))
    blink(screen, ctx)
    assert screen.step == "camera" and "No face" in words(screen)
    screen.on_status(status(bright=False))
    assert "Too dark" in words(screen) and not screen.view(1920, 1080).buttons
    screen.on_status(status())
    source.sample_results = [False]                 # the first dot fails once
    source.setup_result = SetupResult(True, False, "")  # and widening is weak
    blink(screen, ctx)
    assert screen.step == "setup" and source.setup_calls == [("begin_setup",)]

    run(screen, ctx, 0.5)                           # still settling
    assert not samples(source, "dot")
    screen.on_status(status(face=False))
    run(screen, ctx, 10)                            # paused
    assert not samples(source, "dot") and "cannot see your face" in words(screen)
    screen.on_status(status())

    until(screen, ctx, lambda: screen.setup.stage == "blink")
    dots = samples(source, "dot")
    assert len(dots) == len(SETUP_POINTS) + 1
    assert dots[0] == dots[1] and dots[1] != dots[2]
    assert dots[0][2] == pytest.approx((0.06 * 1920, 0.08 * 1080))

    blink(screen, ctx)
    until(screen, ctx, lambda: screen.step == "practice")
    assert len(samples(source, "wide")) == 2        # retried once
    assert WEAK_WIDEN in ctx.said and WEAK_WIDEN in words(screen)
    assert not ctx.settings.first_run_done

    assert blink(screen, ctx) is False              # the engine selects
    screen.on_select("box_b")
    assert screen.practice == 1
    screen.on_select("box_a")
    assert screen.on_widen("box_a") is False and screen.practice == 2
    assert screen.on_widen("box_b") is False and screen.practice == 3
    assert not Settings.load().first_run_done
    screen.on_select("box_a")
    assert Settings.load().first_run_done
    assert finished == [True] and ctx.closed == [screen]


def practice_screen(ctx, step):
    """A first run that has reached the given practice step."""
    finished = []
    screen = FirstRun(lambda: finished.append(True))
    screen.on_open(ctx)
    screen.on_status(status())
    screen._setup_done()
    if step > 1:
        screen.on_select("box_a")
    if step > 2:
        screen.on_widen("box_b")
    assert screen.practice == step
    return screen, finished


def buttons(screen):
    return [b.id for b in screen.view(1920, 1080).buttons]


@pytest.mark.parametrize("step", [1, 2, 3])
def test_way_out_of_a_practice_step(ctx, step):
    screen, finished = practice_screen(ctx, step)
    assert SKIP_SOON in words(screen)
    run(screen, ctx, PRACTICE_SKIP_SECONDS - 1)
    assert buttons(screen) == ["box_a", "box_b"]
    screen.on_select("skip")                        # not offered yet
    assert not finished
    run(screen, ctx, 1.5)
    assert buttons(screen) == ["skip"]
    assert screen.view(1920, 1080).buttons[0].label == SKIP
    assert SKIP_SOON not in words(screen)
    assert blink(screen, ctx) is False              # the engine selects
    screen.on_select("skip")
    assert Settings.load().first_run_done
    assert ctx.said == [READY_SKIPPED]
    assert finished == [True] and ctx.closed == [screen]


def test_way_out_does_not_count_without_a_face(ctx):
    screen, _ = practice_screen(ctx, 1)
    screen.on_status(status(face=False))
    run(screen, ctx, PRACTICE_SKIP_SECONDS * 3)
    assert buttons(screen) == ["box_a", "box_b"]
    screen.on_status(status())
    run(screen, ctx, PRACTICE_SKIP_SECONDS + 0.5)
    assert buttons(screen) == ["skip"]


def test_way_out_clock_restarts_each_step(ctx):
    screen, finished = practice_screen(ctx, 1)
    run(screen, ctx, PRACTICE_SKIP_SECONDS - 1)
    screen.on_select("box_a")
    run(screen, ctx, PRACTICE_SKIP_SECONDS - 1)
    assert buttons(screen) == ["box_a", "box_b"]
    screen.on_widen("box_b")
    run(screen, ctx, PRACTICE_SKIP_SECONDS - 1)
    assert buttons(screen) == ["box_a", "box_b"]
    screen.on_select("box_b")                       # the normal way still works
    assert finished == [True] and ctx.said == [READY]


def test_dot_skipped_after_three_and_too_few_restarts(ctx, source):
    done = []
    game = SetupGame(lambda: done.append(True))
    game.on_open(ctx)
    source.sample_results = [False] * 15            # five dots never work
    until(game, ctx, lambda: game.stage == "again")
    assert game.good == 8 and "Only 8 of 13" in words(game)
    assert len(samples(source, "dot")) == 15 + 8
    blink(game, ctx)
    assert game.stage == "dot" and game.index == 0
    assert source.setup_calls.count(("begin_setup",)) == 2
    until(game, ctx, lambda: game.stage == "blink")
    game.on_select("blink")
    until(game, ctx, lambda: done)
    assert ctx.closed == [game]
    assert source.setup_calls.count(("finish_setup",)) == 1


def test_failed_fit_shows_the_reason(ctx, source):
    game = SetupGame(lambda: None)
    game.on_open(ctx)
    source.setup_result = SetupResult(False, False, "The dots did not fit.")
    until(game, ctx, lambda: game.stage == "blink")
    blink(game, ctx)
    until(game, ctx, lambda: game.stage == "again")
    assert "The dots did not fit." in words(game)
    assert buttons(game) == ["again"]
    blink(game, ctx)                                # a blink alone is enough to retry
    assert game.stage == "dot" and game.index == 0
    assert source.setup_calls.count(("begin_setup",)) == 2


@pytest.mark.parametrize("ok", [True, False])
def test_one_dot(ctx, source, ok):
    calls = []
    screen = OneDot(lambda: calls.append("done"), lambda: calls.append("fail"))
    screen.on_open(ctx)
    source.fix_result = ok
    assert blink(screen, ctx)
    assert source.fixes == [((960, 540), ctx.now() - 0.45)]
    assert calls == ["done" if ok else "fail"] and ctx.closed == [screen]


def test_one_dot_widen_closes(ctx, source):
    calls = []
    screen = OneDot(lambda: calls.append("done"), lambda: calls.append("fail"))
    screen.on_open(ctx)
    assert screen.on_widen("dot")
    assert ctx.closed == [screen] and not calls and not source.fixes


def test_layout_scales():
    left, right = Layout(960, 540).row(2, 100, 400, 200, 100)
    assert (left.x, left.y, left.w, left.h) == (255, 50, 200, 100)
    assert right.x == 505
    assert len(Layout(1920, 1080).grid(3, 2, 0, 0, 300, 200, 0)) == 6
