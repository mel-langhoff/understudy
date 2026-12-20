"""Visual themes for the Understudy desktop application."""

STYLE = """
* {font-family:'Segoe UI',sans-serif;font-size:13px;color:#fff1ff;}
QMainWindow,QWidget#root,QWidget {background:#160a22;}
QFrame#header {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #310b38,stop:0.5 #241038,stop:1 #470c46);border-bottom:1px solid #ff269f;}
QFrame#panel {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #32183f,stop:1 #1e102f);border:2px solid #d646bd;border-top:2px solid #ff71d5;border-bottom:4px solid #75136e;border-radius:8px;}
QFrame#panel QLabel,QFrame#panel QCheckBox {background:transparent;}
QLabel#brand {font-size:25px;font-weight:800;letter-spacing:3px;color:#ff8ed9;background:transparent;}
QLabel#subtitle {font-size:11px;font-weight:600;letter-spacing:2px;color:#e1bcff;background:transparent;}
QLabel#heading {font-family:'Consolas',monospace;font-size:14px;font-weight:700;color:#ff8edc;background:transparent;}
QLabel#muted {color:#e1b9ed;font-size:12px;background:transparent;}
QPushButton {
    font-family:'Segoe UI',sans-serif;font-weight:600;
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #813263,stop:.13 #673057,stop:.74 #412043,stop:1 #481e45);
    color:#fff2ff;border:1px solid #ee62c6;border-top:2px solid #ffabdf;border-bottom:5px solid #d91693;
    border-radius:7px;padding:6px 11px;
}
QPushButton:hover {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #bd448e,stop:1 #733263);border-top:2px solid #ffe0f7;border-bottom:5px solid #ff36b0;}
QPushButton:pressed {background:#c12b88;border-top:2px solid #712054;border-bottom:2px solid #ff4fbd;padding-top:9px;}
QPushButton[accent="violet"] {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #6e469e,stop:.2 #523374,stop:1 #372253);border:1px solid #bb86ff;border-top:2px solid #e5caff;border-bottom:5px solid #a34cff;}
QPushButton[accent="violet"]:hover {background:#7047a0;border-bottom:5px solid #d49dff;}
QPushButton[accent="violet"]:pressed {background:#8958bd;border-top:2px solid #402961;border-bottom:2px solid #ad6fff;}
QPushButton#primary,QPushButton:checked {
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ff80d1,stop:.12 #ff46b4,stop:.8 #e70e8e,stop:1 #af086f);
    color:#fff8ff;font-weight:800;border:1px solid #ff9bdc;border-top:2px solid #ffd1ed;border-bottom:5px solid #ff14a8;
}
QPushButton#primary:hover,QPushButton:checked:hover {background:#ff45b5;border-bottom:5px solid #ffb3e5;}
QPushButton#primary:pressed,QPushButton:checked:pressed {background:#b81379;border-top:2px solid #a10a62;border-bottom:2px solid #ff75c8;}
QPushButton:disabled {color:#997ba8;background:#292039;border:1px solid #533b60;border-bottom:4px solid #3e294d;}
QTabWidget::pane {border:2px solid #bf36b5;border-radius:8px;top:-1px;background:#190e27;}
QTabBar::tab {background:#432651;color:#e5caf8;padding:10px 21px;border:1px solid #8953b2;border-top:3px solid #b784fb;border-bottom:4px solid #8750d1;border-top-left-radius:7px;border-top-right-radius:7px;margin-right:3px;font-weight:600;}
QTabBar::tab:selected {color:#fff;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ee2aab,stop:1 #951066);border:1px solid #ff87d6;border-top:3px solid #ffb7e9;border-bottom:4px solid #ff3ba9;}
QTabBar::tab:hover {background:#773c86;}
QSlider::groove:horizontal {height:8px;background:#170d23;border:1px solid #a0449a;border-radius:4px;}
QSlider::sub-page:horizontal {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #a64bfc,stop:.55 #ed37d0,stop:1 #ff248d);border-radius:4px;}
QSlider::handle:horizontal {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffc3e8,stop:.3 #ff57c4,stop:1 #d70a88);width:16px;margin:-5px 0;border:1px solid #ffc8ed;border-bottom:3px solid #a70e79;border-radius:4px;}
QComboBox,QSpinBox,QDoubleSpinBox,QListWidget {background:#251334;border:1px solid #d868d5;border-bottom:3px solid #9c4cce;border-radius:5px;padding:5px;}
QListWidget::item {padding:7px;} QListWidget::item:selected {background:#bd218b;}
QCheckBox::indicator {width:15px;height:15px;border:1px solid #f36dc9;border-radius:4px;background:#251334;}
QCheckBox::indicator:checked {background:#ff159b;border:2px solid #ffc3e9;}
QGraphicsView {background:#17121b;border:1px solid #b76ad6;border-radius:5px;}
QScrollArea {border:0;background:transparent;}
QScrollBar:vertical {background:#23102f;width:8px;margin:0;}
QScrollBar::handle:vertical {background:#d43aa9;min-height:30px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
QStatusBar {background:#300d37;color:#f0bce8;} QMenuBar,QMenu {background:#35143e;}
QMenu::item:selected,QMenuBar::item:selected {background:#bd208d;}
"""
