import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from dataclasses import FrozenInstanceError, replace
import pytest
from understudy2.themes.art_deco import PALETTE, STYLE, build_stylesheet


def test_palette_is_immutable():
    with pytest.raises(FrozenInstanceError):
        PALETTE.gold = '#FFFFFF'


def test_invalid_color():
    with pytest.raises(ValueError):
        replace(PALETTE, gold='not a color')


def test_custom_palette():
    assert '#ABCDEF' in build_stylesheet(replace(PALETTE, gold='#ABCDEF'))


def test_art_deco_has_signature_colors():
    for color in (PALETTE.gold, PALETTE.turquoise, PALETTE.emerald, PALETTE.sapphire):
        assert color in STYLE


def test_widget_styles():
    for selector in ('QFrame#header', 'QPushButton#primary', 'QSlider::handle', 'QGraphicsView', 'QProgressBar'):
        assert selector in STYLE


def test_no_pink_in_stylesheet():
    import colorsys
    import re
    for code in re.findall(r'#[A-Fa-f0-9]{6}', STYLE):
        h, s, _ = colorsys.rgb_to_hsv(*(v/255 for v in bytes.fromhex(code[1:])))
        assert s < .2 or not 295 <= h*360 <= 355, code


def test_marquee_and_corners():
    from PySide6.QtWidgets import QApplication
    from understudy2.themes.ornament import Marquee, DecoPanel
    app = QApplication.instance() or QApplication([])
    w = Marquee()
    w.resize(500,34)
    first=w.grab().toImage()
    for _ in range(25):
        w.tick()
    assert first != w.grab().toImage()
    assert not DecoPanel().grab().isNull()
