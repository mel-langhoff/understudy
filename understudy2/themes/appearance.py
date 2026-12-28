"""Persistent theme selection, independent of document and image state."""
import math
from pathlib import Path
from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, QSettings
from PySide6.QtGui import (QAction, QActionGroup, QColor, QPainter, QPen, QPixmap,
                           QPolygonF, QLinearGradient, QRadialGradient, QPainterPath)
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QDialog, QVBoxLayout,
                               QLabel, QSlider, QProgressBar)
from . import art_deco, george_foreman
from .ornament import DecoPanel, Marquee

from .atelier_style import stylesheet
THEMES = {"art_deco": ("Art Deco", stylesheet("art_deco")),
          "george_foreman": ("Trap Barbie", stylesheet("george_foreman"))}

# BEACH DAY: preserve the existing theme picker and add one palette.
from .atelier_beach import set_beach as _beach_set_theme
THEMES["beach_day"] = ("Beach Day", stylesheet("beach_day"))

from .atelier_cottage import set_cottage as _cottage_set_theme
THEMES["cottagecore"] = ("Cottagecore", stylesheet("cottagecore"))
KEY = "appearance/theme"

def settings():
    return QSettings("Understudy", "Desktop")

def is_foreman():
    app = QApplication.instance()
    return bool(app and app.property("understudy_theme") == "george_foreman")

def apply_theme(app, name, store=None):
    _beach_set_theme(name == "beach_day")
    _cottage_set_theme(name == "cottagecore")
    if name not in THEMES:
        raise ValueError("Unknown Understudy theme: " + str(name))
    app.setProperty("understudy_theme", name)
    app.setStyleSheet(THEMES[name][1])
    for window in app.topLevelWidgets():
        refresh = getattr(window, "refresh_iced_layout", None)
        if refresh is not None:
            refresh()
    for widget in app.allWidgets():
        widget.update()
    if store is not None:
        store.setValue(KEY, name)
        store.sync()

def restore_theme(app, store=None):
    store = settings() if store is None else store
    saved = store.value(KEY, "art_deco")
    apply_theme(app, saved if saved in THEMES else "art_deco")
    return app.property("understudy_theme")

def gold_gradient(x, y, w, h):
    g = QLinearGradient(x,y,x+w,y+h)
    for pos, color in [(0,"#FFF8D5"),(.18,"#F3CE70"),(.38,"#956018"),(.56,"#FFF2AE"),(.8,"#C18B2D"),(1,"#6E450F")]:
        g.setColorAt(pos,QColor(color))
    return g

def sparkle(p, x, y, size, alpha=255):
    c = QColor(255,255,240,alpha)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c)
    p.drawPolygon(QPolygonF([QPointF(x+dx*size,y+dy*size) for dx,dy in
                    [(0,-1),(.17,-.17),(1,0),(.17,.17),(0,1),(-.17,.17),(-1,0),(-.17,-.17)]]))

class ThemedPanel(DecoPanel):
    def paintEvent(self,event):
        if not is_foreman():
            return super().paintEvent(event)
        QFrame.paintEvent(self,event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Metal bezel and luminous pink inner rim, with faceted gemstones at the corners.
        bounds=QRectF(self.rect()).adjusted(3,3,-3,-3)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for width,shade in [(7,QColor(255,24,177,28)),(4,QColor(255,55,179,68)),(1.2,QColor("#FF8EDB"))]:
            p.setPen(QPen(shade,width));p.drawRoundedRect(bounds,10,10)
        p.setPen(QPen(gold_gradient(0,0,0,self.height()),2.3))
        p.drawRoundedRect(bounds.adjusted(3,3,-3,-3),8,8)
        for x,y,sx,sy in [(14,14,1,1),(self.width()-14,14,-1,1),(14,self.height()-14,1,-1),(self.width()-14,self.height()-14,-1,-1)]:
            p.save();p.translate(x,y);p.scale(sx,sy)
            p.setPen(QPen(gold_gradient(-10,-10,30,30),3))
            p.drawArc(QRectF(-10,-10,34,34),0,90*16)
            p.drawLine(QPointF(0,8),QPointF(0,22));p.drawLine(QPointF(8,0),QPointF(22,0))
            gem(p,0,0,9)
            for gx,gy in [(10,2),(2,10)]:gem(p,gx,gy,3.8)
            sparkle(p,-2,-3,10,230);p.restore()

def gem(p,x,y,r):
    p.setPen(QPen(QColor("#FFD894"),1.8));p.setBrush(QColor("#E8F9FF"))
    p.drawEllipse(QPointF(x,y),r,r)
    shades=["#F7FFFF","#89B0DF","#FFFFFF","#5175A7","#F2EDFF","#91C1E7","#FAFFFF","#B0B9D9"]
    for k in range(8):
        a=math.tau*k/8; b=math.tau*(k+1)/8
        p.setPen(QPen(QColor("#F9FBFF"),.4));p.setBrush(QColor(shades[k]))
        p.drawPolygon(QPolygonF([QPointF(x,y),QPointF(x+math.cos(a)*r*.90,y+math.sin(a)*r*.90),QPointF(x+math.cos(b)*r*.90,y+math.sin(b)*r*.90)]))
    p.setBrush(QColor(245,255,255,120));p.drawPolygon(QPolygonF([QPointF(x+math.cos(math.tau*k/8)*r*.47,y+math.sin(math.tau*k/8)*r*.47) for k in range(8)]))

class ThemedMarquee(Marquee):
    def paintEvent(self,event):
        if not is_foreman():
            return super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor("#110610"))
        for x in range(-16,self.width()+40,76):
            a=QPainterPath(QPointF(x,17))
            a.cubicTo(QPointF(x+16,0),QPointF(x+52,34),QPointF(x+76,17))
            b=QPainterPath(QPointF(x,17))
            b.cubicTo(QPointF(x+16,34),QPointF(x+52,0),QPointF(x+76,17))
            p.setPen(QPen(gold_gradient(x,5,76,23),2.1));p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(a);p.drawPath(b)
            for j in range(4): gem(p,x+25+j*8,17+(-1)**j*2,3.7)
            phase=.5+.5*math.sin(x*.04-self.phase*.18)
            if phase>.72:sparkle(p,x+8,13,10,int(240*phase))
        for width,alpha in [(8,30),(5,70),(2,255)]:
            p.setPen(QPen(QColor(255,45,181,alpha),width));p.drawLine(0,32,self.width(),32)

class SpinnerEscalade(QWidget):
    """Photographic body with independently rotating, real-time chrome rotor overlays."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.car = QPixmap(str(Path(__file__).parent/"graphics"/"escalade.png"))
        self.angle = 0.
        self.setMinimumSize(260,140)
        self.timer = QTimer(self)
        self.timer.setInterval(32)
        self.timer.timeout.connect(self.tick)

    def showEvent(self,event):
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self,event):
        self.timer.stop()
        super().hideEvent(event)

    def tick(self):
        self.angle = (self.angle+7) % 360
        self.update()

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(),QColor("#290D20"))
        if self.car.isNull():
            return
        w = min(self.width()-24,(self.height()-14)*self.car.width()/self.car.height())
        h = w*self.car.height()/self.car.width()
        x,y = (self.width()-w)/2,(self.height()-h)/2
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(7,0,-1):
            p.setBrush(QColor(255,22,160,12+i*2))
            p.drawEllipse(QRectF(x+w*.10-i*2,y+h*.83-i*1.5,w*.8+i*4,h*.09+i*3))
        p.drawPixmap(QRectF(x,y,w,h),self.car,QRectF(self.car.rect()))
        # Wheel centres registered to the artwork; only these rotors move.
        for k,(cx,cy) in enumerate(((.216,.750),(.832,.750))):
            rx,ry = x+w*cx,y+h*cy
            r = w*.069
            p.save()
            p.translate(rx,ry)
            p.rotate(self.angle+k*28)
            chrome = QLinearGradient(-r,-r,r,r)
            for f,c in [(0,"#FFFFFF"),(.18,"#8296AA"),(.33,"#F7FCFF"),(.5,"#343D48"),(.65,"#D8E9F7"),(.85,"#FFFFFF"),(1,"#526373")]:
                chrome.setColorAt(f,QColor(c))
            p.setBrush(chrome)
            p.setPen(QPen(QColor("#202632"),max(.6,r*.035)))
            for i in range(8):
                p.save()
                p.rotate(i*45)
                p.drawPolygon(QPolygonF([QPointF(-r*.11,-r*.05),QPointF(-r*.21,-r*.69),QPointF(r*.02,-r*.95),QPointF(r*.18,-r*.74),QPointF(r*.10,-r*.11)]))
                p.restore()
            p.setBrush(chrome)
            p.drawEllipse(QPointF(0,0),r*.22,r*.22)
            p.restore()
            a = math.radians(self.angle+k*80)
            sparkle(p,rx+math.cos(a)*r*.94,ry+math.sin(a)*r*.94,r*.23)
        sparkle(p,x+w*.958,y+h*.52,w*.016,int(160+90*math.sin(self.angle*.03)))

class GrillProgress(QProgressBar):
    """Drop-in progress bar; setValue reports actual progress, never invents work."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setRange(0,100)
        self.setValue(0)
        self.setMinimumHeight(82)

    def paintEvent(self,event):
        if self.maximum() <= self.minimum():
            return super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor("#290D20"))
        frac = (self.value()-self.minimum())/(self.maximum()-self.minimum())
        width = min(48,(self.width()-30)/8)
        left = (self.width()-width*8)/2
        for i in range(8):
            x = left+i*width
            path = QPainterPath()
            path.moveTo(x+4,9)
            path.quadTo(x+width/2,3,x+width-4,9)
            path.lineTo(x+width-3,39)
            path.quadTo(x+width-5,52,x+width/2,54)
            path.quadTo(x+5,52,x+3,39)
            path.closeSubpath()
            p.setPen(QPen(QColor("#93602C"),1.2))
            p.setBrush(QColor("#3B142D"))
            p.drawPath(path)
            portion = max(0,min(1,frac*8-i))
            if portion:
                p.save()
                p.setClipRect(QRectF(x,0,width*portion,58))
                p.setBrush(gold_gradient(x,7,width,47))
                p.setPen(QPen(QColor("#FFF0BA"),1.5))
                p.drawPath(path)
                for u,v in [(0.3,20),(.7,20),(.5,33)]:
                    sparkle(p,x+width*u,v,4)
                p.restore()
        p.setPen(QColor("#FFE6A5"))
        p.drawText(QRectF(0,57,self.width(),23),Qt.AlignmentFlag.AlignCenter,
                   f"{round(frac*100)}%")

def loading_widgets(layout):
    car = SpinnerEscalade()
    car.setMinimumHeight(190)
    layout.addWidget(car)
    grill = GrillProgress()
    layout.addWidget(grill)
    return grill

def preview(parent):
    from .atelier_splash import preview_entrance
    return preview_entrance(parent)

def install_appearance(window):
    app = QApplication.instance()
    if app.property("understudy_theme") not in THEMES:
        restore_theme(app)
    menu = window.menuBar().addMenu("Appearance")
    group = QActionGroup(window)
    group.setExclusive(True)
    show_preview = QAction("Preview loading animation",window)
    def select(name):
        apply_theme(app,name,settings())
        show_preview.setEnabled(True)
    for name,(label,_) in THEMES.items():
        action = QAction(label,window,checkable=True)
        action.setChecked(app.property("understudy_theme")==name)
        group.addAction(action)
        menu.addAction(action)
        action.triggered.connect(lambda checked,n=name: select(n) if checked else None)
    menu.addSeparator()
    show_preview.setEnabled(True)
    show_preview.triggered.connect(lambda: preview(window))
    menu.addAction(show_preview)
    return group
