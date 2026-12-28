"""Orthographic projection. The camera stays on the front half of the assembly."""
from math import sin, cos, radians
from PIL import Image, ImageFilter
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import (QPainter,QImage,QColor,QPen,QTransform,QPolygonF,
                           QLinearGradient, QRadialGradient, QFont)
from PySide6.QtWidgets import QWidget
from .model import WOOD, BACK, MATERIAL


def tint(hexcode, alpha):
    c = QColor(hexcode)
    c.setAlpha(max(0,min(255,int(alpha))))
    return c


def bitmap(mask, color):
    img = Image.new('RGBA',mask.size,color)
    img.putalpha(mask)
    return QImage(img.tobytes(),*mask.size,mask.width*4,QImage.Format.Format_RGBA8888).copy()


class View(QWidget):
    moved = Signal(float,float)
    camera = Signal()
    begin = Signal()
    imported = Signal(list)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumSize(300,320)
        self.setAcceptDrops(True)
        self.cache = {}
        self.scene = None
        self.last = None
        self.selected = 0
        self.solo = self.edit = self.spread = self.crisp = False
        self.home()

    def home(self):
        self.yaw,self.pitch,self.zoom = 26,11,1
        self.camera.emit()
        self.update()

    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self,e):
        self.imported.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def mousePressEvent(self,e):
        self.last = e.position()
        self.moving = self.edit or bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if self.moving:
            self.begin.emit()

    def mouseMoveEvent(self,e):
        if self.last is None:
            return
        delta = e.position()-self.last
        self.last=e.position()
        if self.moving:
            dx = delta.x()/(self.unit*self.c)
            dy = (delta.y()/self.unit-dx*self.s*self.b)/self.a
            self.moved.emit(dx,dy)
        else:
            self.yaw=max(-82,min(82,self.yaw+delta.x()*.35))
            self.pitch=max(0,min(55,self.pitch-delta.y()*.25))
            self.camera.emit()
            self.update()

    def mouseReleaseEvent(self,e):
        self.last=None

    def wheelEvent(self,e):
        self.zoom=max(.35,min(5,self.zoom*1.12**(e.angleDelta().y()/120)))
        self.camera.emit()
        self.update()

    def texture(self,i,p):
        d=self.scene
        key=(p.source,p.x,p.y,p.angle,p.scale,p.mirror,p.invert,p.threshold,d.width,d.height,d.led,self.crisp)
        old=self.cache.get(i)
        if old is None or old[0]!=key:
            mask=p.render(d.width,d.height,1800/max(d.width,d.height))
            if self.crisp:
                mask=mask.point(lambda v:255 if v>=128 else 0)
            else:
                mask=mask.resize((max(1,mask.width//2),max(1,mask.height//2)),Image.Resampling.LANCZOS)
            small=mask.resize((max(1,mask.width//3),max(1,mask.height//3)))
            halo=small.filter(ImageFilter.GaussianBlur(2))
            self.cache[i]=(key,bitmap(mask,'#f5ffff'),bitmap(halo,d.led),bitmap(mask,d.led))
        return self.cache[i][1:]

    def paintEvent(self,event):
        with QPainter(self) as q:
            self.draw(q)

    def draw(self,q):
        d=self.scene
        if not d:
            return
        q.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        W,H=self.width(),self.height()
        w,h=d.width,d.height
        n=len(d.panes)
        c,s=self.c,self.s=cos(radians(self.yaw)),sin(radians(self.yaw))
        a,b=self.a,self.b=cos(radians(self.pitch)),sin(radians(self.pitch))
        pitch=d.gap+d.thickness+(.32*w if self.spread else 0)
        depth=(n-1)*pitch+d.thickness
        bw,bd=w+.5,depth+.46
        unit=self.unit=self.zoom*min((W-52)/(bw*c+abs(s)*bd),(H-82)/((h+.48)*a+(bw*abs(s)+bd*c)*b))
        cx,cy=W/2,H/2-.20*unit*a
        def point(x,y,z):
            return QPointF(cx+unit*(x*c+z*s),cy+unit*(y*a+(s*x-c*z)*b))
        def polygon(vertices,brush,pen=Qt.PenStyle.NoPen):
            q.setBrush(brush)
            q.setPen(pen)
            q.drawPolygon(QPolygonF([point(*v) for v in vertices]))
        def rect(z,y1,y2,r):
            return [(-r,y1,z),(r,y1,z),(r,y2,z),(-r,y2,z)]
        bg=QRadialGradient(W*.5,H*.48,max(W,H)*.73)
        bg.setColorAt(0,QColor(BACK[d.backdrop]))
        bg.setColorAt(1,QColor('#05080f'))
        q.fillRect(self.rect(),bg)
        f=d.brightness/100
        glow=QRadialGradient(cx,cy+h*unit*a*.45,max(1,unit*w*.75))
        glow.setColorAt(0,tint(d.led,75*f))
        glow.setColorAt(1,tint(d.led,0))
        q.fillRect(self.rect(),glow)
        x,y,z=bw/2,h/2,bd/2
        side=x if s>=0 else -x
        wood=QColor(WOOD[d.wood])
        polygon([(-x,y,-z),(x,y,-z),(x,y,z),(-x,y,z)],wood.lighter(138))
        polygon([(side,y,-z),(side,y,z),(side,y+.45,z),(side,y+.45,-z)],wood.darker(147))
        polygon(rect(-z,y,y+.45,x),wood)
        for j in range(1,22):
            q.setPen(QPen(wood.darker(110+(j*37)%28),.7))
            q.drawLine(point(-x,y+j*.02,-z),point(x,y+j*.02+.009*sin(j),-z))
        q.setPen(QPen(wood.lighter(180),1))
        q.drawLine(point(-x,y,-z),point(x,y,-z))
        edge=MATERIAL[d.material]
        for i in reversed(range(n)):
            p=d.panes[i]
            if self.solo and i!=self.selected or not p.visible:
                continue
            zi=(i-(n-1)/2)*pitch
            t=d.thickness/2
            r=w/2
            xx=r if s>=0 else -r
            polygon([(-r,-y,zi-t),(r,-y,zi-t),(r,-y,zi+t),(-r,-y,zi+t)],tint(edge,52))
            polygon([(xx,-y,zi-t),(xx,y,zi-t),(xx,y,zi+t),(xx,-y,zi+t)],tint(edge,38))
            selected=i==self.selected
            pen=QPen(tint('#ffdb87' if selected else edge,210 if selected else 98),1.65 if selected else .85)
            glass=QLinearGradient(point(-r,-y,zi),point(r,y,zi))
            for stop,opacity in [(0,17),(.2,3),(.28,10),(.29,3),(.85,3),(1,16)]:
                glass.setColorAt(stop,tint(edge,opacity+(26 if d.material=='Frosted' else 0)))
            polygon(rect(zi-t,-y,y,r),glass,pen)
            if p.source is not None:
                white,halo,line=self.texture(i,p)
                corner=point(-r,-y,zi-t)
                q.save()
                q.setTransform(QTransform(unit*c,unit*s*b,0,unit*a,corner.x(),corner.y()))
                box=QRectF(0,0,w,h)
                layers=[(white,1.)] if self.crisp else [(halo,f),(white,.32+.58*f),(line,.56*f)]
                for im,opacity in layers:
                    q.setOpacity(opacity)
                    q.drawImage(box,im)
                q.restore()
            for k in (8,3,1):
                q.setPen(QPen(tint(d.led,220*f/k),k))
                q.drawLine(point(-r,y,zi),point(r,y,zi))
        q.setFont(QFont('Segoe UI',9))
        q.setPen(QColor('#aec1ca'))
        mode='SOLO' if self.solo else 'EXPLODED' if self.spread else 'ASSEMBLED'
        q.drawText(17,24,f'{mode}     /     {self.yaw:+.0f}°     /     {self.zoom:.0%}')
        q.drawText(17,H-15,'Drag to move artwork' if self.edit else 'Drag to orbit    ·    Shift + drag to move art    ·    Scroll to zoom')
