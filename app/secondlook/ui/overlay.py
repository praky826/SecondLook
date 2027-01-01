"""The click-through window on top of everything, and the screen window under it."""
from __future__ import annotations

import time
from typing import Any, Callable

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from ..contracts import Frame, Rect
from . import painter, scale, theme
from .screen_window import ScreenWindow

_HIDE_BEFORE_GRAB_MS = 60       # time for Windows to show the emptied overlay
_RAISE_MS = 1000


class Overlay(QWidget):
    """Draws Frames. screen_size is the primary screen in physical pixels.

    Needs a running QApplication. Set on_mouse(button_id) to hear a helper's
    clicks on full screens, and on_helper() to give them a "Helper" button.
    """

    def __init__(self, screen_size: tuple[int, int], ratio: float | None = None) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool
                         | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWindowTitle("SecondLook overlay")

        self.on_mouse: Callable[[str], None] | None = None
        self._size = screen_size
        self._ratio = ratio or scale.screen_ratio()
        self._frame: Frame | None = None
        self._look = ("yellow", "normal")
        self._picture: QPixmap | None = None    # the screen, only while zoomed
        self._grabbed = False                   # tried already for this zoom
        self._hidden_for_grab = False

        geometry = scale.rect(Rect(0, 0, *screen_size), self._ratio).toAlignedRect()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geometry.moveTopLeft(screen.geometry().topLeft())
        self.setGeometry(geometry)
        self.screen_window = ScreenWindow(screen_size, self._ratio, self._clicked)
        self.screen_window.setGeometry(geometry)

        self._grab_timer = QTimer(self)
        self._grab_timer.setSingleShot(True)
        self._grab_timer.timeout.connect(self._grab)
        self._animation = QTimer(self)
        self._animation.timeout.connect(self._animate)
        self._raiser = QTimer(self)
        self._raiser.timeout.connect(self._raise_windows)
        self._raiser.start(_RAISE_MS)
        self.show()

    # --- what the app calls ---------------------------------------------------

    def show_frame(self, frame: Frame, settings: Any) -> None:
        """Draw this frame. settings gives the glow colour and size."""
        look = (settings.colour, settings.size)
        if frame == self._frame and look == self._look:
            return
        self._frame, self._look = frame, look
        if self.screen_window.show_view(frame.view, frame.zoom):
            self.raise_()       # the overlay stays above the screen window
        self._follow_zoom(frame)
        if frame.glow is None:
            self._animation.stop()
        elif not self._animation.isActive():
            self._animation.start(theme.FRAME_MS)
        self.update()

    @property
    def on_helper(self) -> Callable[[], None] | None:
        """Called by a mouse click on "Helper", which full screens show only
        while this is set. The overlay is not raised: it would cover the menu."""
        return self.screen_window.on_helper

    @on_helper.setter
    def on_helper(self, call: Callable[[], None] | None) -> None:
        self.screen_window.on_helper = call
        self.screen_window.update()

    def close(self) -> bool:
        for timer in (self._raiser, self._animation, self._grab_timer):
            timer.stop()
        self._drop_picture()
        self._frame = None
        self.screen_window.show_view(None)
        self.screen_window.close()
        return super().close()

    # --- zoom -----------------------------------------------------------------

    def _follow_zoom(self, frame: Frame) -> None:
        # A full screen is magnified by drawing it bigger: no picture needed.
        if frame.zoom is None or frame.view is not None:
            self._drop_picture()
        elif not self._grabbed and not self._hidden_for_grab:
            self._hidden_for_grab = True
            self.repaint()      # empty, so that we are not in the picture
            self._grab_timer.start(_HIDE_BEFORE_GRAB_MS)

    def _grab(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            picture = screen.grabWindow(0)          # memory only, never saved
            self._picture = None if picture.isNull() else picture
        self._grabbed = True
        self._hidden_for_grab = False
        self.update()

    def _drop_picture(self) -> None:
        self._grab_timer.stop()
        self._picture = None
        self._grabbed = self._hidden_for_grab = False

    # --- drawing --------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._frame is None or self._hidden_for_grab:
            return
        p = QPainter(self)
        scale.apply(p, self._ratio)
        colour, size = self._look
        painter.draw_overlay(p, self._frame, self._size, colour, size, self._picture,
                             painter.pulse(time.monotonic()))
        p.end()

    def _animate(self) -> None:
        """Only the glow moves, so only its surroundings are repainted."""
        if self._frame is not None and self._frame.glow is not None:
            self.update(self._glow_area(self._frame.glow))

    def _glow_area(self, glow: Rect) -> QRect:
        reach = painter.glow_reach(self._look[1])
        area = Rect(glow.x - reach, glow.y - reach, glow.w + 2 * reach, glow.h + 2 * reach)
        return scale.rect(area, self._ratio).toAlignedRect().adjusted(-1, -1, 1, 1)

    def _raise_windows(self) -> None:
        # raise_() does not activate these windows (WindowDoesNotAcceptFocus).
        if QApplication.activePopupWidget() is not None:
            return              # one of our menus is open: do not cover it
        if self.screen_window.isVisible():
            self.screen_window.raise_()
        self.raise_()

    def _clicked(self, button_id: str) -> None:
        self.raise_()           # the click may have lifted the screen window
        if self.on_mouse is not None:
            self.on_mouse(button_id)
