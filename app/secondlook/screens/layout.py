"""Placing boxes on a screen, measured on 1920x1080 and scaled to the real size."""
from __future__ import annotations

from ..contracts import Rect

BASE_W, BASE_H = 1920, 1080


class Layout:
    """All arguments are 1920x1080 units; all results are physical pixels."""

    def __init__(self, w: int, h: int) -> None:
        self.sx = w / BASE_W
        self.sy = h / BASE_H

    def rect(self, x: float, y: float, w: float, h: float) -> Rect:
        return Rect(x * self.sx, y * self.sy, w * self.sx, h * self.sy)

    def font(self, size: float) -> int:
        return max(1, round(size * min(self.sx, self.sy)))

    def centred(self, y: float, w: float, h: float) -> Rect:
        """A box in the middle of the screen's width."""
        return self.rect((BASE_W - w) / 2, y, w, h)

    def row(self, count: int, y: float, w: float, h: float, gap: float) -> list[Rect]:
        """count boxes of w by h, side by side, centred as a group."""
        left = (BASE_W - count * w - (count - 1) * gap) / 2
        return [self.rect(left + i * (w + gap), y, w, h) for i in range(count)]

    def grid(self, columns: int, rows: int, x: float, y: float, w: float, h: float,
             gap: float) -> list[Rect]:
        """Equal boxes filling the area (x, y, w, h), row by row."""
        bw = (w - (columns - 1) * gap) / columns
        bh = (h - (rows - 1) * gap) / rows
        return [self.rect(x + c * (bw + gap), y + r * (bh + gap), bw, bh)
                for r in range(rows) for c in range(columns)]
