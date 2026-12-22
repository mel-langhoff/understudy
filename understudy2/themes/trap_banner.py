from pathlib import Path
from PySide6.QtWidgets import QWidget,QSizePolicy
from PySide6.QtGui import QPainter,QPixmap
from PySide6.QtCore import QRectF
class TrapBanner(QWidget):
    def __init__(self):
        super().__init__(); self.art=QPixmap(str(Path(__file__).parent/'graphics'/'trap_banner.png')); self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed); self.setMinimumHeight(100);self.setMaximumHeight(240)
    def resizeEvent(self,event):
        self.setFixedHeight(max(100,min(240,round(self.width()*245/1536))));super().resizeEvent(event)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform);p.drawPixmap(QRectF(self.rect()),self.art,QRectF(self.art.rect()));p.end()
