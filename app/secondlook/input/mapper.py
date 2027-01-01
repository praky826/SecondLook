"""Features -> screen position, and smoothing (numbers from the proven scripts)."""
from __future__ import annotations

import numpy as np

RIDGE = 2.0                    # higher = steadier but less reaching
# Smallest spread we believe for each feature, so that a tiny change in something
# that barely moved during setup cannot throw the cursor across the screen.
MIN_SPREAD = np.array([0.015, 0.01, 0.015, 0.01, 0.02, 0.04, 0.04] + [0.06] * 8)


class Mapper:
    """Learns features -> screen position (ridge regression).

    A weight of 3 counts a row exactly as if it were there three times.
    """

    def __init__(self, rows, targets, weights=None):
        rows, targets = np.array(rows, float), np.array(targets, float)
        weights = np.ones(len(rows)) if weights is None else np.array(weights, float)
        self.mean = np.average(rows, 0, weights)
        spread = np.sqrt(np.average((rows - self.mean) ** 2, 0, weights))
        self.std = np.maximum(spread, MIN_SPREAD)
        scaled = (rows - self.mean) / self.std
        self.centre = np.average(targets, 0, weights)
        penalty = RIDGE * np.eye(scaled.shape[1])
        weighted = scaled.T * weights
        self.weights = np.linalg.solve(weighted @ scaled + penalty,
                                       weighted @ (targets - self.centre))

    def __call__(self, row):
        return (row - self.mean) / self.std @ self.weights + self.centre


class Smoother:
    """Steady when your gaze rests, quick when it jumps."""

    def __init__(self):
        self.value = None

    def __call__(self, new, scale):
        if self.value is None:
            self.value = new
        else:
            jump = np.linalg.norm(new - self.value) / scale
            alpha = min(0.6, 0.08 + jump * 1.5)
            self.value = self.value + alpha * (new - self.value)
        return self.value
