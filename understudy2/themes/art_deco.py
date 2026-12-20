"""Understudy · Electric Palace"""
from .palette import ThemePalette

PALETTE = ThemePalette(
    background="#06121F", panel="#0D2637", raised="#143B52",
    text="#FFF7DF", muted="#B8D4DA", gold="#FFD365",
    turquoise="#3CF5DC", emerald="#007660", sapphire="#153EAB",
    disabled="#85959F",
)


def build_stylesheet(p: ThemePalette = PALETTE) -> str:
    return f"""
* {{font-family:"Segoe UI",sans-serif; font-size:13px; color:{p.text};}}
QWidget {{background:{p.background};}}
QLabel,QCheckBox,QSlider {{background:transparent;}}
QFrame#header {{
 background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #004D4D,stop:.32 #092842,stop:.7 #0B2055,stop:1 {p.sapphire});
 border-top:2px solid {p.gold};
}}
QLabel#brand {{font-family:"Georgia",serif; font-weight:700; letter-spacing:4px; font-size:25px; color:{p.gold};}}
QLabel#subtitle {{color:{p.turquoise};font-weight:600;font-size:11px;letter-spacing:3px;}}
QLabel#muted {{color:{p.muted};font-size:12px;}}
QLabel#heading {{font-size:13px;letter-spacing:1px;font-weight:700;color:{p.gold};padding:2px 4px;}}
QFrame#panel {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #0A3747,stop:.25 {p.panel},stop:1 #091B2F);border:1px solid #AC8A49;}}
QPushButton {{
 background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {p.raised},stop:1 #11283B);
 border:1px solid #578694; border-bottom:2px solid #379B9F;
 padding:6px 10px;font-weight:600;
}}
QPushButton[accent="violet"] {{background:{p.sapphire};border-color:#689CFF;}}
QPushButton:hover,QPushButton[accent="violet"]:hover {{background:{p.emerald};border-color:{p.turquoise};}}
QPushButton:checked {{background:{p.emerald};border:1px solid {p.gold};border-bottom:3px solid {p.turquoise};}}
QPushButton#primary {{
 background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FFF2B9,stop:.5 {p.gold},stop:1 #ECAE38);
 color:{p.background};border:1px solid #FFE7A2;border-bottom:3px solid #AD7525;font-weight:700;
}}
QPushButton#primary:hover {{background:{p.turquoise};border-color:#A9FFF5;}}
QPushButton:pressed,QPushButton#primary:pressed {{background:#005A56;color:white;}}
QPushButton:focus,QComboBox:focus,QDoubleSpinBox:focus {{border:2px solid {p.turquoise};}}
QPushButton:disabled,QPushButton#primary:disabled {{color:{p.disabled};background:{p.panel};border-color:#355269;}}
QTabWidget::pane {{border-top:1px solid #90723C;}}
QTabBar::tab {{padding:9px 19px;margin-right:3px;background:{p.panel};border-top:2px solid #416479;}}
QTabBar::tab:selected {{background:{p.sapphire};border-top:2px solid {p.gold};font-weight:bold;}}
QTabBar::tab:hover {{background:{p.emerald};}}
QSlider::groove:horizontal {{height:5px;background:#06121C;border:1px solid #466478;}}
QSlider::sub-page:horizontal {{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {p.emerald},stop:1 {p.turquoise});}}
QSlider::handle:horizontal {{width:12px;margin:-5px 0;border:1px solid #FFFFCB;background:{p.gold};}}
QSlider::handle:horizontal:hover {{background:{p.turquoise};}}
QComboBox,QDoubleSpinBox,QSpinBox,QListWidget,QLineEdit {{background:#071C2A;border:1px solid #638992;padding:5px;}}
QListWidget::item {{padding:7px;}}
QListWidget::item:selected,QComboBox QAbstractItemView {{selection-background-color:{p.sapphire};}}
QCheckBox::indicator {{width:14px;height:14px;border:1px solid {p.gold};background:{p.background};}}
QCheckBox::indicator:checked {{background:{p.turquoise};border:3px solid {p.emerald};width:10px;height:10px;}}
QGraphicsView {{background:#101418;border:1px solid #537076;}}
QScrollArea {{border:none;background:transparent;}}
QScrollBar:vertical {{background:{p.panel};width:9px;}}
QScrollBar::handle:vertical {{background:{p.emerald};min-height:28px;}}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
QMenuBar,QMenu,QStatusBar {{background:#081A27;color:{p.muted};}}
QMenu::item:selected,QMenuBar::item:selected {{background:{p.emerald};color:white;}}
QProgressBar {{border:1px solid {p.gold};text-align:center;}}
QProgressBar::chunk {{background:{p.emerald};}}
"""


STYLE = build_stylesheet()
