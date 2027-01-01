"""Colours and sizes, taken from the simulation. Sizes are physical pixels."""
from __future__ import annotations

from PySide6.QtGui import QFont

FONTS = ["Segoe UI", "DejaVu Sans"]

GLOW = {"yellow": "#ffb300", "blue": "#2f8cff", "green": "#16c172"}
GLOW_LINE = {"normal": 5, "large": 11}      # solid outline
GLOW_REACH = {"normal": 1.0, "large": 1.4}  # how far the soft light spreads
GLOW_OFFSET = 1
GLOW_RADIUS = 10
# (reach at the low point, reach at the high point, strength 0..255)
GLOW_NEAR = (13, 21, 190)
GLOW_FAR = (40, 27, 110)
PULSE_SECONDS = 2.4                         # there and back
FRAME_MS = 33

FLASH = {"green": "#17c06f", "orange": "#ff7a1a"}
FLASH_WIDTH = 26

INK = "#17182b"                 # text on white
INK_SOFT = "#5b5d72"
PAGE = "#12131d"                # full screen background
PAGE_INK = "#eceef6"
PAGE_SOFT = "#a6a9bd"
CARD = "#ffffff"
CARD_PADDING = 46
CARD_RADIUS = 28
BORDER = "#d5d8e2"

# kind -> (background, text, text size, corner radius)
BUTTONS = {
    "normal": ("#e8e6fa", "#2c2475", 28, 10),
    "primary": ("#17804f", "#ffffff", 32, 14),
    "key": ("#ffffff", INK, 42, 10),
    "row": ("#ffffff", INK, 30, 10),
    "danger": ("#b3261e", "#ffffff", 28, 10),
    "side": ("#3a3c5c", "#ffffff", 22, 14),
}
BUTTON_ON = ("#17804f", "#ffffff")
BIG_BOX_HEIGHT = 200            # boxes this tall (replies) get bigger text
BIG_BOX_TEXT = 36

PANEL = (29, 30, 48, 224)       # behind the side bar
PANEL_PADDING = 12
PANEL_RADIUS = 20

MESSAGE_BACK = (29, 30, 48, 235)
MESSAGE_INK = "#ffd25e"
MESSAGE_SIZE = 28
MESSAGE_TOP = 14

RING = "#e0115f"                # gaze estimate
RING_RADIUS = 10
RING_WIDTH = 4

DOT = "#ffd25e"                 # the dot to look at during setup
DOT_LIGHT = "#ffb300"
DOT_RADIUS = 30


def font(size: int, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(FONTS)
    f.setPixelSize(max(1, int(size)))
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f
