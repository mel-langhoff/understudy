"""A soft cottage palette. No project state, network, or inference integration."""
from PySide6.QtCore import QRectF,Qt,QPointF
from PySide6.QtGui import QPainter,QColor,QPen,QLinearGradient
from PySide6.QtWidgets import QApplication

COTTAGE_NAME="cottagecore"
COTTAGE_ACTS={
    "life_cottage_garden": "Water the flowers",
    "life_cottage_tea": "Cottage tea time",
    "life_cottage_knit": "Knit a lavender scarf",
    "life_cottage_bake": "Bake berry tarts",
    "life_cottage_bunny": "Feed the little bunny",
    "life_cottage_forage": "Gather woodland mushrooms",
}
COTTAGE_PALETTE=dict(bg="#F3F0E6",panel="#FCF8ED",raised="#E1E9D7",text="#314333",
    muted="#596B59",accent="#4A704D",ink="#FFFFFF",hover="#3E6546",border="#91A889",
    focus="#71894F",field="#FFFFF7",field_text="#314333",selected="#CFDEC3",
    canvas="#DBDFD6",disabled="#83907E",line="#AEC0A8")
COTTAGE_AUTO=tuple(COTTAGE_ACTS)
def is_cottage():
    app=QApplication.instance()
    return bool(app is not None and app.property("understudyCottagecore"))
def set_cottage(active):
    app=QApplication.instance()
    if app is not None:app.setProperty("understudyCottagecore",bool(active))

def cottage_css():
    return """
    QFrame#header,QFrame[stageRole="toolbar"],QFrame[stageRole="footer"] {
        background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #D4E2CD,stop:1 #FAF1D9);
        border:1px solid #91A889;border-radius:7px;
    }
    QLabel#brand {color:#426348;font-family:"Georgia";font-size:21px;}
    QLabel#heading {background:transparent;color:#44634A;}
    QLabel#atelierTitle {font-family:"Georgia";color:#426348;}
    QFrame#atelierRail {background-color:#F8F4E7;border:1px solid #91A889;}
    QFrame#canvasCard {background:#FBF9F0;border:1px solid #9AAB92;}
    QPushButton#primary {background:#4A704D;color:white;border:1px solid #436246;}
    QPushButton#primary:hover {background:#39593D;color:white;}
    QPushButton#primary:disabled {background:#E1E9D7;color:#70836D;border-color:#B9C7AF;}
    QComboBox QAbstractItemView {selection-color:#314333;}
    QPlainTextEdit:focus,QLineEdit:focus,QComboBox:focus {border:2px solid #71894F;}
    QProgressBar::chunk {background:#628B60;}
    """

def paint_cottage_stage(widget):
    p=QPainter(widget);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r=QRectF(widget.rect()).adjusted(2,2,-2,-2)
    if min(r.width(),r.height())<20:p.end();return
    g=QLinearGradient(r.topLeft(),r.bottomLeft())
    g.setColorAt(0,QColor("#D2DFC8"));g.setColorAt(.52,QColor("#F9F5E8"));g.setColorAt(1,QColor("#E4EAD9"))
    p.setPen(QPen(QColor("#91A889"),1));p.setBrush(g);p.drawRoundedRect(r,12,12)
    p.setPen(QPen(QColor("#FCFAF1"),1));p.setBrush(Qt.BrushStyle.NoBrush);p.drawRoundedRect(r.adjusted(5,5,-5,-5),9,9);p.end()
