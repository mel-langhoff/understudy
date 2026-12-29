"""Artwork panes and a cancellable modal worker dialog."""
import time
import queue
from PySide6.QtCore import Qt,QTimer,QRect,Signal
from PySide6.QtGui import QPixmap,QPainter,QColor,QPen
from PySide6.QtWidgets import QLabel,QSizePolicy,QDialog,QVBoxLayout,QPushButton,QProgressBar
from PIL.ImageQt import ImageQt
from .jobs import Work

class ImagePane(QLabel):
    selected=Signal(object)
    def __init__(self,text="",selectable=False):
        super().__init__(text);self.placeholder=text;self.selectable=selectable
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setObjectName("preview")
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.setMinimumSize(180,180)
        self.original=None;self.full=None;self.scaled=None;self.box=None;self.start=None;self.end=None
    def set_image(self,image):
        self.original=image.copy() if image is not None else None
        self.box=None;self.start=None;self.end=None
        self.full=QPixmap.fromImage(ImageQt(image.convert("RGB"))) if image is not None else None
        if self.full is None:
            self.scaled=None;self.clear();self.setText(self.placeholder)
        self.render()
    def render(self):
        if self.full is not None:
            self.scaled=self.full.scaled(self.contentsRect().size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
            self.setPixmap(self.scaled)
        self.update()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"full"):self.render()
    def image_rect(self):
        if self.scaled is None:return QRect()
        r=self.contentsRect()
        return QRect(r.x()+(r.width()-self.scaled.width())//2,r.y()+(r.height()-self.scaled.height())//2,self.scaled.width(),self.scaled.height())
    def mousePressEvent(self,event):
        r=self.image_rect()
        if self.selectable and self.original is not None and event.button()==Qt.MouseButton.LeftButton and r.contains(event.position().toPoint()):
            self.start=event.position().toPoint();self.end=self.start;self.box=None;self.update()
        else:super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self.start is not None:self.end=event.position().toPoint();self.update()
        else:super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        if self.start is None:return super().mouseReleaseEvent(event)
        r=self.image_rect();sel=QRect(self.start,event.position().toPoint()).normalized().intersected(r)
        self.start=None;self.end=None
        if sel.width()>3 and sel.height()>3 and r.width() and r.height():
            w,h=self.original.size
            x=int((sel.left()-r.left())*w/r.width());y=int((sel.top()-r.top())*h/r.height())
            X=min(w,round((sel.right()-r.left()+1)*w/r.width()));Y=min(h,round((sel.bottom()-r.top()+1)*h/r.height()))
            self.box=(x,y,X-x,Y-y) if X-x>=2 and Y-y>=2 else None
        else:self.box=None
        self.selected.emit(self.box);self.update()
    def clear_region(self):
        self.box=None;self.start=None;self.end=None;self.selected.emit(None);self.update()
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.start is not None and self.end is not None:q=QRect(self.start,self.end).normalized().intersected(self.image_rect())
        elif self.box is not None and self.original is not None:
            r=self.image_rect();x,y,w,h=self.box;W,H=self.original.size
            q=QRect(r.x()+round(x*r.width()/W),r.y()+round(y*r.height()/H),round(w*r.width()/W),round(h*r.height()/H))
        else:return
        p=QPainter(self);p.setPen(QPen(QColor("#ff429b"),2,Qt.PenStyle.DashLine));p.drawRect(q);p.end()

class Progress(QDialog):
    def __init__(self,parent,task,label="Creating artwork"):
        super().__init__(parent)
        self.setWindowTitle(label);self.setMinimumWidth(460)
        self.work=Work(task);self.finished=False;self.result=None;self.error=None
        col=QVBoxLayout(self)
        self.status=QLabel("Preparing local job…");self.status.setWordWrap(True);col.addWidget(self.status)
        self.clock=QLabel("0.0 s");col.addWidget(self.clock)
        self.bar=QProgressBar();self.bar.setRange(0,0);col.addWidget(self.bar)
        self.cancel_button=QPushButton("Cancel");self.cancel_button.clicked.connect(self.reject);col.addWidget(self.cancel_button)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll)
    def execute(self):
        self.work.start();self.timer.start(100);self.exec();self.work.join()
        return self.result,self.error
    def poll(self):
        self.clock.setText(f"Elapsed: {time.monotonic()-self.work.started:.1f} s")
        while True:
            try:item=self.work.events.get_nowait()
            except queue.Empty:return
            if item[0]=="terminal":
                self.result,self.error=item[1:];self.finished=True;self.timer.stop();self.accept();return
            args=item[1]
            if len(args)==3:
                msg,value,total=args
                if not self.work.flag.is_set():self.status.setText(str(msg))
                try:
                    self.bar.setRange(0,int(total) if total else 0)
                    if total:self.bar.setValue(int(value))
                except (ValueError,TypeError):self.bar.setRange(0,0)
    def reject(self):
        if self.finished:super().reject()
        else:
            self.work.cancel();self.cancel_button.setEnabled(False)
            self.status.setText("Cancellation requested. Waiting for the backend to stop safely.")
    def closeEvent(self,event):
        if self.finished:event.accept()
        else:self.reject();event.ignore()
