"""The opaque window for a full screen View. It never takes focus, but a helper
can click its buttons with the mouse.

It also draws the "Helper" button, which is for the mouse only: it is not in
View.buttons, so the eyes can never glow or click it."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from ..contracts import View, Zoom
from ..screens.layout import Layout
from . import painter, scale, theme

_HELPER = (1800, 6, 112, 36)     # 1920x1080 units: the top right corner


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
        self.on_helper: Callable[[], None] | None = None    # no button without it
        layout = Layout(*size)
        self.helper_rect = layout.rect(*_HELPER)
        self._helper_font = layout.font(22)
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
        if self.on_helper is not None:
            self._draw_helper(p)        # outside the zoom: it stays put
        p.end()

    def _draw_helper(self, p: QPainter) -> None:
        box = scale.rect(self.helper_rect, 1.0)     # the painter takes physical pixels
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(*theme.PANEL))
        p.drawRoundedRect(box, box.height() / 3, box.height() / 3)
        painter.draw_text(p, "Helper", box, self._helper_font, QColor(theme.PAGE_SOFT))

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
        point = scale.physical_point(event.position(), self._ratio)
        # First, and before any zoom: the Helper button is never magnified.
        if (self._view is not None and self.on_helper is not None
                and self.helper_rect.contains(point)):
            self.on_helper()
            return
        chosen = self.button_at(point)
        if chosen is not None:
            self._on_click(chosen)
