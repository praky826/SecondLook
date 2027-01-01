"""Which thing glows: ranking, the switch delay, freezing after a widen.

Plain geometry and timing. Targets and gaze are in the same coordinates (real
screen pixels; while zoomed the caller maps the gaze back first).
"""
from __future__ import annotations

import math

from ..config import T
from ..contracts import Point, Target

_SLACK = 1e-6       # so that "0.12 s later" is not lost to rounding


def rank(targets: list[Target], gaze: Point, radius: float | None) -> list[Target]:
    """The likeliest targets first, at most T.max_candidates of them.

    radius None means no limit: something always glows."""
    near = [t for t in targets if radius is None or t.rect.distance(gaze) <= radius]
    near.sort(key=lambda t: t.rect.distance(gaze)
              + T.centre_weight * math.dist(gaze, t.rect.centre))
    return near[:T.max_candidates]


class Candidates:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Forget everything: the next update glows at once."""
        self.current: str | None = None
        self.anchor: Point | None = None    # where the last widen happened
        self._away_since: float | None = None
        self._ranked: list[str] = []
        self.unfreeze()

    def unfreeze(self) -> None:
        self._frozen: list[str] | None = None
        self._pending: tuple[str | None, float] | None = None

    @property
    def frozen(self) -> bool:
        return self._frozen is not None

    def update(self, targets: list[Target], gaze: Point | None, now: float,
               radius: float | None) -> bool:
        """Set self.current. True if the gaze has just moved away from the place
        of the last widen (or zoom), which releases the frozen list."""
        released = self._moved_away(gaze, now)
        if released:
            self.anchor = None
            self.unfreeze()
        present = {t.id for t in targets}
        self._ranked = [] if gaze is None else [t.id for t in rank(targets, gaze, radius)]

        if self._frozen is not None:
            kept = [i for i in self._frozen if i in present]
            if kept:
                if self.current not in kept:
                    at = self._frozen.index(self.current) if self.current in self._frozen else 0
                    after = [i for i in self._frozen[at:] if i in present]
                    self.current = after[0] if after else kept[0]
                self._frozen = kept
                return released
            self.unfreeze()

        best = self._ranked[0] if self._ranked else None
        if gaze is None or self.current is None or self.current not in present:
            self.current, self._pending = best, None
        elif best == self.current:
            self._pending = None
        elif self._pending is None or self._pending[0] != best:
            self._pending = (best, now)
        elif now - self._pending[1] >= T.glow_switch_seconds - _SLACK:
            self.current, self._pending = best, None
        return released

    def widen(self, gaze: Point | None) -> str | None:
        """"No, next one": freeze the list and move on; after the last, the first."""
        if gaze is not None:
            self.anchor, self._away_since = gaze, None
        if self._frozen is None:
            ids = list(self._ranked)
            if self.current is not None and self.current not in ids:
                ids = [self.current, *ids][:T.max_candidates]
            if not ids:
                return self.current
            self._frozen = ids
        at = self._frozen.index(self.current) if self.current in self._frozen else -1
        self.current = self._frozen[(at + 1) % len(self._frozen)]
        self._pending = None
        return self.current

    def _moved_away(self, gaze: Point | None, now: float) -> bool:
        if (self.anchor is None or gaze is None
                or math.dist(gaze, self.anchor) <= T.release_distance):
            self._away_since = None
            return False
        if self._away_since is None:
            self._away_since = now
        return now - self._away_since >= T.release_seconds - _SLACK
