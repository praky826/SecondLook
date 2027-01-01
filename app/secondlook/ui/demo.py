"""Show a sample frame for 5 seconds: ``python -m secondlook.ui.demo``."""
from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from ..config import Settings
from ..contracts import Button, Frame, Rect, Text, View
from .overlay import Overlay

SECONDS = 5
_SIZE = (1920, 1080)
_SIDE = ("Scroll up", "Scroll down", "Back", "Right click", "Pause", "Settings")


def sample_frame() -> Frame:
    """Made-up content in physical pixels for a 1920x1080 screen."""
    side = tuple(Button(f"side:{i}", label, Rect(1804, 162 + i * 131, 104, 119), "side")
                 for i, label in enumerate(_SIDE))
    popup = View(
        buttons=(Button("yes", "Yes", Rect(760, 560, 400, 140), "primary"),),
        texts=(Text("This is a sample popup. Nothing here does anything.",
                    Rect(560, 380, 800, 140), 38),),
        full=False)
    return Frame(glow=popup.buttons[0].rect, side=side, view=None, popup=popup,
                 flash=None, zoom=None, message="SecondLook drawing demo",
                 gaze=(1000.0, 650.0), paused=False)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    screen = app.primaryScreen()
    ratio = screen.devicePixelRatio()
    real = (round(screen.geometry().width() * ratio), round(screen.geometry().height() * ratio))
    # The sample is laid out for 1920x1080; on another size it is still drawn there.
    overlay = Overlay(real if sys.platform == "win32" else _SIZE)
    overlay.show_frame(sample_frame(), Settings())
    QTimer.singleShot(SECONDS * 1000, app.quit)
    app.exec()
    overlay.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
