"""The opaque window for a full screen View. It never takes focus, but a helper
can click its buttons with the mouse."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from ..contracts import View, Zoom
from . import painter, scale


class ScreenWindow(QWidget):
    def __init__(self, size: tuple[int, int], ratio: float,
                 on_click: Callable[[str], None]) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWindowTitle("SecondLook")
        self._size = size
        self._ratio = ratio
        self._on_click = on_click
        self._view: View | None = None
        self._zoom: Zoom | None = None

    def show_view(self, view: View | None, zoom: Zoom | None = None) -> bool:
        """Show, change or (None) hide. True if the window has just appeared."""
        if view is None:
            self._view = self._zoom = None      # do not keep screen text around
            self.hide()
            return False
        if view != self._view or zoom != self._zoom:
            self._view, self._zoom = view, zoom
            self.update()
        if self.isVisible():
            return False
        self.show()
        return True

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._view is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        scale.apply(p, self._ratio)
        painter.draw_view(p, self._view, self._size, self._zoom)
        p.end()

    def button_at(self, point: tuple[float, float]) -> str | None:
        """The button shown at this physical screen point."""
        if self._view is None:
            return None
        if self._zoom is not None:
            point = self._zoom.from_screen(point)
        for button in reversed(self._view.buttons):
            if button.rect.contains(point):
                return button.id
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        chosen = self.button_at(scale.physical_point(event.position(), self._ratio))
        if chosen is not None:
            self._on_click(chosen)
