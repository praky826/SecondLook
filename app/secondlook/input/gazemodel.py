"""Eye features + head -> screen position.

The features give the direction of the line of sight inside the head, as two tangents
(right, down), by ridge regression on the setup dots. The head's turn and place then
say where that line meets the screen. So a head that has moved since setup is
calculated, not guessed. 0.03 of a tangent is about 1.7 degrees or 100 px.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np

from .headpose import rotation

DEFAULT_WIDTH_MM = 320.0       # screen width when Windows does not tell
SCREEN_TOP = 10.0              # mm from the camera down to the top of the picture
RIDGE = 0.005                  # higher = steadier but less reaching
# Smallest spread we believe for each feature, so that a tiny change in something
# that barely moved during setup cannot throw the cursor across the screen.
MIN_SPREAD = np.array([0.015, 0.01, 0.015, 0.01, 0.01, 0.01] + [0.06] * 8 + [0.3] * 2)
LID = 0.01                     # how strongly "wider eyes" is kept out of the gaze

MIN_GAP = 0.015                # a widen must open the lids this much (eye widths)

# What one look at a known place tells us (tangents).
OFFSET_SD, SLOPE_SD = 0.012, 0.05    # size of the corrections we expect
FIX_SD, CLICK_SD = 0.02, 0.03        # error of one dot fix, of one click
AGE = 0.05                     # each later click makes a click count less
DOUBT = 2.0                    # a look this many errors from the others counts little
KEEP_CLICKS = 20

DOT_ERROR = 0.06               # a dot this far off, and DOT_RATIO x the others, is dropped
DOT_RATIO = 4.0
MAX_BAD_DOTS = 2
MIN_FIT_DOTS = 7
HOPELESS = 0.85                # error as a share of always guessing the middle


def _gap(rows):
    """Lower lid minus upper lid."""
    return rows[..., 5] - rows[..., 4]


class Geometry:
    """Between screen points (px) and directions in the head."""

    def __init__(self, screen, width_mm=DEFAULT_WIDTH_MM):
        self.middle = screen[0] / 2
        self.width_mm = width_mm
        self.mm = width_mm / screen[0]

    def direction(self, point, head) -> np.ndarray:
        on_screen = np.array([(point[0] - self.middle) * self.mm,
                              SCREEN_TOP + point[1] * self.mm, 0.0])
        sight = rotation(head[:3]).T @ (on_screen - head[3:])
        return sight[:2] / -sight[2]

    def point(self, direction, head) -> np.ndarray:
        sight = rotation(head[:3]) @ np.array([direction[0], direction[1], -1.0])
        ahead = max(-sight[2], 0.2)         # never along the screen or away from it
        x, y = head[3:5] + sight[:2] * head[5] / ahead
        return np.array([x / self.mm + self.middle, (y - SCREEN_TOP) / self.mm])


class GazeModel:
    """Learns features -> direction. weights say how much each row counts. lid is how
    the features change when the eyes are opened wide: that must not move the gaze."""

    def __init__(self, rows, directions, weights, lid=None):
        rows, directions = np.array(rows, float), np.array(directions, float)
        weights = np.array(weights, float) / np.sum(weights)
        self.mean = weights @ rows
        self.std = np.maximum(np.sqrt(weights @ (rows - self.mean) ** 2), MIN_SPREAD)
        scaled = (rows - self.mean) / self.std
        self.centre = weights @ directions
        square = (scaled.T * weights) @ scaled + RIDGE * np.eye(rows.shape[1])
        if lid is not None:
            square += LID * np.outer(lid / self.std, lid / self.std)
        self.weights = np.linalg.solve(square,
                                       (scaled.T * weights) @ (directions - self.centre))
        # How far the lids are apart for each direction, to tell a widen from looking up.
        aside = np.column_stack([np.ones(len(rows)), self.raw(rows) - self.centre])
        self.lids = np.linalg.solve((aside.T * weights) @ aside + 1e-6 * np.eye(3),
                                    (aside.T * weights) @ _gap(rows))
        self.wide_gap = 0.0 if lid is None else float(_gap(lid))
        self.correction = np.zeros((3, 2))  # shift, then stretch by right and by down

    def raw(self, row) -> np.ndarray:
        return (row - self.mean) / self.std @ self.weights + self.centre

    def widened(self, row) -> float:
        """0: lids as usual for where the eyes look. 1: as wide as in setup's widen."""
        if self.wide_gap < MIN_GAP:
            return 0.0
        usual = self.lids @ np.array([1.0, *(self.raw(row) - self.centre)])
        return float(_gap(row) - usual) / self.wide_gap

    def __call__(self, row) -> np.ndarray:
        raw = self.raw(row)
        return raw + np.array([1.0, *(raw - self.centre)]) @ self.correction

    def correct(self, looks) -> None:
        """looks: (raw direction, true direction, error we expect), oldest first.

        Finds the small shift and stretch that explain them best, starting from "no
        correction". A look that disagrees with the others hardly counts.
        """
        self.correction = np.zeros((3, 2))
        if not looks:
            return
        ages = np.arange(len(looks))[::-1]
        a = np.array([[1.0, *(raw - self.centre)] for raw, _, _ in looks])
        y = np.array([true - raw for raw, true, _ in looks])
        sd = np.array([sd for *_, sd in looks]) * (1 + AGE * ages)
        sure = len(looks) >= 3 or looks[0][2] <= FIX_SD
        weights = sd ** -2.0
        for _ in range(8):
            # The larger the shift, the more of it is believed.
            shift = np.average(y, axis=0, weights=weights) if sure else np.zeros(2)
            offset_sd = max(OFFSET_SD, np.linalg.norm(shift))
            prior = np.diag([offset_sd ** -2, SLOPE_SD ** -2, SLOPE_SD ** -2])
            self.correction = np.linalg.solve((a.T * weights) @ a + prior,
                                              (a.T * weights) @ y)
            off = np.linalg.norm(y - a @ self.correction, axis=1) / sd
            usual = max(1.0, np.median(off) / 1.2) if len(looks) >= 3 else 1.0
            weights = (sd * usual) ** -2.0 / (1 + (off / usual / DOUBT) ** 2)


def check_dots(rows, directions, weights, dots) -> tuple[list, float]:
    """Predict each dot from the others. dots says which dot each row belongs to.

    Returns the dots that do not fit, and the typical error of the rest as a share of
    always answering "the middle" (near 1: the eyes said nothing about the dots).
    """
    rows, directions = np.array(rows, float), np.array(directions, float)
    weights, dots = np.array(weights, float), np.array(dots)
    names = [int(k) for k in np.unique(dots)]

    def errors(gone):
        out = {}
        for k in names:
            used, here = ~np.isin(dots, [*gone, k]), dots == k
            model = GazeModel(rows[used], directions[used], weights[used])
            out[k] = float(np.linalg.norm(
                np.median(model.raw(rows[here]) - directions[here], axis=0)))
        return out

    def rest(found, gone) -> np.ndarray:
        return np.array([v for k, v in found.items() if k not in gone])

    def too_far(found, gone) -> float:
        return max(DOT_ERROR, DOT_RATIO * float(np.median(rest(found, gone))))

    best, found = (), errors(())
    for count in range(1, MAX_BAD_DOTS + 1):
        if len(names) - count < MIN_FIT_DOTS or rest(found, best).max() < DOT_ERROR:
            break                           # all others fit: no need to search further
        # Bad dots can hide each other, so every pair is tried, not the worst one twice.
        tries = [(gone, errors(gone)) for gone in combinations(names, count)]
        gone, without = min(tries, key=lambda t: rest(t[1], t[0]).sum())
        if min(without[k] for k in gone) >= too_far(without, gone):
            best, found = gone, without
    middle = np.median(np.linalg.norm(directions - directions.mean(0), axis=1))
    return list(best), float(np.median(rest(found, best)) / middle)


class Fixation:
    """Averages the gaze while the eyes rest and jumps when they have moved."""

    JUMP, MOST = 0.06, 0.15     # share of the screen width: smallest and largest "moved"
    SECONDS = 0.7               # averaged at most

    def __init__(self) -> None:
        self.rest: list = []    # (time, point) since the eyes came to rest
        self.away: list = []    # new points far from there
        self.value = None
        self.noise = 0.0

    def __call__(self, new, now: float, width: float) -> np.ndarray:
        if self.value is None:
            self.rest, self.value = [(now, new)], new
            return new
        far = float(np.linalg.norm(new - self.value))
        if far > max(self.JUMP * width, min(4 * self.noise, self.MOST * width)):
            self.away.append((now, new))
            if len(self.away) >= 2:         # one far point alone is noise
                self.rest, self.away = self.away, []
        else:
            self.away = []
            self.rest.append((now, new))
            self.noise += 0.05 * (far - self.noise)
        self.rest = [p for p in self.rest if now - p[0] <= self.SECONDS] or self.rest[-1:]
        self.value = np.mean([p for _, p in self.rest], axis=0)
        return self.value
