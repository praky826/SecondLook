"""The made-up desktop in a normal window, with SecondLook drawn on top of it.

It stands where ui.overlay.Overlay stands on real Windows (show_frame, close,
on_mouse), so the picture and the gaze stay together wherever the window is and
whatever its size: everything is drawn in FakeDesktop's 1920x1080 units and
scaled to fit.
"""
from __future__ import annotations

import time
from typing import Any, Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QApplication, QWidget

from ..contracts import Frame, Point
from ..ui import painter, theme
from .desktop import FakeDesktop

LABEL = "Made-up desktop"
_WALL, _BAR, _PAGE, _BOX = "#2d6f8f", "#1f2033", "#f4f5f9", "#ffffff"
_LIGHT = "#ffffff"


class FakeWindow(QWidget):
    """on_blink and on_widen, if given, are called by the B and W keys."""

    def __init__(self, desktop: FakeDesktop, on_close: Callable[[], None],
                 on_blink: Callable[[], None] | None = None,
                 on_widen: Callable[[], None] | None = None) -> None:
        super().__init__()
        self.setWindowTitle(f"{LABEL} - SecondLook")
        self.on_mouse: Callable[[str], None] | None = None
        self.on_blink = on_blink
        self.on_widen = on_widen
        self._on_close = on_close
        self._desktop = desktop
        self._frame: Frame | None = None
        self._look = ("yellow", "normal")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        screen = QApplication.primaryScreen()
        room = screen.availableGeometry() if screen is not None else None
        width = min(1280, room.width() - 40) if room else 1280
        self.resize(max(320, width), max(180, round(width * 9 / 16)))

    # --- what the app calls ---------------------------------------------------

    def show_frame(self, frame: Frame, settings: Any) -> None:
        self._frame, self._look = frame, (settings.colour, settings.size)
        self.update()

    def pointer(self) -> Point | None:
        """The mouse in the made-up desktop's pixels; None outside it."""
        if not self.isVisible():
            return None
        return self._inside(QPointF(self.mapFromGlobal(QCursor.pos())))

    # --- window ---------------------------------------------------------------

    def _fit(self) -> tuple[float, float, float]:
        """Scale and top left corner of the picture inside the window."""
        w, h = self._desktop.size()
        scale = max(1e-6, min(self.width() / w, self.height() / h))
        return scale, (self.width() - w * scale) / 2, (self.height() - h * scale) / 2

    def _inside(self, at: QPointF) -> Point | None:
        scale, left, top = self._fit()
        w, h = self._desktop.size()
        x, y = (at.x() - left) / scale, (at.y() - top) / scale
        return (x, y) if 0 <= x < w and 0 <= y < h else None

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.isAutoRepeat():
            return
        if event.key() == Qt.Key.Key_B and self.on_blink is not None:
            self.on_blink()
        elif event.key() == Qt.Key.Key_W and self.on_widen is not None:
            self.on_widen()
        elif event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.close()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """A helper's click on a button of a full screen."""
        frame = self._frame
        point = self._inside(event.position())
        if (event.button() != Qt.MouseButton.LeftButton or point is None
                or frame is None or frame.view is None or self.on_mouse is None):
            return
        if frame.zoom is not None:
            point = frame.zoom.from_screen(point)
        for button in reversed(frame.view.buttons):
            if button.rect.contains(point):
                self.on_mouse(button.id)
                return

    def closeEvent(self, event) -> None:
        super().closeEvent(event)
        self._on_close()

    # --- drawing --------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#000000"))
        scale, left, top = self._fit()
        size = self._desktop.size()
        p.translate(left, top)
        p.scale(scale, scale)
        p.setClipRect(QRectF(0, 0, *size))
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        frame = self._frame
        if frame is not None and frame.view is not None:
            painter.draw_view(p, frame.view, size, frame.zoom)
        else:
            p.save()
            if frame is not None and frame.zoom is not None:
                painter.apply_zoom(p, frame.zoom)
            self._draw_desktop(p)
            p.restore()
        if frame is not None:
            colour, glow_size = self._look
            painter.draw_overlay(p, frame, size, colour, glow_size, None,
                                 painter.pulse(time.monotonic()))
        label = QRectF(16, size[1] - 44, 300, 36)
        p.fillRect(label, QColor("#b3261e"))
        painter.draw_text(p, LABEL, label, 24, QColor(_LIGHT), bold=True)
        p.end()

    def _draw_desktop(self, p: QPainter) -> None:
        desktop = self._desktop
        w, h = desktop.size()
        ink, light = QColor(theme.INK), QColor(_LIGHT)
        on_desktop = desktop.place == "desktop"
        p.fillRect(QRectF(0, 0, w, h), QColor(_WALL if on_desktop else _PAGE))
        p.fillRect(QRectF(0, 1032, w, h - 1032), QColor(_BAR))
        menu = []
        for node in desktop._nodes():       # same package: the made-up world
            r = QRectF(node.rect.x, node.rect.y, node.rect.w, node.rect.h)
            if node.role in ("document", "group"):
                continue
            if node.role in ("text", "heading"):
                painter.draw_text(p, node.name, r, 30 if node.role == "heading" else 22,
                                  ink, "left", node.role == "heading")
            elif node.role == "menuitem":
                menu.append((node, r))
            else:
                words = node.name
                if node.role == "edit":
                    words = node.value or node.name
                p.fillRect(r, QColor(_BOX))
                p.setPen(QColor(theme.BORDER))
                p.drawRect(r)
                painter.draw_text(p, words, r.adjusted(6, 2, -6, -2), 22, ink,
                                  "left" if node.role in ("row", "edit") else "center")
        for node, r in menu:                # the menu lies over everything
            p.fillRect(r, QColor(_BOX))
            p.setPen(QColor(theme.BORDER))
            p.drawRect(r)
            painter.draw_text(p, node.name, r.adjusted(12, 2, -6, -2), 24, ink, "left")
        if desktop.focus == "rename":
            box = QRectF(160, 20, 420, 60)
            p.fillRect(box, QColor(_BOX))
            painter.draw_text(p, f"New name: {desktop.rename_text}",
                              box.adjusted(10, 4, -10, -4), 24, ink, "left")
        if on_desktop and desktop.search_text:
            painter.draw_text(p, f"Searched for: {desktop.search_text}",
                              QRectF(664, 990, 600, 36), 22, light, "left")
