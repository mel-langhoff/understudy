"""Beach Day presentation. No project, inference, or chat data is modified."""
import math
import time
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QPixmap,QPainterPath,QColor,QPen,QLinearGradient,QPainter
from PySide6.QtWidgets import QApplication
from pathlib import Path

BEACH_NAME="beach_day"
ASSETS=Path(__file__).resolve().parent/"atelier_assets"
BEACH_ACTS={
    "cheer":"Beach-ball bounce", "tea":"Sip lemonade", "tip":"Little wave",
    "shades":"Sunshine shades", "dance":"Beach-ball wiggle", "sleep":"Sunbathe",
    "camera":"Vacation snapshot", "inspect":"Inspect stencil", "hearts":"Seaside sparkles",
    "applause":"Beach party",
}
BEACH_AUTO=("cheer","tea","tip","shades","dance","sleep","hearts")
BEACH_SECRETS=("tea","cheer","shades","dance","hearts")
BEACH_PALETTE=dict(bg="#E5F4F0",panel="#FFF5DE",raised="#E0F2EC",text="#163F44",
    muted="#4B6667",accent="#076C6C",ink="#FFFFFF",hover="#095E60",border="#83B6AE",
    focus="#D86D42",field="#FFFEF7",field_text="#163F44",selected="#096A68",
    canvas="#DDE4E1",disabled="#788C8A",line="#AECDC5")

def is_beach():
    app=QApplication.instance()
    return bool(app is not None and app.property("understudyBeachDay"))

def set_beach(active):
    app=QApplication.instance()
    if app is not None:app.setProperty("understudyBeachDay",bool(active))

def palette_css():
    return """
    QFrame#header,QFrame[stageRole="toolbar"],QFrame[stageRole="footer"] {
        background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #BFE8E0,stop:1 #FFF0D0);
        border:1px solid #79ADA6;border-radius:7px;
    }
    QLabel#brand {color:#0A5C5F;font-family:"Georgia";font-size:21px;}
    QLabel#heading {background:transparent;color:#0A6667;}
    QFrame#atelierRail {background-color:#FFF5DE;border:1px solid #80B4AB;}
    QFrame#canvasCard {background:#F7FBF7;border:1px solid #75A59D;}
    QPushButton#primary {background:#0C7170;color:white;border:1px solid #0B6263;}
    QPushButton#primary:hover {background:#0A5B5D;color:white;}
    QPushButton#primary:disabled {background:#D6E9E2;color:#617D79;}
    QPushButton:pressed,QPushButton:checked,QToolButton:checked {background:#096A68;color:white;}
    QComboBox QAbstractItemView {selection-color:white;}
    QMenu::item:selected,QMenuBar::item:selected {background:#096A68;color:#FFFFFF;}
    QTabBar::tab:selected {color:#0A5C5F;border-bottom:2px solid #0A7A76;}
    QPlainTextEdit:focus,QLineEdit:focus,QComboBox:focus {border:2px solid #D86D42;}
    QProgressBar::chunk {background:#0B7774;}
    """

def gradient(rect,stops):
    g=QLinearGradient(rect.topLeft(),rect.bottomLeft())
    for at,c in stops:g.setColorAt(at,QColor(c))
    return g

def paint_stage(widget):
    """An unobtrusive sea-glass and sand frame around the actual canvas widgets."""
    p=QPainter(widget);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r=QRectF(widget.rect()).adjusted(2,2,-2,-2)
    if r.width()<20 or r.height()<20:p.end();return
    p.setPen(QPen(QColor("#80B4AB"),1))
    p.setBrush(gradient(r,[(0,"#BFE7DF"),(.58,"#EAF6F0"),(1,"#F4DCAF")]))
    p.drawRoundedRect(r,12,12)
    p.setPen(QPen(QColor("#FAFCF3"),1));p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r.adjusted(5,5,-5,-5),9,9)
    p.end()

def spark(p,x,y,sz,col):
    q=QPainterPath();q.moveTo(x,y-sz);q.lineTo(x+sz*.24,y-sz*.24);q.lineTo(x+sz,y)
    q.lineTo(x+sz*.24,y+sz*.24);q.lineTo(x,y+sz);q.lineTo(x-sz*.24,y+sz*.24)
    q.lineTo(x-sz,y);q.lineTo(x-sz*.24,y-sz*.24);q.closeSubpath()
    p.fillPath(q,QColor(col))

def paint_mascot(m):
    """Keep the bird and beach ball together, with small presentation-only gestures."""
    p=QPainter(m);p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
    w,h=m.width(),m.height()
    if min(w,h)<30:p.end();return
    pix=getattr(m,"_beach_pix",None)
    if pix is None or pix.isNull():
        p.end();return
    r=QRectF(4,4,w-8,h-8)
    p.setPen(QPen(QColor("#5FACA8"),1))
    p.setBrush(gradient(r,[(0,"#A8E5E3"),(.57,"#B4E7E6"),(.58,"#72C5C8"),(.79,"#9AD5CA"),(.8,"#FAE6BD"),(1,"#F3D9A9")]))
    p.drawRoundedRect(r,9,9)
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor("#FFF2AE"))
    p.drawEllipse(QPointF(w*.77,h*.18),h*.105,h*.105)
    p.setPen(QPen(QColor("#DBF9F1"),1.4))
    for i in range(3):
        y=h*(.59+i*.068)
        path=QPainterPath();path.moveTo(9,y)
        path.cubicTo(w*.35,y-8,w*.6,y+8,w-9,y)
        p.drawPath(path)
    now=time.monotonic();k=m.choreo.action if m.motion else "idle"
    t=m.choreo.progress(now);age=max(0.,now-m.choreo.start);e=math.sin(math.pi*t)
    # Keep the ball on the sand. Tiny seated rocking / squash imitates bounce.
    s=min((w-30)/pix.width(),(h-28)/pix.height())
    bw,bh=pix.width()*s,pix.height()*s;floor=h-12
    angle=0.;vertical=1.;lift=0.
    if m.motion:
        angle=1.2*math.sin(now*2.2)
        if k in ("cheer","dance","applause","hearts"):
            lift=7*abs(math.sin(age*8))*e;angle=4*math.sin(age*8)*e
            vertical=1-.02*e*math.sin(age*8)
        elif k in ("tip","bow","listen","nod","inspect","concern"):
            angle=(5 if k!="concern" else -5)*e
        elif k=="sleep":angle=4*e
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(84,97,58,36));p.drawEllipse(QPointF(w/2,floor),bw*.32,3)
    p.save();p.translate(w/2,floor-lift);p.rotate(angle);p.scale(1,vertical)
    b=QRectF(-bw/2,-bh,bw,bh)
    p.drawPixmap(b,pix,QRectF(pix.rect()));p.restore()
    m._bird_rect=QRectF(w/2-bw/2,floor-lift-bh,bw,bh)
    # The props are intentionally independent from the original illustrated sprite.
    u=max(.7,min(1.6,bh/175));x=w*.78;y=h*.51
    if m.motion and k=="tea":
        p.save();p.translate(x,y-17*e);p.rotate(8*math.sin(age*2))
        p.setPen(QPen(QColor("#3D8D87"),1.4*u));p.setBrush(QColor("#F4DA58"))
        path=QPainterPath();path.moveTo(-10*u,-17*u);path.lineTo(10*u,-17*u);path.lineTo(6*u,16*u);path.lineTo(-6*u,16*u);path.closeSubpath();p.drawPath(path)
        p.setPen(QPen(QColor("#E8737D"),2*u));p.drawLine(QPointF(4*u,-10*u),QPointF(7*u,-24*u));p.drawLine(QPointF(7*u,-24*u),QPointF(13*u,-26*u));p.restore()
    elif m.motion and k in ("cheer","shades","applause","hearts","tip","dance","camera"):
        for i,xx in enumerate((.14,.86,.9)):
            spark(p,xx*w,(.25+.16*i)*h,(3+3*abs(math.sin(age*7+i)))*u,"#FFF6B1" if i%2==0 else "#FFFFFF")
        if k=="camera" and .4<t<.65:spark(p,w*.65,h*.45,22*u*e,"#FFF")
    elif m.motion and k in ("work","listen","inspect","sleep","concern"):
        p.setPen(QColor("#0A6868"))
        if k=="sleep":p.drawText(QPointF(w*.76,h*.18),"z Z")
        elif k=="concern":p.drawText(QPointF(w*.8,h*.2),"?")
        else:
            p.setBrush(QColor("#0A6868"))
            for i in range(3):p.drawEllipse(QPointF(w*.1+i*6*u,h*.2+2*u*math.sin(age*5+i)),1.8*u,1.8*u)
    p.end()

def choose_theme(name):
    """Use the application's existing public theme setter and settings store."""
    from .appearance import apply_theme,settings
    app=QApplication.instance()
    if app is not None:apply_theme(app,name,settings())

def build_beach_splash(splash,preview=False):
    from PySide6.QtWidgets import QFrame,QLabel,QVBoxLayout,QProgressBar,QPushButton
    splash.setFixedSize(570,520)
    lay=QVBoxLayout(splash);lay.setContentsMargins(10,10,10,10)
    card=QFrame();card.setObjectName("atelierCard");lay.addWidget(card)
    box=QVBoxLayout(card);box.setContentsMargins(16,12,16,12)
    title=QLabel("Understudy");title.setObjectName("atelierTitle");title.setAlignment(Qt.AlignmentFlag.AlignCenter);box.addWidget(title)
    art=QLabel();art.setAlignment(Qt.AlignmentFlag.AlignCenter);art.setMinimumHeight(320)
    art.setPixmap(QPixmap(str(ASSETS/"alphonse_beach.png")).scaled(270,340,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation));box.addWidget(art,1)
    caption=QLabel("Beach day, darling! Let's make some waves.");caption.setAlignment(Qt.AlignmentFlag.AlignCenter);box.addWidget(caption)
    splash.grill=QProgressBar();splash.grill.setRange(0,100 if preview else 0)
    if preview:splash.grill.setValue(100)
    splash.grill.setTextVisible(False);box.addWidget(splash.grill)
    splash._atelier_skip=QPushButton("Close preview" if preview else "Open workspace")
    splash._atelier_skip.setEnabled(preview);box.addWidget(splash._atelier_skip,0,Qt.AlignmentFlag.AlignHCenter)
