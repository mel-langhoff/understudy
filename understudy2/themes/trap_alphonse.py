"""Understudy desktop costume: UI-only, offline, no model imports."""
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QPixmap, QMovie
from PySide6.QtWidgets import QLabel, QVBoxLayout, QPushButton, QProgressBar, QFrame, QDialog

ASSETS = Path(__file__).parent / "graphics" / "alphonse_trap"
PUNS = ("Places, darling! The stencil is the star.",
        "I'm a director, not a drama llama.",
        "Break a leg, not your engraving bit.",
        "All that glitters is a carefully placed highlight.",
        "The show must glow!", "That's a wrap, sweetheart!")

STYLE = """
QWidget {color:#fff4fc;background:#21102f;}
QLabel,QCheckBox,QSlider {background:transparent;}
QFrame#header {background:#160a23;border-top:0;border-bottom:2px solid #ff1493;}
QFrame#header QLabel#brand {font-family:Georgia;font-size:19px;letter-spacing:1px;color:#ffcee6;font-weight:800;}
QFrame#header QPushButton#nav, QFrame#header QPushButton {min-height:0;min-width:0;padding:4px 9px;font-size:13px;border:1px solid #f788c6;border-radius:6px;background:#fbc7e2;color:#7e0737;}
QFrame#header QPushButton#nav:checked, QFrame#header QPushButton:hover {background:#e51472;color:white;border-color:#ffcde4;}
QFrame#panel,QFrame#goldFrame {background:#261334;border:1px solid #c55093;border-radius:8px;}
QLabel#plaque {background:#ffc7e4;color:#790d39;border:1px solid #ff77b7;border-radius:5px;font-size:13px;padding:3px 9px;}
QLabel#heading {color:#ff9dd1;}
QLabel#muted {color:#efcde5;}
QPushButton,QPushButton[accent="violet"] {background:#f8b8de;color:#780b3b;border:1px solid #e968ad;border-radius:6px;padding:5px 9px;}
QPushButton:hover,QPushButton[accent="violet"]:hover {background:#ffe0f1;color:#780b3b;border-color:#ff1493;}
QPushButton#primary,QPushButton:checked {background:#d00962;color:white;border:1px solid #ff78b3;}
QPushButton:disabled,QPushButton#primary:disabled {background:#51324f;color:#c8a8bf;border-color:#694564;}
QComboBox,QDoubleSpinBox,QSpinBox,QListWidget,QLineEdit,QPlainTextEdit,QTextEdit {background:#fce3f0;color:#661337;border:1px solid #dd78ac;border-radius:4px;padding:4px;selection-background-color:#d00962;selection-color:white;}
QComboBox QAbstractItemView {background:#fce3f0;color:#661337;}
QTabWidget::pane {border:1px solid #a3498b;background:#1c1029;}
QTabBar::tab {background:#4b2550;color:#ffe5f5;border:1px solid #a3498b;padding:6px 12px;}
QTabBar::tab:selected {background:#d00962;color:white;}
QMenuBar,QMenu,QStatusBar {background:#201029;color:#ffd9ee;}
QMenu::item:selected,QMenuBar::item:selected {background:#d00962;color:white;}
QProgressBar {background:#38203f;border:1px solid #f18dca;border-radius:5px;text-align:center;color:white;min-height:11px;}
QProgressBar::chunk {background:#f52a91;border-radius:4px;}
QScrollBar::handle:vertical {background:#f080bc;}
QFrame#trapSplash {background:#1a0b25;border:2px solid #f84ca9;border-radius:12px;}
QFrame#trapSplash QLabel {color:#ffcae7;}
"""

class AlphonseLabel(QLabel):
    def __init__(self, window):
        super().__init__(window)
        self.window=window
        self.index=0
        self.setObjectName("trapAlphonse")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Alphonse — click for a theatre pun")
        self.setStyleSheet("background:transparent;border:0;")
        pix=QPixmap(str(ASSETS/"chair.png"))
        self.setPixmap(pix.scaled(122,72,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        self.setFixedSize(126,74)
    def mousePressEvent(self,event):
        self.window.statusBar().showMessage(PUNS[self.index % len(PUNS)],5000)
        self.index+=1
        super().mousePressEvent(event)

def compact_header(window, enabled):
    """Only change the existing header; keep every button and its signal."""
    h=window.iced_header_layout
    header=window._trap_header
    if not hasattr(window,"_trap_al"):
        window._trap_al=AlphonseLabel(window)
        h.insertWidget(0,window._trap_al)
    window._trap_al.setVisible(enabled)
    window._trap_marquee.setVisible(not enabled)
    banner=getattr(window,"trap_banner",None)
    if banner is not None:banner.hide()
    header.setMinimumHeight(0)
    header.setMaximumHeight(80 if enabled else 16777215)
    h.setContentsMargins(*( (8,2,8,2) if enabled else (18,9,18,9) ))
    h.setSpacing(6 if enabled else 12)
    # Original fixed 30px spacer only; leave stretch spacers untouched.
    for i in range(h.count()):
        sp=h.itemAt(i).spacerItem()
        if sp is not None and sp.sizeHint().width() in (30,4):
            sp.changeSize(4 if enabled else 30,0,sp.sizePolicy().horizontalPolicy(),sp.sizePolicy().verticalPolicy())
    window.brand_logo.setVisible(not enabled)
    if enabled:
        window.brand_wordmark.hide()
        window.brand_title.show()
        window.brand_subtitle.hide()
        window.studio_button.setText("Studio")
        window.layer_button.setText("Fourth Wall")
        for b in window.iced_nav:
            b.setText(b.text().split("\n")[-1])
            b.show()
        for b in [window.studio_button,window.layer_button,*window.iced_nav,window.new_button]:
            b.setMinimumHeight(30)
            h.setStretchFactor(b,0)
        window.new_button.setText("+ New")
    else:
        window.new_button.setMinimumHeight(0)
    h.invalidate()

def build_splash(splash):
    """Animated GIF plays only while the splash is visible. Real readiness bar."""
    splash.setFixedSize(620,460)
    layout=QVBoxLayout(splash)
    layout.setContentsMargins(16,10,16,10)
    layout.setSpacing(5)
    box=QFrame();box.setObjectName("trapSplash")
    content=QVBoxLayout(box);content.setContentsMargins(12,10,12,10)
    layout.addWidget(box)
    title=QLabel("UNDERSTUDY");title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    title.setStyleSheet("font-family:Georgia;font-size:25px;font-weight:bold;color:#ffb8de;")
    content.addWidget(title)
    art=QLabel();art.setAlignment(Qt.AlignmentFlag.AlignCenter);art.setMinimumHeight(300)
    movie=QMovie(str(ASSETS/"escalade.gif"))
    if movie.isValid():
        # Assets are pre-sized; no runtime model or large animation cache.
        movie.setScaledSize(QSize(300,300))
        art.setMovie(movie);splash._trap_movie=movie;movie.start()
    else:
        pix=QPixmap(str(ASSETS/"escalade.png"))
        art.setPixmap(pix.scaled(540,300,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    content.addWidget(art,1)
    line=QLabel("Places, darling! Alphonse is pulling up.")
    line.setAlignment(Qt.AlignmentFlag.AlignCenter);content.addWidget(line)
    splash.grill=QProgressBar();splash.grill.setRange(0,100);splash.grill.setValue(0);splash.grill.setTextVisible(False)
    content.addWidget(splash.grill)
    splash._trap_skip=QPushButton("Skip entrance")
    splash._trap_skip.setEnabled(False)
    content.addWidget(splash._trap_skip,0,Qt.AlignmentFlag.AlignHCenter)

def preview_entrance(parent):
    dialog=QDialog(parent)
    dialog.setWindowTitle("Trap Barbie — entrance preview")
    build_splash(dialog)
    dialog.grill.setRange(0,0)  # Preview, not actual loading.
    dialog._trap_skip.setText("Close preview")
    dialog._trap_skip.setEnabled(True)
    dialog._trap_skip.clicked.connect(dialog.accept)
    try:dialog.exec()
    finally:
        if hasattr(dialog,"_trap_movie"):dialog._trap_movie.stop()
