"""The optional Trap Barbie theme: gold, chrome, and hot pink RGB."""
from pathlib import Path

DIAMOND = (Path(__file__).parent / "graphics" / "diamond.png").as_posix()
STYLE = """
* {font-family:"Segoe UI",sans-serif;font-size:13px;color:#FFF1DA;}
QWidget {background:#290D20;}
QLabel,QCheckBox,QSlider {background:transparent;}
QFrame#header {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #4C164B,stop:.45 #3D0627,stop:1 #511A4C);border-top:3px solid #FFDA74;border-bottom:2px solid #FF20B6;}
QLabel#brand {font-family:"Georgia",serif;font-weight:900;letter-spacing:4px;font-size:25px;color:#FFE295;}
QLabel#subtitle {color:#FF79D9;font-size:11px;letter-spacing:3px;font-weight:700;}
QLabel#heading {color:#FFE18D;font-weight:700;letter-spacing:1px;}
QLabel#muted {color:#E4CBEF;font-size:12px;}
QFrame#panel {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #590B37,stop:.16 #390A29,stop:1 #290D20);border:2px solid #CFA047;border-top:2px solid #FFE5A0;border-bottom:4px solid #D50996;border-radius:8px;}
QPushButton {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FFF3C2,stop:.1 #E1BD66,stop:.20 #C79A37,stop:.49 #F7D883,stop:.70 #B78326,stop:.95 #A97320,stop:1 #FFEAAA);color:#2B1733;border:1px solid #F8D67A;border-top:2px solid #FFF3CA;border-bottom:5px solid #F12BAA;border-radius:7px;padding:5px 10px;font-weight:750;}
QPushButton:hover {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FFFCE5,stop:.46 #FFE4A0,stop:1 #CF9B30);border-bottom-color:#FF8AD9;}
QPushButton:pressed {background:#AF771E;border-bottom:2px solid #FB69D0;border-top:5px solid #795414;}
QPushButton[accent="violet"] {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #9A73C8,stop:.2 #694B90,stop:1 #493161);color:#FFF3FF;border:1px solid #C994FF;border-bottom:5px solid #B45DFF;}
QPushButton#primary,QPushButton:checked {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FFB0E5,stop:.12 #FA52BA,stop:.55 #D91891,stop:1 #941064);color:#FFF3FF;border:1px solid #FFE2A0;border-top:2px solid #FFF2B6;border-bottom:5px solid #DAAC42;}
QPushButton#primary:hover,QPushButton:checked:hover {background:#EB379F;}
QPushButton:disabled,QPushButton#primary:disabled {background:#362A43;color:#9C8BA9;border:1px solid #705E76;border-bottom:4px solid #56445F;}
QPushButton:focus,QComboBox:focus,QDoubleSpinBox:focus {border:2px solid #FF6BCB;}
QTabWidget::pane {border-top:2px solid #D6AC51;}
QTabBar::tab {background:#533769;border:1px solid #9670AD;border-top:2px solid #CCAAF1;border-bottom:4px solid #BE299F;padding:9px 17px;margin-right:3px;color:#F6DBFF;border-top-left-radius:7px;border-top-right-radius:7px;}
QTabBar::tab:selected {background:#B61983;color:white;border-top:2px solid #FFE8AE;border-bottom:4px solid #F5CE68;font-weight:700;}
QTabBar::tab:hover {background:#9B3A96;}
QSlider::groove:horizontal {height:7px;background:#1B1024;border:1px solid #AD744A;border-radius:3px;}
QSlider::sub-page:horizontal {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #9B55EC,stop:.5 #FF43BD,stop:1 #FFD76C);border-radius:3px;}
QSlider::handle:horizontal {width:25px;height:24px;margin:-9px 0;background:transparent;border-image:url("DIAMOND_PATH");}
QComboBox,QDoubleSpinBox,QSpinBox,QListWidget,QLineEdit {background:#261835;color:#F8E5FE;border:1px solid #C29656;border-bottom:3px solid #9A5AC9;border-radius:4px;padding:5px;}
QListWidget::item {padding:7px;}
QListWidget::item:selected,QComboBox QAbstractItemView {selection-background-color:#A32382;}
QCheckBox::indicator {width:15px;height:15px;border:1px solid #DFB45F;border-radius:3px;background:#290D20;}
QCheckBox::indicator:checked {background:#FF32B2;border:3px solid #FFE39D;width:11px;height:11px;}
QGraphicsView {background:#170F22;border:1px solid #AE8950;}
QScrollArea {border:none;background:transparent;}
QScrollBar:vertical {background:#2B1A3E;width:10px;}
QScrollBar::handle:vertical {background:#BA8F44;min-height:28px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QMenuBar,QMenu,QStatusBar {background:#2B173A;color:#FCE3B1;}
QMenu::item:selected,QMenuBar::item:selected {background:#AB217F;color:white;}
QProgressBar {border:1px solid #E5B85A;text-align:center;}
QProgressBar::chunk {background:#FF32B2;}
""".replace("DIAMOND_PATH", DIAMOND)

# The jewelry-store treatment: black velvet, luminous pink edges, and deep gold bevels.
STYLE += """
QWidget {background:#120817;color:#FFF8FD;font-size:13px;}
QFrame#header {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #0B050E,stop:.48 #1F0827,stop:1 #08030D);border-top:2px solid #EFC36B;border-bottom:3px solid #FF25AE;}
QLabel#brand {font-size:32px;color:#FFDD85;}
QLabel#subtitle {font-family:"Segoe Script";font-size:19px;font-weight:700;color:#FF50C2;letter-spacing:0;}
QFrame#panel,QFrame#goldFrame {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #230920,stop:.15 #100612,stop:.86 #130716,stop:1 #360B31);border:2px solid #EE4EBB;border-top:2px solid #FF9BDE;border-bottom:3px solid #FF1CAC;border-radius:12px;}
QFrame#goldFrame {border:3px solid #F3C568;border-radius:13px;}
QLabel#plaque {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FFFFDF,stop:.18 #FEE9AD,stop:.48 #D8942C,stop:.53 #FFF0AB,stop:1 #A76A17);border:1px solid #FFF6C7;border-bottom:3px solid #AB6D20;border-radius:8px;color:#170B07;font-size:15px;font-weight:900;padding:3px 12px;}
QLabel#heading {color:#FFE7A1;font-weight:800;font-size:14px;}
QLabel#muted {color:#F0D7EF;}
QPushButton {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FDF5CE,stop:.13 #F0D17A,stop:.39 #C38D30,stop:.52 #FFF3B4,stop:.75 #D9A345,stop:1 #98601A);color:#241108;border:2px solid #FBE1A2;border-bottom:4px solid #9D671B;border-radius:9px;font-weight:800;}
QPushButton:hover {border-color:#FFFFF6;border-bottom-color:#FF61C7;background:#FFE5A0;}
QPushButton#primary,QPushButton:checked {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FF8DD6,stop:.18 #DD1796,stop:.45 #6C0959,stop:.7 #9F125F,stop:1 #D426A3);color:white;border:2px solid #FFD1EE;border-bottom:4px solid #FF39B4;}
QPushButton[accent="violet"],QPushButton#nav {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #A51A65,stop:.12 #2C102D,stop:.48 #100712,stop:.87 #510B32,stop:1 #A81768);color:#FFF5FF;border:2px solid #C27AB8;border-top:2px solid #FFE1F4;border-bottom:4px solid #BD32AE;}
QPushButton#nav {font-size:15px;padding:10px 8px;min-height:52px;min-width:72px;}
QPushButton#nav:checked,QPushButton#nav:hover,QPushButton[accent="violet"]:hover {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FF7BDD,stop:.16 #CE1899,stop:.65 #79115D,stop:1 #E12FA8);border:2px solid #FFE0F5;border-bottom:4px solid #FF2AB4;}
QPushButton#nav:disabled,QPushButton:disabled {color:#A38B9F;background:#271729;border:1px solid #704463;border-bottom:3px solid #54324D;}
QPushButton#generate:disabled {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #F5D180,stop:.48 #9C6B2C,stop:.55 #E5BE75,stop:1 #8D5D24);color:#3F2D18;border:2px solid #FFE7AC;border-bottom:4px solid #80531E;}
QTabWidget::pane {border:2px solid #E12DA7;border-radius:8px;background:#10090F;}
QTabBar::tab {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #643448,stop:.18 #270B25,stop:1 #1B0A20);border:2px solid #C89646;border-bottom:3px solid #D6249F;color:#FFF5FC;padding:9px 18px;min-width:78px;}
QTabBar::tab:selected {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FF6AC4,stop:.2 #B31981,stop:1 #570946);border-color:#FF9CDC;border-bottom-color:#FF2EAE;}
QComboBox,QDoubleSpinBox,QSpinBox,QListWidget,QLineEdit {background:#21091A;border:1px solid #DD9A53;border-bottom:2px solid #DE48B6;border-radius:5px;}
QGraphicsView {background:#09050B;border:0;border-radius:3px;}
QSlider::groove:horizontal {height:10px;background:#100410;border:1px solid #C43297;border-radius:5px;}
QSlider::sub-page:horizontal {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FFDBF5,stop:.35 #FF58BF,stop:.63 #DC0F8B,stop:1 #9A0A63);border:1px solid #FF9EDB;border-radius:5px;}
QScrollArea {background:transparent;border:none;}
QStatusBar,QMenuBar,QMenu {background:#100611;}
"""
STYLE += """
QPushButton#nav {font-size:16px;font-weight:750;min-width:65px;}
QLabel#plaque {min-width:100px;}
"""

STYLE += 'QWidget { background-color:#290D20; color:#FFF9FC; }\nQLabel,QCheckBox,QSlider { background:transparent; }\nQFrame#header {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #650039,stop:.5 #C60070,stop:1 #650039);border:2px solid #FFD700;}\nQFrame#panel,QFrame#goldFrame {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #520B35,stop:1 #290D20);border:2px solid #FFD700;border-radius:9px;}\nQPushButton#nav,QPushButton[accent="violet"],QPushButton#primary,QPushButton#generate {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FFB5DE,stop:.23 #F42B9E,stop:.49 #B90062,stop:.51 #85004C,stop:1 #E00080);color:white;border:2px solid #FFD700;border-bottom:4px solid #A76B00;border-radius:8px;font-weight:800;}\nQPushButton#nav:hover,QPushButton#primary:hover,QPushButton#generate:hover {border-color:#FFF9FC;background:#C60070;}\nQPushButton#nav:checked {border:3px solid #FFF0AD;}\nQPushButton:disabled,QPushButton#generate:disabled,QPushButton#nav:disabled {background:#442238;color:#C7A8BC;border:1px solid #79576B;}\nQComboBox,QSpinBox,QDoubleSpinBox,QLineEdit,QPlainTextEdit,QTextEdit,QListWidget {background:#21091A;border:1px solid #FFD700;color:#FFF9FC;selection-background-color:#A60060;}\nQGraphicsView {background:#10090F;border:1px solid #C99700;}\nQProgressBar {background:#10090F;border:2px solid #FFD700;border-radius:7px;text-align:center;color:white;}\nQProgressBar::chunk {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #FFB5DE,stop:.5 #FF1493,stop:1 #A8005B);border-radius:5px;}\nQMenu,QMenuBar,QStatusBar {background:#10090F;color:#FFF0AD;}\nQMenu::item:selected {background:#A60060;color:white;}\nQScrollArea {background:transparent;border:none;}\n'

# TRAP_BARBIE_V2
STYLE += 'QWidget {background-color:#31051e;color:#fff5fb;}\nQLabel,QCheckBox,QSlider {background:transparent;}\nQFrame#header {background:#51042b;border:2px solid #ffd35b;}\nQFrame#panel,QFrame#goldFrame {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #59052f,stop:1 #250319);border:3px solid #ffc64c;border-top-color:#fff0a8;border-bottom-color:#a65c00;border-radius:10px;}\nQLabel#plaque {background:transparent;border:none;color:#ffdc77;font-family:"Segoe Script";font-size:17px;font-weight:bold;}\nQPushButton,QPushButton#nav,QPushButton[accent="violet"],QPushButton#primary,QPushButton#generate {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffd0e9,stop:.12 #ff59b7,stop:.35 #e00078,stop:.51 #780039,stop:.82 #b50060,stop:1 #ff66bc);border:2px solid #ffd35b;border-top-color:#fff2b0;border-bottom:3px solid #b77a09;border-radius:7px;color:#fff5d9;font-weight:800;padding:6px;}\nQPushButton:hover,QPushButton#nav:hover,QPushButton#nav:checked {background:#f9008a;border:2px solid #fff8d0;}\nQPushButton:disabled,QPushButton#generate:disabled {background:#492237;color:#bfa5b5;border:1px solid #9a7050;}\nQPushButton#generate {font-size:23px;font-style:italic;min-height:46px;}\nQComboBox,QSpinBox,QLineEdit,QPlainTextEdit,QTextEdit,QListWidget {background:#260317;border:1px solid #ffce60;color:#fff5fb;selection-background-color:#c00068;}\nQTabBar::tab {background:#830047;border:1px solid #ffd35b;color:#fff1d0;}\nQTabBar::tab:selected {background:#e00078;}\nQSlider::sub-page:horizontal {background:#ff1593;}\nQGraphicsView {background:#160c13;border:2px solid #ffce60;}\nQProgressBar {background:#17030d;border:2px solid #ffce60;color:white;text-align:center;border-radius:7px;}\nQProgressBar::chunk {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffd3eb,stop:.45 #ff1493,stop:1 #a00050);}\n'.replace("@ASSET@", (Path(__file__).parent / "graphics").as_posix())
