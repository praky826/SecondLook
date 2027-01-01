"""Long blinks, widened eyes and turned heads (numbers from the proven scripts)."""
from __future__ import annotations

import math

LONG_BLINK_SECONDS = 0.45
WIDEN_SECONDS = 0.45
WIDEN_FACTOR = 0.65   # wide above this share of the way from normal to wide
CLOSED_RATIO = 0.55   # eyes count as closed below 55% of normal openness
COOLDOWN_SECONDS = 0.8
TURN_LIMIT = 0.12     # how far the head may turn before eye actions pause
NOD_LIMIT = 0.12      # same for looking up or down


def head_turned(pose, straight):
    return abs(pose[0] - straight[0]) > TURN_LIMIT or abs(pose[1] - straight[1]) > NOD_LIMIT


class Detector:
    """Turns a stream of openness values into 'blink' and 'widen' events."""

    def __init__(self, normal, wide=None, blink_seconds=LONG_BLINK_SECONDS,
                 widen_factor=WIDEN_FACTOR):
        """wide None: widening is never reported (not set up yet)."""
        self.normal, self.wide = normal, wide
        self.blink_seconds = blink_seconds
        self.widen_factor = widen_factor
        self.closed_since = None
        self.wide_since = None
        self.blink_fired = False
        self.widen_fired = False
        self.quiet_until = 0.0

    @property
    def closed_below(self):
        return self.normal * CLOSED_RATIO

    @property
    def wide_above(self):
        if self.wide is None:
            return math.inf
        return self.normal + self.widen_factor * (self.wide - self.normal)

    def pause(self, now):
        """Forget anything half-done, and wait a moment before widening counts."""
        self.closed_since, self.wide_since = None, None
        self.blink_fired = self.widen_fired = False
        self.quiet_until = now + COOLDOWN_SECONDS

    def update(self, value, now):
        event = None
        if value < self.closed_below:
            self.wide_since, self.widen_fired = None, False
            if self.closed_since is None:
                self.closed_since = now
            elif not self.blink_fired and now - self.closed_since >= self.blink_seconds:
                self.blink_fired, event = True, "blink"
        else:
            if self.blink_fired:
                # Eyes often open extra wide after a blink, so ignore that.
                self.quiet_until = now + COOLDOWN_SECONDS
            self.closed_since, self.blink_fired = None, False
            if value > self.wide_above and now >= self.quiet_until:
                if self.wide_since is None:
                    self.wide_since = now
                elif not self.widen_fired and now - self.wide_since >= WIDEN_SECONDS:
                    self.widen_fired, event = True, "widen"
            else:
                self.wide_since, self.widen_fired = None, False
        return event
