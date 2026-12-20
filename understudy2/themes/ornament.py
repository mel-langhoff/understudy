"""Gold fan marquee and stepped corners for the theatre theme."""
import math
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget, QFrame
from .art_deco import PALETTE as colors


class DecoPanel(QFrame):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        for x, y, dx, dy in [(0,0,1,1),(self.width()-1,0,-1,1),
                            (0,self.height()-1,1,-1),(self.width()-1,self.height()-1,-1,-1)]:
            p.save()
            p.translate(x,y)
            p.scale(dx,dy)
            p.setPen(QPen(QColor(colors.gold),1))
            p.drawPolyline(QPolygonF([QPointF(a,b) for a,b in
                [(1,36),(4,36),(4,11),(8,11),(8,8),(11,8),(11,4),(36,4),(36,1)]]))
            p.fillRect(3,3,4,4,QColor(colors.turquoise))
            p.restore()


class Marquee(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(34)
        self.phase = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start(90)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def tick(self):
        self.phase = (self.phase + 1) % 100
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor(colors.background))
        p.translate(self.width()/2,0)
        gold = QColor(colors.gold)
        for side in (-1,1):
            p.save()
            p.scale(side,1)
            p.setPen(QPen(gold,1))
            for j in (0,5):
                p.drawPolyline(QPolygonF([QPointF(x+j,y+j/2) for x,y in
                    [(6,29),(37,29),(37,24),(53,24),(53,8),(self.width()/2,8)]]))
            p.setPen(QPen(QColor(colors.emerald),2))
            p.drawLine(63,23,self.width()//2,23)
            for x in range(70,self.width()//2,18):
                light = .5 + .5*math.cos(x/88 - self.phase*math.tau/100)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255,211,101,int(20+40*light)))
                p.drawEllipse(QPointF(x,16),4,4)
                p.setBrush(gold.lighter(int(75+65*light)))
                p.drawEllipse(QPointF(x,16),1.8,1.8)
            p.restore()
        for i in range(-6,7):
            a=i*.2
            p.setPen(QPen(gold,1))
            p.setBrush(QColor(colors.sapphire if i%2 else colors.emerald))
            p.drawPolygon(QPolygonF([QPointF(0,30)]+[
                QPointF(36*math.sin(b),30-28*math.cos(b)) for b in (a-.1,a+.1)]))
        p.setBrush(QColor(colors.turquoise))
        p.drawPolygon(QPolygonF([QPointF(0,14),QPointF(5,24),QPointF(0,32),QPointF(-5,24)]))
