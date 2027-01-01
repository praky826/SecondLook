"""The only place that converts physical pixels to Qt's logical ones.

Everything shared between the parts of SecondLook is in physical pixels. Qt
works in logical pixels: physical divided by the screen's device pixel ratio
(1.25 at 125% scaling).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QGuiApplication, QPainter

from ..contracts import Point, Rect


def screen_ratio() -> float:
    """The primary screen's device pixel ratio (needs a running QGuiApplication)."""
    screen = QGuiApplication.primaryScreen()
    return float(screen.devicePixelRatio()) if screen is not None else 1.0


def rect(r: Rect, ratio: float) -> QRectF:
    """A physical box in logical pixels."""
    return QRectF(r.x / ratio, r.y / ratio, r.w / ratio, r.h / ratio)


def physical_point(p: QPointF, ratio: float) -> Point:
    """A logical position (a mouse click) in physical pixels."""
    return (p.x() * ratio, p.y() * ratio)


def apply(painter: QPainter, ratio: float) -> None:
    """After this, the painter takes physical pixels."""
    painter.scale(1 / ratio, 1 / ratio)
