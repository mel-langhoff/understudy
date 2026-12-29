"""Beach Day presentation. No project, inference, or chat data is modified."""
import math
import json
from .atelier_life_art import life_pose
import time
from PySide6.QtCore import Qt,QRectF,QPointF,QSize,QTimer
from PySide6.QtGui import QPixmap,QPainterPath,QColor,QPen,QLinearGradient,QPainter
from PySide6.QtWidgets import QApplication,QWidget,QSizePolicy
from pathlib import Path

BEACH_NAME="beach_day"
ASSETS=Path(__file__).resolve().parent/"atelier_assets"
BEACH_ACTS={
    "wink":"Wink at you", "bounce":"Bounce on beach ball", "swim":"Go for a swim",
    "lemonade":"Sip lemonade", "sunhat":"Put on a sun hat", "umbrella":"Relax under beach umbrella",
    "shades":"Sunshine shades", "dance":"Beach-ball wiggle", "sleep":"Little sunbath",
    "camera":"Vacation snapshot", "inspect":"Inspect stencil", "hearts":"Seaside sparkles",
    "applause":"Beach party",
}
BEACH_ONLY=frozenset(("wink","bounce","swim","lemonade","sunhat","umbrella"))
BEACH_AUTO=("wink","bounce","lemonade","swim","sunhat","umbrella","dance","sleep","hearts")
BEACH_SECRETS=("wink","swim","lemonade","sunhat","umbrella")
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


def atlas(m):
    """One decoded illustration sheet per mascot; original artwork stays intact."""
    if not hasattr(m,"_resort_atlas"):
        pix=QPixmap(str(ASSETS/"alphonse_resort_poses.png"))
        regions={}
        try:
            for key,values in json.loads((ASSETS/"alphonse_resort_poses.json").read_text("utf8")).items():
                r=QRectF(*values)
                if r.isValid() and QRectF(pix.rect()).contains(r):regions[key]=r
        except (OSError,ValueError,TypeError):pass
        m._resort_atlas=pix,regions
    return m._resort_atlas

def fitted(src,box,bottom=False):
    f=min(box.width()/src.width(),box.height()/src.height())
    w,h=src.width()*f,src.height()*f
    return QRectF(box.center().x()-w/2,box.bottom()-h if bottom else box.center().y()-h/2,w,h)

def sprite(p,pix,src,dest,opacity=1.,angle=0.,stretch=1.,mirror=False):
    p.save();p.setOpacity(max(0.,min(1.,opacity)))
    p.translate(dest.center().x(),dest.bottom());p.rotate(angle)
    p.scale(-1. if mirror else 1.,stretch)
    p.drawPixmap(QRectF(-dest.width()/2,-dest.height(),dest.width(),dest.height()),pix,src)
    p.restore()

def beach_lids(p,dest,angle,stretch,opacity):
    p.save();p.setOpacity(opacity);p.translate(dest.center().x(),dest.bottom());p.rotate(angle);p.scale(1,stretch)
    p.translate(-dest.width()/2,-dest.height());p.scale(dest.width()/1017,dest.height()/1547)
    for points in (
        ((306,420),(292,347,348,305,409,309),(459,312,489,350,493,391),(419,389,359,410,306,420)),
        ((578,357),(558,300,572,251,621,240),(672,229,709,269,725,325),(681,325,619,346,578,357))
    ):
        q=QPainterPath();q.moveTo(*points[0])
        for curve in points[1:]:q.cubicTo(*curve)
        q.closeSubpath();p.fillPath(q,QColor("#48283F"))
    p.setPen(QPen(QColor("#AA76AD"),6));q=QPainterPath();q.moveTo(325,399);q.quadTo(388,364,472,380);p.drawPath(q)
    q=QPainterPath();q.moveTo(590,335);q.quadTo(644,301,704,314);p.drawPath(q);p.restore()

def beach_ball(p,x,y,r,opacity):
    """Empty ball left on the sand only while Alphonse is swimming."""
    p.save();p.setOpacity(opacity);p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(85,82,55,42));p.drawEllipse(QPointF(x,y+r),r*.82,r*.13)
    circle=QPainterPath();circle.addEllipse(QPointF(x,y),r,r);p.setClipPath(circle)
    p.fillPath(circle,QColor("#F5D87D"))
    for side,col in ((-1,"#F47872"),(1,"#39B9BE")):
        q=QPainterPath();q.moveTo(x,y-r);q.cubicTo(x+side*r*.27,y-r*.45,x+side*r*.40,y+r*.55,x,y+r)
        q.lineTo(x+side*r*1.35,y+r);q.lineTo(x+side*r*1.35,y-r);q.closeSubpath();p.fillPath(q,QColor(col))
    p.setBrush(QColor(255,255,255,155));p.drawEllipse(QRectF(x-r*.42,y-r*.65,r*.32,r*.15))
    p.restore()

def paint_mascot(m):
    p=QPainter(m);p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
    w,h=m.width(),m.height()
    if min(w,h)<30:p.end();return
    pix=getattr(m,"_beach_pix",None)
    if pix is None or pix.isNull():p.end();return
    sheet,regions=atlas(m)
    r=QRectF(4,4,w-8,h-8);clip=QPainterPath();clip.addRoundedRect(r,9,9)
    p.setClipPath(clip)
    p.fillPath(clip,gradient(r,[(0,"#ADE8E5"),(.40,"#D2F1E8"),(.41,"#69BAC4"),(.68,"#6AC8C2"),(.78,"#BCE8D7"),(.81,"#FBEAC6"),(1,"#F2D8AA")]))
    now=time.monotonic();k=m.choreo.action if m.motion else "idle"
    age=max(0.,now-m.choreo.start);t=m.choreo.progress(now);e=math.sin(math.pi*t)
    wave=now*1.25 if m.motion else 0.
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor("#FFF2AE"))
    p.drawEllipse(QPointF(w*.81,h*.16),h*.085,h*.085)
    for i in range(4):
        y=h*(.45+i*.099)+2.5*math.sin(wave+i)
        p.setPen(QPen(QColor(237,255,242,156 if i<3 else 225),1.2))
        path=QPainterPath();path.moveTo(5,y)
        path.cubicTo(w*.31,y-6,w*.65,y+5,w-5,y);p.drawPath(path)
    floor=h-12;lift=0.;angle=0.;vertical=1.
    if m.motion:
        angle=.7*math.sin(now*2.)
        if k in ("bounce","cheer","dance","applause","hearts"):
            pulse=abs(math.sin(age*7.8))
            lift=min(18,h*.075)*pulse*e;angle=4*math.sin(age*6.5)*e
            vertical=1-.045*(1-pulse)*e
        elif k in ("listen","nod","inspect","concern","lemonade"):angle=(-4 if k=="concern" else 2.5)*e
        elif k=="sleep":angle=3*e
        elif k.startswith("life_"):
            angle,vertical=life_pose(k,t,age)
            if k=="life_crab":lift=7*abs(math.sin(age*10))*e
    # Reserve breathing room so bounce, hat and umbrella never cover the chat.
    base=fitted(QRectF(pix.rect()),QRectF(12,12,w-24,h-42),True)
    base.translate(0,floor-base.bottom()-lift)
    if k=="life_crab":base.translate(min(28,w*.10)*math.sin(age*3.3)*e,0)
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(84,97,58,36))
    p.drawEllipse(QPointF(w/2,floor),base.width()*.31,3)
    if k=="swim" and "swim" in regions:
        a=max(0.,min(1.,t*8,(1-t)*8))
        if a<1:sprite(p,pix,QRectF(pix.rect()),base,1-a,angle)
        beach_ball(p,w*.5,h*.875,min(w*.155,h*.11),a)
        src=regions["swim"]
        u=max(0.,min(1.,(t-.12)/.76))
        cx=w*(.5-.30*math.sin(u*2*math.pi))
        cy=h*.60+2.4*math.sin(age*7)
        box=QRectF(cx-w*.24,cy-h*.25,w*.48,h*.30)
        dest=fitted(src,box,True)
        # Draw the wake in the middle-distance ocean. Use the foreground only when seated.
        p.save();p.setOpacity(a);p.setPen(QPen(QColor("#E2FFFA"),1.15));p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(3):
            rr=(i+1)*9+4*abs(math.sin(age*3+i))
            p.drawEllipse(QRectF(cx-rr,cy+5+i*3,rr*2,6))
        p.restore()
        sprite(p,sheet,src,dest,a,2.5*math.sin(age*5),1.,mirror=math.cos(u*2*math.pi)>0)
        m._bird_rect=dest if a>.5 else base
    else:
        pose={"wink":"wink","lemonade":"lemonade","sunhat":"shade","umbrella":"shade","sleep":"shade","shades":"wink"}.get(k)
        a=min(1.,t*9,(1-t)*9) if pose in regions else 0.
        if a<1:
            sprite(p,pix,QRectF(pix.rect()),base,1-a,angle,vertical)
            life=getattr(m,"_life",None)
            if m.motion and (k in ("sleep","life_nap") or (life and life.sleeping) or (k=="idle" and now%6.9>6.74)):
                beach_lids(p,base,angle,vertical,1-a)
        if a>0:
            src=regions[pose]
            # The shade pose includes the full umbrella. Size it against the rail, not the bird's head.
            box=QRectF(8,8,w-16,h-29) if pose=="shade" else QRectF(12,12,w-24,h-42)
            dest=fitted(src,box,True);dest.translate(0,floor-dest.bottom())
            sprite(p,sheet,src,dest,a,angle if pose!="shade" else (3.5*math.sin(age*3)*e if k=="sunhat" else .6*math.sin(age*1.5)*e))
            m._bird_rect=dest
        else:m._bird_rect=base
        if k in ("bounce","cheer","shades","applause","hearts","dance","camera","wink"):
            for i,xx in enumerate((.13,.86,.90)):
                spark(p,xx*w,(.24+.16*i)*h,2.5+2.4*abs(math.sin(age*7+i)),"#FFF4AB" if i%2==0 else "#FFFFFF")
            if k=="camera" and .4<t<.65:spark(p,w*.65,h*.45,20*e,"#FFFFFF")
        elif k in ("work","listen","inspect","sleep","concern"):
            p.setPen(QColor("#0A6868"));p.setBrush(QColor("#0A6868"))
            if k=="sleep":p.drawText(QPointF(w*.83,h*.14),"z Z")
            elif k=="concern":p.drawText(QPointF(w*.83,h*.18),"?")
            else:
                for i in range(3):p.drawEllipse(QPointF(w*.1+i*6,h*.19+2*math.sin(age*5+i)),1.5,1.5)
    p.setClipping(False);p.setPen(QPen(QColor("#5FACA8"),1));p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r,9,9);p.end()

def choose_theme(name):
    from .appearance import apply_theme,settings
    app=QApplication.instance()
    if app is not None:apply_theme(app,name,settings())

class LifeguardArt(QWidget):
    """The entrance illustration with a subtle sunshine animation."""
    def __init__(self,parent=None,motion=True):
        super().__init__(parent)
        self.pix=QPixmap(str(ASSETS/"alphonse_lifeguard.png"))
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.setAccessibleName("Alphonse on his lifeguard tower with his raven fan club")
        self.motion=motion;self.timer=QTimer(self);self.timer.setInterval(110);self.timer.timeout.connect(self.update)
    def sizeHint(self):return QSize(680,380)
    def minimumSizeHint(self):return QSize(120,80)
    def showEvent(self,event):
        super().showEvent(event)
        if self.motion:self.timer.start()
    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)
    def paintEvent(self,event):
        if self.pix.isNull():return
        p=QPainter(self);p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        d=fitted(QRectF(self.pix.rect()),QRectF(self.rect()))
        clip=QPainterPath();clip.addRoundedRect(d,9,9);p.setClipPath(clip)
        p.drawPixmap(d,self.pix,QRectF(self.pix.rect()))
        if self.motion:
            phase=time.monotonic()*2.1
            for i,(x,y) in enumerate(((.10,.56),(.88,.68),(.92,.51),(.15,.44))):
                p.setOpacity(.12+.55*abs(math.sin(phase+i*1.6)))
                spark(p,d.x()+d.width()*x,d.y()+d.height()*y,2+3*abs(math.sin(phase+i)),"#FFF7D3")
        p.end()

def build_beach_splash(splash,preview=False):
    from PySide6.QtWidgets import QFrame,QLabel,QVBoxLayout,QProgressBar,QPushButton
    from .atelier_pet import PetState
    screen=QApplication.primaryScreen();available=screen.availableGeometry() if screen else None
    width=min(782,max(340,available.width()-24)) if available else 782
    height=min(568,max(300,available.height()-36)) if available else 568
    splash.setFixedSize(width,height);splash._beach_entrance=True
    lay=QVBoxLayout(splash);lay.setContentsMargins(10,10,10,10)
    card=QFrame();card.setObjectName("atelierCard");lay.addWidget(card)
    box=QVBoxLayout(card);box.setContentsMargins(16,12,16,12)
    title=QLabel("Understudy");title.setObjectName("atelierTitle");title.setAlignment(Qt.AlignmentFlag.AlignCenter);box.addWidget(title)
    art=LifeguardArt(card,PetState().flag("motion"));box.addWidget(art,1);splash._beach_art=art
    caption=QLabel("Lifeguard Alphonse is on duty. His fan club is waiting!")
    caption.setAlignment(Qt.AlignmentFlag.AlignCenter);caption.setWordWrap(True);box.addWidget(caption)
    splash.grill=QProgressBar();splash.grill.setRange(0,100 if preview else 0)
    if preview:splash.grill.setValue(100)
    splash.grill.setTextVisible(False);box.addWidget(splash.grill)
    splash._atelier_skip=QPushButton("Close preview" if preview else "Open workspace")
    splash._atelier_skip.setEnabled(preview);box.addWidget(splash._atelier_skip,0,Qt.AlignmentFlag.AlignHCenter)
