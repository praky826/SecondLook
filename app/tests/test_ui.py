"""Drawing, offscreen. Nothing here needs a real screen."""
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from secondlook.config import Settings
from secondlook.contracts import Button, Frame, Rect, Text, View, Zoom
from secondlook.ui import demo, painter, scale, theme
from secondlook.ui.overlay import Overlay

SIZE = (1920, 1080)
BOX = Rect(400, 300, 200, 100)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def frame(**changes) -> Frame:
    values = dict(glow=None, side=(), view=None, popup=None, flash=None, zoom=None,
                  message="", gaze=None, paused=False)
    values.update(changes)
    return Frame(**values)


def draw(what: Frame, ratio: float, colour="yellow", size="normal") -> QImage:
    """An image with the screen's physical pixels, drawn as the overlay does."""
    image = QImage(*SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    scale.apply(p, ratio)
    painter.draw_overlay(p, what, SIZE, colour, size)
    p.end()
    return image


def test_scale_converts_both_ways(qapp):
    logical = scale.rect(Rect(100, 50, 250, 125), 1.25)
    assert (logical.x(), logical.y(), logical.width(), logical.height()) == (80, 40, 200, 100)
    assert scale.physical_point(QPointF(80, 40), 1.25) == (100, 50)


@pytest.mark.parametrize("ratio", [1.0, 1.25])
@pytest.mark.parametrize("colour", ["yellow", "blue", "green"])
@pytest.mark.parametrize("size", ["normal", "large"])
def test_glow_lands_on_the_right_pixels(qapp, ratio, colour, size):
    image = draw(frame(glow=BOX), ratio, colour, size)
    line = theme.GLOW_LINE[size]
    mid = theme.GLOW_OFFSET + line // 2 + 1
    wanted = QColor(theme.GLOW[colour])
    for x, y in ((400 - mid, 350), (600 + mid - 1, 350), (500, 300 - mid), (500, 400 + mid - 1)):
        got = image.pixelColor(x, y)
        assert got.alpha() >= 250
        assert abs(got.red() - wanted.red()) <= 4
        assert abs(got.green() - wanted.green()) <= 4
        assert abs(got.blue() - wanted.blue()) <= 4
    assert image.pixelColor(500, 350).alpha() == 0          # inside stays clear
    assert 0 < image.pixelColor(400 - theme.GLOW_OFFSET - line - 4, 350).alpha() < 255
    assert image.pixelColor(400 - int(painter.glow_reach(size)) - 4, 350).alpha() == 0


@pytest.mark.parametrize("ratio", [1.0, 1.25])
def test_side_bar_flash_and_ring(qapp, ratio):
    side = (Button("back", "Back", Rect(1804, 400, 104, 100), "side", on=True),)
    image = draw(frame(side=side, flash="green", gaze=(700.0, 700.0)), ratio)
    assert image.pixelColor(1815, 410) == QColor(theme.BUTTON_ON[0])
    assert image.pixelColor(5, 540) == QColor(theme.FLASH["green"])
    assert image.pixelColor(700 + theme.RING_RADIUS, 700) == QColor(theme.RING)
    assert image.pixelColor(960, 540).alpha() == 0


def test_popup_has_a_white_card(qapp):
    popup = View(buttons=(Button("yes", "Yes", Rect(800, 500, 300, 100), "primary"),),
                 full=False)
    image = draw(frame(popup=popup), 1.25)
    assert image.pixelColor(780, 550) == QColor(theme.CARD)


def test_long_text_is_wrapped_and_shrunk(qapp):
    text = "A line of a long mail that has to wrap. " * 40
    font, wrap = painter.fit_font(text, 600, 300, 38)
    assert font.pixelSize() < 38
    assert wrap == Qt.TextFlag.TextWordWrap.value
    short, _ = painter.fit_font("Yes", 600, 300, 38)
    assert short.pixelSize() == 38


@pytest.mark.parametrize("ratio", [1.0, 1.25])
def test_overlay_windows_and_helper_click(qapp, ratio):
    overlay = Overlay(SIZE, ratio=ratio)
    clicked = []
    overlay.on_mouse = clicked.append
    view = View(buttons=(Button("a", "A", Rect(200, 200, 300, 150)),),
                texts=(Text("Hello", Rect(200, 50, 600, 80)),))
    overlay.show_frame(frame(view=view, glow=view.buttons[0].rect), Settings())
    window = overlay.screen_window
    assert window.isVisible()
    assert overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput
    assert overlay.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    assert window.button_at((210, 210)) == "a"
    assert window.button_at((100, 100)) is None
    zoom = Zoom(200, 200, 2.0)
    overlay.show_frame(frame(view=view, zoom=zoom), Settings())
    assert window.button_at((790, 490)) == "a"
    overlay.show_frame(frame(), Settings())
    assert not window.isVisible()
    overlay.close()
    assert clicked == []


@pytest.mark.parametrize("ratio", [1.0, 1.25])
def test_helper_button_is_for_the_mouse_only(qapp, ratio):
    overlay = Overlay(SIZE, ratio=ratio)
    window = overlay.screen_window
    clicked, helped = [], []
    overlay.on_mouse = clicked.append
    # A view button under the Helper button: the Helper button must win.
    view = View(buttons=(Button("a", "A", Rect(1700, 0, 220, 100)),))
    overlay.show_frame(frame(view=view), Settings())
    centre = window.helper_rect.centre
    at = QPoint(round(centre[0] / ratio), round(centre[1] / ratio))

    def click():
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=at)

    click()                                     # no callback: not there
    assert clicked == ["a"] and helped == []
    overlay.on_helper = lambda: helped.append(True)
    click()
    assert clicked == ["a"] and helped == [True]
    overlay.show_frame(frame(view=view, zoom=Zoom(200, 200, 2.0)), Settings())
    click()                                     # zoom does not move it
    assert helped == [True, True]
    assert [b.id for b in view.buttons] == ["a"]
    overlay.close()


def test_windows_are_not_lifted_over_an_open_menu(qapp, monkeypatch):
    overlay = Overlay(SIZE, ratio=1.0)
    lifted = []
    monkeypatch.setattr(overlay, "raise_", lambda: lifted.append(True))
    monkeypatch.setattr(QApplication, "activePopupWidget", staticmethod(lambda: overlay))
    overlay._raise_windows()
    assert lifted == []
    monkeypatch.setattr(QApplication, "activePopupWidget", staticmethod(lambda: None))
    overlay._raise_windows()
    assert lifted == [True]
    overlay.close()


def test_zoom_grabs_once_and_drops_the_picture(qapp):
    overlay = Overlay(SIZE, ratio=1.0)
    zoom = Zoom(960, 540)
    overlay.show_frame(frame(zoom=zoom), Settings())
    assert overlay._hidden_for_grab
    overlay._grab()
    assert overlay._grabbed and not overlay._hidden_for_grab
    overlay.show_frame(frame(zoom=zoom, message="still zoomed"), Settings())
    assert not overlay._hidden_for_grab                     # no second grab
    overlay.show_frame(frame(), Settings())
    assert overlay._picture is None and not overlay._grabbed
    overlay.close()


def test_demo_sample_draws(qapp):
    image = draw(demo.sample_frame(), 1.25)
    assert image.pixelColor(1815, 170).alpha() > 0
