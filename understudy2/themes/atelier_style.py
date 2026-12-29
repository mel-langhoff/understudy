"""One layout, two palettes. All assets are packaged beside the module."""
from pathlib import Path
from .atelier_beach import BEACH_PALETTE,palette_css
from .atelier_cottage import COTTAGE_PALETTE,cottage_css

ASSETS = Path(__file__).resolve().parent / "atelier_assets"
PALETTES = {
    "cottagecore": COTTAGE_PALETTE,
    "beach_day": BEACH_PALETTE,
    "art_deco": dict(bg="#160F12", panel="#28191C", raised="#392226", text="#FFF0D9",
                     muted="#D2BDA7", accent="#E6BE74", ink="#321610", hover="#F6D99C",
                     border="#937044", focus="#FFE2A1", field="#302326", field_text="#FFF0D9",
                     selected="#6C343B", canvas="#29272A", disabled="#A9958B", line="#5E373A"),
    "george_foreman": dict(bg="#21102F", panel="#341B43", raised="#47234E", text="#FFF4FB",
                     muted="#F9B9DB", accent="#FF94CD", ink="#790532", hover="#FFCFEB",
                     border="#E2AB5D", focus="#FFB9E1", field="#FFE0F0", field_text="#790532",
                     selected="#A30050", canvas="#38213E", disabled="#C7A7C3", line="#6D3B65"),
}

def stylesheet(name):
    p=PALETTES[name]
    pink=name=="george_foreman"
    shell = f'background-color:{p["panel"]};'
    if pink:
        shell += f'border-image:url("{(ASSETS / "leopard_large.jpg").as_posix()}") 0 0 0 0 repeat repeat;'
    control_bg=p["field"] if pink else p["raised"]
    control_text=p["field_text"] if pink else p["text"]
    base = f"""
    QWidget {{font-family:"Segoe UI";font-size:13px;color:{p['text']};background-color:{p['bg']};}}
    QLabel,QCheckBox,QRadioButton,QSlider {{background:transparent;}}
    QFrame#header {{background:{p['panel']};border-bottom:1px solid {p['border']};}}
    QLabel#brand {{font-family:"Georgia";font-size:19px;font-weight:bold;color:{p['accent']};}}
    QLabel#subtitle,QLabel#muted {{color:{p['muted']};font-size:12px;}}
    QLabel#heading {{color:{p['accent']};font-weight:700;font-size:13px;background:{p['panel']};padding:3px 5px;border-radius:3px;}}
    QLabel#plaque {{color:{p['accent']};font-weight:700;font-size:14px;}}
    QLabel#atelierTitle {{font-family:"Georgia";font-size:21px;font-weight:bold;color:{p['accent']};}}
    QFrame#atelierRail {{ {shell} border:1px solid {p['border']};border-radius:9px;}}
    QFrame#atelierCard,QFrame#panel,QFrame#goldFrame {{background:{p['panel']};border:1px solid {p['border']};border-radius:7px;}}
    QWidget#atelierTransparent,QFrame#atelierTransparent {{background:transparent;border:none;}}
    QFrame#canvasCard {{background:{p['panel']};border:1px solid {p['line']};border-radius:6px;}}
    QPushButton,QToolButton {{background:{control_bg};color:{control_text};border:1px solid {p['border']};border-radius:5px;padding:5px 8px;font-weight:600;}}
    QPushButton:hover,QToolButton:hover {{background:{p['hover']};color:{p['ink']};}}
    QPushButton:pressed,QPushButton:checked,QToolButton:checked {{background:{p['selected']};color:{p['text']};border-color:{p['focus']};}}
    QPushButton#primary {{background:{p['accent']};color:{p['ink']};border-color:{p['focus']};font-weight:700;}}
    QPushButton#primary:hover {{background:{p['hover']};}}
    QPushButton:disabled,QToolButton:disabled,QPushButton#primary:disabled {{background:{p['panel']};color:{p['disabled']};border-color:{p['line']};}}
    QPushButton:focus,QToolButton:focus,QComboBox:focus,QPlainTextEdit:focus,QLineEdit:focus {{border:2px solid {p['focus']};}}
    QComboBox,QSpinBox,QDoubleSpinBox,QLineEdit,QListWidget,QTextEdit,QPlainTextEdit,QTextBrowser {{background:{p['field']};color:{p['field_text']};border:1px solid {p['border']};border-radius:5px;padding:5px;selection-background-color:{p['selected']};selection-color:{p['text']};}}
    QComboBox QAbstractItemView {{background:{p['field']};color:{p['field_text']};selection-background-color:{p['selected']};selection-color:{p['text']};}}
    QComboBox::drop-down {{border-left:1px solid {p['border']};width:20px;}}
    QTabWidget::pane {{border:1px solid {p['line']};}}
    QTabBar::tab {{background:{p['panel']};border:1px solid {p['line']};padding:6px 12px;margin-right:2px;}}
    QTabBar::tab:selected {{background:{p['raised']};border-bottom:2px solid {p['accent']};}}
    QGraphicsView {{background:{p['canvas']};border:1px solid {p['border']};}}
    QSlider::groove:horizontal {{height:5px;background:{p['bg']};border-radius:2px;}}
    QSlider::sub-page:horizontal {{background:{p['accent']};}}
    QSlider::handle:horizontal {{width:13px;margin:-5px 0;background:{p['accent']};border:1px solid {p['focus']};border-radius:6px;}}
    QScrollArea {{border:none;background:transparent;}}
    QScrollBar:vertical {{background:{p['bg']};width:10px;}}
    QScrollBar::handle:vertical {{background:{p['border']};min-height:28px;border-radius:4px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    QSplitter::handle {{background:{p['line']};}}
    QSplitter::handle:hover {{background:{p['accent']};}}
    QMenuBar,QMenu,QStatusBar {{background:{p['panel']};color:{p['text']};}}
    QMenuBar::item:selected,QMenu::item:selected {{background:{p['selected']};}}
    QProgressBar {{background:{p['bg']};border:1px solid {p['border']};border-radius:4px;text-align:center;}}
    QProgressBar::chunk {{background:{p['accent']};}}
    QToolTip {{background:{p['panel']};color:{p['text']};border:1px solid {p['border']};}}
    """

    if name=="beach_day":return base+palette_css()
    if name=="cottagecore":return base+cottage_css()
    if pink:
        leopard=(ASSETS/"leopard_large.jpg").as_posix()
        return base + f"""
        QScrollArea#atelierRailScroll,QWidget#atelierRailViewport {{background:transparent;border:none;}}
        QFrame#header,QFrame[stageRole="toolbar"],QFrame[stageRole="footer"] {{
            background-color:#4D143E;border-image:url("{leopard}") 0 0 0 0 repeat repeat;
            border:2px solid #DAB66E;border-radius:5px;
        }}
        QLabel#brand {{background:#3B1034;color:#FFD1E9;padding:4px 7px;border:1px solid #EABF75;border-radius:5px;}}
        QFrame#canvasCard {{background:#341B43;border:2px solid #FF82CB;}}
        QPushButton:checked,QToolButton:checked {{background:#A5005E;color:#FFF5FB;border:2px solid #FF96DB;}}
        QPushButton#primary {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FFD5ED,stop:1 #FF79C3);color:#65052E;border:1px solid #FFDE8C;}}
        QPushButton#primary:disabled {{background:#341B43;color:#C7A7C3;border-color:#6D3B65;}}
        QTabBar::tab {{background:#441746;border:1px solid #E2AB5D;border-top-left-radius:6px;border-top-right-radius:6px;}}
        QTabBar::tab:selected {{background:#A5005E;color:#FFF4FB;border-bottom:2px solid #FFB9E1;}}
        QSplitter::handle {{background:#CA508E;}}
        """
    stage = (ASSETS / "theatre_proscenium.png").as_posix()
    return base + f"""
    QFrame#header {{
        background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #482226,stop:.53 #2B151B,stop:1 #170F13);
        border-bottom:2px solid #BF9551;
    }}
    QLabel#brand {{font-family:"Georgia";font-size:21px;color:#F3CD83;}}
    QLabel#heading {{font-family:"Georgia";font-weight:700;color:#F1CB80;background:transparent;padding:4px 6px;}}
    QLabel#atelierTitle {{font-family:"Georgia";font-size:24px;color:#F3CD83;}}
    QFrame#atelierRail {{
        background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #34181F,stop:.45 #241417,stop:1 #381921);
        border:1px solid #B88C50;border-radius:3px;
    }}
    QFrame#atelierCard,QFrame#panel,QFrame#goldFrame {{
        background:#26191C;border:1px solid #87633D;border-radius:3px;
    }}
    QFrame#canvasCard {{background:#191316;border:1px solid #B58A4C;border-radius:0px;}}
    QFrame[stageRole="toolbar"],QFrame[stageRole="footer"] {{
        background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #43272B,stop:1 #211619);
        border:1px solid #B98D51;border-radius:2px;
    }}
    QPushButton,QToolButton {{border-radius:3px;background:#39252A;border-color:#8B6741;}}
    QPushButton:checked,QToolButton:checked {{background:#6C343B;border-color:#F3CD83;color:#FFF1D9;}}
    QPushButton#primary {{
        background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #F6DBA1,stop:.48 #E6BE74,stop:1 #BC8D4B);
        color:#321610;border:1px solid #F6D99C;
    }}
    QPushButton#primary:disabled {{background:#28191C;color:#A9958B;border-color:#5E373A;}}
    QGraphicsView {{background:#29272A;border:1px solid #785B39;}}
    QPlainTextEdit,QLineEdit,QComboBox {{border-radius:3px;}}
    QTabBar::tab {{background:#34201D;border:1px solid #9E7546;border-top-left-radius:9px;border-top-right-radius:9px;padding:6px 13px;}}
    QTabBar::tab:selected {{background:#49292C;border-bottom:2px solid #E6BE74;}}
    QSplitter::handle {{background:#503235;}}
    QSplitter::handle:hover {{background:#E6BE74;}}
    QLabel#atelierEntranceArt {{border-image:url("{stage}") 0 0 0 0 stretch stretch;}}
    """
