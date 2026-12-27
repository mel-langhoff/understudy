"""One layout, two palettes. All assets are packaged beside the module."""
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "atelier_assets"
PALETTES = {
    "art_deco": dict(bg="#12110F", panel="#211E19", raised="#302B22", text="#FCF2DC",
                     muted="#C9B995", accent="#D6B466", ink="#21180B", hover="#EED18F",
                     border="#79623B", focus="#F1D693", field="#302B23", field_text="#FFF3DB",
                     selected="#705A34", canvas="#33302A", disabled="#A49A86", line="#4D4231"),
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
        shell += f'background-image:url("{(ASSETS / "leopard.jpg").as_posix()}");background-repeat:repeat;'
    control_bg=p["field"] if pink else p["raised"]
    control_text=p["field_text"] if pink else p["text"]
    return f"""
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
