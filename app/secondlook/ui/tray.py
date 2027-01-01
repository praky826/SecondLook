"""The icon near the clock, for a helper with a mouse, and the room it needs.

Our full screens cover the whole screen and stay on top, so without help a
helper could not reach the tray while one shows. uncover_taskbar() cuts the
taskbar out of such a window; on_taskbar() says when the helper is there.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QAction, QColor, QCursor, QGuiApplication, QIcon, QPainter,
                           QPen, QPixmap, QRegion)
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

_SIDE = 64


def draw_icon() -> QIcon:
    """An eye with the yellow glow colour around it."""
    picture = QPixmap(_SIDE, _SIDE)
    picture.fill(Qt.GlobalColor.transparent)
    p = QPainter(picture)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#1d1e30"))
    p.drawRoundedRect(QRectF(0, 0, _SIDE, _SIDE), 14, 14)
    p.setPen(QPen(QColor("#ffb300"), 5))
    p.setBrush(QColor("#ffffff"))
    p.drawEllipse(QRectF(6, 18, 52, 28))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#2c2475"))
    p.drawEllipse(QPointF(32, 32), 10, 10)
    p.end()
    return QIcon(picture)


class Tray:
    """Open settings, Pause or Resume, Redo setup, Quit."""

    def __init__(self, on_settings: Callable[[], None], on_pause: Callable[[], None],
                 on_redo: Callable[[], None], on_quit: Callable[[], None]) -> None:
        self.menu = QMenu()
        self.menu.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.settings_action = self._add("Open settings", on_settings)
        self.pause_action = self._add("Pause", on_pause)
        self.redo_action = self._add("Redo setup", on_redo)
        self.menu.addSeparator()
        self.quit_action = self._add("Quit", on_quit)
        self.icon = QSystemTrayIcon(draw_icon())
        self.icon.setToolTip("SecondLook")
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)

    def _add(self, text: str, call: Callable[[], None]) -> QAction:
        action = self.menu.addAction(text)
        action.triggered.connect(lambda *_: call())
        return action

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:     # a left click too
            self.menu.popup(QCursor.pos())
            self.menu.raise_()

    def show(self) -> None:
        self.icon.show()

    def set_paused(self, paused: bool) -> None:
        text = "Resume" if paused else "Pause"
        if self.pause_action.text() != text:
            self.pause_action.setText(text)

    def menu_open(self) -> bool:
        return self.menu.isVisible()

    def close(self) -> None:
        """Take the icon away, so that no dead one is left behind."""
        self.menu.hide()
        self.icon.hide()


def available() -> bool:
    return QSystemTrayIcon.isSystemTrayAvailable()


def uncover_taskbar(window: QWidget) -> None:
    """Leave the taskbar's strip of the screen out of this full screen window."""
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return
    whole, free = screen.geometry(), screen.availableGeometry()
    if free != whole:
        window.setMask(QRegion(free.translated(-whole.topLeft())))


def on_taskbar() -> bool:
    """Is the mouse on the taskbar?"""
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return False
    at = QCursor.pos()
    return screen.geometry().contains(at) and not screen.availableGeometry().contains(at)
