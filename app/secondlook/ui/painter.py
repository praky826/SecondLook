"""Draws the parts of a Frame. The painter must already take physical pixels
(see scale.apply). Nothing here decides anything."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen

from ..contracts import Button, Frame, Point, Rect, Text, View, Zoom
from . import theme

_MIN_TEXT = 8
_ALIGN = {"left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter,
          "right": Qt.AlignmentFlag.AlignRight}


def _box(r: Rect) -> QRectF:
    return QRectF(r.x, r.y, r.w, r.h)


def _grow(r: QRectF, by: float) -> QRectF:
    return r.adjusted(-by, -by, by, by)


def _fill(p: QPainter, r: QRectF, colour: QColor, radius: float) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(colour)
    p.drawRoundedRect(r, radius, radius)


def _outline(p: QPainter, r: QRectF, colour: QColor, width: float, radius: float) -> None:
    p.setPen(QPen(colour, width))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r, radius, radius)


def fit_font(text: str, w: float, h: float, size: int, bold: bool = False) -> tuple[QFont, int]:
    """The largest font up to size at which the wrapped text fits in w x h, and
    the wrap flag to draw it with."""
    wrap = Qt.TextFlag.TextWordWrap.value

    def fits(px: int) -> bool:
        needed = QFontMetricsF(theme.font(px, bold)).boundingRect(
            QRectF(0, 0, w, 100000), wrap, text)
        return needed.width() <= w + 0.5 and needed.height() <= h + 0.5

    low, high = _MIN_TEXT, max(_MIN_TEXT, size)
    if fits(high):
        return theme.font(high, bold), wrap
    if not fits(low):       # a very long word or text: break anywhere, then clip
        return theme.font(low, bold), Qt.TextFlag.TextWrapAnywhere.value
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if fits(middle) else (low, middle)
    return theme.font(low, bold), wrap


def draw_text(p: QPainter, text: str, r: QRectF, size: int, colour: QColor,
              align: str = "center", bold: bool = False) -> None:
    """Text inside r: wrapped, shrunk to fit, vertically centred."""
    if not text or r.width() <= 0 or r.height() <= 0:
        return
    font, wrap = fit_font(text, r.width(), r.height(), size, bold)
    p.setFont(font)
    p.setPen(colour)
    flags = wrap | _ALIGN.get(align, _ALIGN["center"]).value | Qt.AlignmentFlag.AlignVCenter.value
    p.drawText(r, flags, text)


def draw_button(p: QPainter, button: Button) -> None:
    back, ink, size, radius = theme.BUTTONS.get(button.kind, theme.BUTTONS["normal"])
    if button.on:
        back, ink = theme.BUTTON_ON
    r = _box(button.rect)
    p.save()
    p.setClipRect(r)
    _fill(p, r, QColor(back), radius)
    if button.kind == "row" and not button.on:
        _outline(p, _grow(r, -1), QColor(theme.BORDER), 2, radius)
    if button.kind == "normal" and button.rect.h >= theme.BIG_BOX_HEIGHT:
        size = theme.BIG_BOX_TEXT
    side_pad = min(30 if button.kind == "row" or button.value else 10, r.width() / 8)
    top_pad = min(8, r.height() / 10)
    inner = r.adjusted(side_pad, top_pad, -side_pad, -top_pad)
    colour = QColor(ink)
    if button.value:
        gap = min(16, inner.width() / 10)
        half = (inner.width() - gap) / 2
        draw_text(p, button.label, QRectF(inner.x(), inner.y(), half, inner.height()),
                  size, colour, "left", True)
        draw_text(p, button.value,
                  QRectF(inner.right() - half, inner.y(), half, inner.height()),
                  size, colour, "right", True)
    else:
        align = "left" if button.kind == "row" else "center"
        draw_text(p, button.label, inner, size, colour, align, button.kind != "key")
    p.restore()


def draw_label(p: QPainter, text: Text, ink: str, soft_ink: str) -> None:
    draw_text(p, text.text, _box(text.rect), text.size,
              QColor(soft_ink if text.soft else ink), text.align)


def draw_dot(p: QPainter, at: Point) -> None:
    centre = QPointF(at[0], at[1])
    p.setPen(Qt.PenStyle.NoPen)
    light = QColor(theme.DOT_LIGHT)
    for extra in (14, 9, 4):
        light.setAlpha(60)
        p.setBrush(light)
        p.drawEllipse(centre, theme.DOT_RADIUS + extra, theme.DOT_RADIUS + extra)
    p.setBrush(QColor(theme.DOT))
    p.drawEllipse(centre, theme.DOT_RADIUS, theme.DOT_RADIUS)


def apply_zoom(p: QPainter, zoom: Zoom) -> None:
    p.translate(zoom.cx, zoom.cy)
    p.scale(zoom.factor, zoom.factor)
    p.translate(-zoom.cx, -zoom.cy)


def draw_view(p: QPainter, view: View, size: tuple[int, int], zoom: Zoom | None = None) -> None:
    """A full screen View: dark page, buttons, texts and dot."""
    p.save()
    p.fillRect(QRectF(0, 0, size[0], size[1]), QColor(theme.PAGE))
    if zoom is not None:
        apply_zoom(p, zoom)
    for button in view.buttons:
        draw_button(p, button)
    for text in view.texts:
        draw_label(p, text, theme.PAGE_INK, theme.PAGE_SOFT)
    if view.dot is not None:
        draw_dot(p, view.dot)
    p.restore()


def card_rect(view: View) -> QRectF | None:
    """The white card behind a popup: around everything in it."""
    boxes = [_box(item.rect) for item in (*view.buttons, *view.texts)]
    if view.dot is not None:
        boxes.append(_grow(QRectF(view.dot[0], view.dot[1], 0, 0), theme.DOT_RADIUS))
    if not boxes:
        return None
    around = boxes[0]
    for box in boxes[1:]:
        around = around.united(box)
    return _grow(around, theme.CARD_PADDING)


def draw_popup(p: QPainter, view: View) -> None:
    card = card_rect(view)
    if card is None:
        return
    for extra in (36, 24, 14, 6):       # soft shadow
        _fill(p, _grow(card, extra).translated(0, 20), QColor(0, 0, 0, 22),
              theme.CARD_RADIUS + extra)
    _fill(p, card, QColor(theme.CARD), theme.CARD_RADIUS)
    for button in view.buttons:
        draw_button(p, button)
    for text in view.texts:
        draw_label(p, text, theme.INK, theme.INK_SOFT)
    if view.dot is not None:
        draw_dot(p, view.dot)


def draw_side(p: QPainter, buttons: tuple[Button, ...], width: float) -> None:
    if not buttons:
        return
    panel = _box(buttons[0].rect)
    for button in buttons[1:]:
        panel = panel.united(_box(button.rect))
    panel = _grow(panel, theme.PANEL_PADDING)
    if panel.right() >= width - theme.PANEL_PADDING:    # square corners at the edge
        panel.setRight(width + theme.PANEL_RADIUS)
    _fill(p, panel, QColor(*theme.PANEL), theme.PANEL_RADIUS)
    for button in buttons:
        draw_button(p, button)


def glow_reach(size: str) -> float:
    """How far outside its box the glow can draw."""
    far = max(theme.GLOW_NEAR[1], theme.GLOW_FAR[0])
    return theme.GLOW_OFFSET + theme.GLOW_LINE[size] + far + 2


def pulse(seconds: float) -> float:
    """0..1..0, smoothly."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * seconds / theme.PULSE_SECONDS)


def draw_glow(p: QPainter, glow: Rect, colour: str = "yellow", size: str = "normal",
              phase: float = 0.0) -> None:
    """A solid outline just outside the box with soft light around it. The
    inside is left untouched. phase is 0..1."""
    base = QColor(theme.GLOW.get(colour, theme.GLOW["yellow"]))
    if size not in theme.GLOW_LINE:
        size = "normal"
    line = theme.GLOW_LINE[size]
    box = _box(glow)
    outer = theme.GLOW_OFFSET + line

    def reach(values: tuple[int, int, int]) -> float:
        return values[0] + (values[1] - values[0]) * phase

    layers = [(reach(v), v[2]) for v in (theme.GLOW_NEAR, theme.GLOW_FAR)]
    step = 2
    for out in range(0, int(max(r for r, _ in layers)), step):
        clear = 1.0     # the two lights lie over each other, as the shadows do in CSS
        for r, strength in layers:
            clear *= 1 - strength / 255 * max(0.0, 1 - out / r) ** 1.5
        light = QColor(base)
        light.setAlpha(round(255 * (1 - clear)))
        away = outer + out + step / 2
        _outline(p, _grow(box, away), light, step, theme.GLOW_RADIUS + away)
    away = theme.GLOW_OFFSET + line / 2
    _outline(p, _grow(box, away), base, line, theme.GLOW_RADIUS + away)


def draw_flash(p: QPainter, flash: str, size: tuple[int, int]) -> None:
    colour = QColor(theme.FLASH.get(flash, flash))
    w, h, b = size[0], size[1], theme.FLASH_WIDTH
    for r in (QRectF(0, 0, w, b), QRectF(0, h - b, w, b),
              QRectF(0, b, b, h - 2 * b), QRectF(w - b, b, b, h - 2 * b)):
        p.fillRect(r, colour)


def draw_message(p: QPainter, message: str, size: tuple[int, int]) -> None:
    if not message:
        return
    widest, tallest = size[0] * 0.7, 120.0
    font, wrap = fit_font(message, widest, tallest, theme.MESSAGE_SIZE, True)
    needed = QFontMetricsF(font).boundingRect(QRectF(0, 0, widest, tallest), wrap, message)
    w, h = needed.width() + 48, needed.height() + 20
    pill = QRectF((size[0] - w) / 2, theme.MESSAGE_TOP, w, h)
    _fill(p, pill, QColor(*theme.MESSAGE_BACK), 18)
    draw_text(p, message, pill.adjusted(22, 8, -22, -8), theme.MESSAGE_SIZE,
              QColor(theme.MESSAGE_INK), "center", True)


def draw_ring(p: QPainter, at: Point) -> None:
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(theme.RING), theme.RING_WIDTH))
    p.drawEllipse(QPointF(at[0], at[1]), theme.RING_RADIUS, theme.RING_RADIUS)


def draw_overlay(p: QPainter, frame: Frame, size: tuple[int, int], colour: str = "yellow",
                 glow_size: str = "normal", picture=None, phase: float = 0.0) -> None:
    """Everything the click-through window shows, back to front. size is the
    screen in physical pixels. picture is the grabbed screen (QPixmap), used
    only while zoomed. The full screen View is drawn by the screen window."""
    p.save()
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                     | QPainter.RenderHint.SmoothPixmapTransform)
    p.save()
    if frame.zoom is not None:
        apply_zoom(p, frame.zoom)
        if picture is not None and frame.view is None:
            p.drawPixmap(QRectF(0, 0, size[0], size[1]), picture, QRectF(picture.rect()))
    draw_side(p, frame.side, size[0])
    if frame.popup is not None:
        draw_popup(p, frame.popup)
    p.restore()
    if frame.glow is not None:      # already magnified by the engine
        draw_glow(p, frame.glow, colour, glow_size, phase)
    draw_message(p, frame.message, size)
    if frame.gaze is not None:
        draw_ring(p, frame.gaze)
    if frame.flash is not None:
        draw_flash(p, frame.flash, size)
    p.restore()
