"""Preview framing in a modal dialog. Analyze in the existing background worker."""
import queue
from dataclasses import replace
from PySide6.QtCore import Qt, QTimer, QRect
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import (QDialog, QWidget, QVBoxLayout, QHBoxLayout,
    QComboBox, QLabel, QPushButton, QProgressBar)
from PIL import ImageOps
from ..ui import pix, Preview
from .crop24 import MODES, default_mode, preview_analysis, analysis_key, compose, valid_box


def fill(combo, portrait, include_legacy=True):
    for label, key in MODES:
        if key in ("head", "close") and not portrait:
            continue
        if key == "legacy" and not include_legacy:
            continue
        combo.addItem(label, key)


class CropCanvas(QWidget):
    def __init__(self, photo, callback):
        super().__init__()
        self.size_px = photo.size
        self.pm = pix(ImageOps.contain(photo, (900,900)))
        self.callback = callback
        self.box = None
        self.origin = None
        self.editable = False
        self.setMinimumSize(240,240)

    def bounds(self):
        s = self.pm.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRect((self.width()-s.width())//2, (self.height()-s.height())//2,
                     s.width(), s.height())

    def at(self, event):
        r = self.bounds()
        p = event.position()
        return (max(0,min(self.size_px[0],round((p.x()-r.x())*self.size_px[0]/max(1,r.width())))),
                max(0,min(self.size_px[1],round((p.y()-r.y())*self.size_px[1]/max(1,r.height())))))

    def paintEvent(self, event):
        p = QPainter(self)
        r = self.bounds()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(r,self.pm)
        if self.box:
            w,h=self.size_px
            l,t,u,b=self.box
            rect=QRect(round(r.x()+l*r.width()/w),round(r.y()+t*r.height()/h),
                       round((u-l)*r.width()/w),round((b-t)*r.height()/h))
            p.setPen(QPen(QColor("#f32988"),3))
            p.drawRect(rect)
        p.end()

    def mousePressEvent(self,event):
        if self.editable and event.button()==Qt.MouseButton.LeftButton and self.bounds().contains(event.position().toPoint()):
            self.origin=self.at(event)

    def mouseMoveEvent(self,event):
        if self.origin is not None:
            self.drag(event)

    def drag(self,event):
        x,y=self.origin;u,v=self.at(event)
        self.box=(min(x,u),min(y,v),max(x,u),max(y,v))
        self.update()

    def mouseReleaseEvent(self,event):
        if self.origin is not None:
            self.drag(event)
            self.origin=None
            self.callback(self.box)


class CropDialog(QDialog):
    def __init__(self,host,root,settings,cache):
        super().__init__(host)
        self.settings=settings
        self.legacy_frame=host.frame.isChecked() and settings.subject18 not in ("Photo only","Landscape","Architecture") and (settings.portrait or settings.remove_background)
        self.root=root
        self.source=host.source.copy()
        self.analysis=None
        self.work=None
        self.selection=None
        self.manual=settings.crop_box
        self.setWindowTitle("Icon Gold 27.0 · Preview framing (CPU)")
        self.resize(930,600)
        layout=QVBoxLayout(self)
        row=QHBoxLayout();layout.addLayout(row)
        row.addWidget(QLabel("Framing"))
        self.mode=QComboBox();fill(self.mode,settings.portrait)
        self.mode.setCurrentIndex(max(0,self.mode.findData(settings.crop_mode)))
        row.addWidget(self.mode,1)
        self.mode.setToolTip("Choose automatic framing or Manual crop to draw on the original. No AI illustration is generated.")
        views=QHBoxLayout();layout.addLayout(views,1)
        for label,view in (("Original · crop outline",CropCanvas(self.source,self.draw)),
                           ("Prepared composition",Preview("Waiting for analysis…"))):
            col=QVBoxLayout();views.addLayout(col,1)
            col.addWidget(QLabel(label));col.addWidget(view,1)
            if isinstance(view,CropCanvas):self.canvas=view
            else:self.result=view
        self.note=QLabel("Analyzing source on CPU…");self.note.setWordWrap(True);layout.addWidget(self.note)
        self.progress=QProgressBar();self.progress.setRange(0,0);layout.addWidget(self.progress)
        actions=QHBoxLayout();layout.addLayout(actions)
        self.use=QPushButton("Use this framing");self.use.setEnabled(False);self.use.clicked.connect(self.keep);actions.addWidget(self.use)
        self.stop=QPushButton("Cancel");self.stop.clicked.connect(self.reject);actions.addWidget(self.stop)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll)
        if cache is not None and cache.key==analysis_key(self.source,settings):
            self.analysis=cache;self.progress.hide();self.refresh()
        else:
            from ...babies57.jobs import Work
            source=self.source
            self.mode.setEnabled(False)
            manual=getattr(host,"manual_mask25",None) if settings.manual_mask_sha else None
            self.work=Work(lambda emit,cancel:preview_analysis(root,source,settings,lambda msg:emit(msg,0,0),cancel,manual))
            self.work.start();self.timer.start(100)

    def poll(self):
        while self.work:
            try:event=self.work.events.get_nowait()
            except queue.Empty:return
            if event[0]=="progress":
                self.note.setText(str(event[1][0]));continue
            _,data,error=event
            self.timer.stop();self.work.join();self.work=None
            self.progress.hide()
            if self.stop.text()=="Cancelling…":
                super().reject();return
            if error:
                self.note.setText("Crop preview unavailable: "+str(error).splitlines()[0])
                self.stop.setText("Close");return
            self.analysis=data
            self.mode.setEnabled(True);self.refresh()

    def draw(self,box):
        if valid_box(box,self.source.size):
            self.manual=box
        self.refresh()

    def selected_settings(self):
        mode=self.mode.currentData()
        return replace(self.settings,crop_mode=mode,
                       crop_box=self.manual if mode=="manual" else None,
                       auto_frame=self.legacy_frame if mode=="legacy" else False)

    def refresh(self,*_):
        if self.analysis is None:return
        s=self.selected_settings()
        self.canvas.editable=s.crop_mode=="manual"
        self.use.setEnabled(False)
        if s.crop_mode=="manual" and not valid_box(self.manual,self.source.size):
            self.note.setText("Drag a rectangle around the desired composition on the original.")
            self.canvas.box=None;self.canvas.update();return
        try:
            out,meta=compose(self.analysis,s)
            self.canvas.box=tuple(meta.get("crop_box",(0,0,*self.source.size)))
            self.canvas.update()
            self.result.set_image(ImageOps.contain(out,(1000,1000)))
            note=meta.get("reason","Classic framing from 23.1.")
            if meta.get("faces_outside_crop"):
                note+=" Warning: this crop cuts through or excludes detected faces."
            if s.portrait and not self.analysis.face_boxes:
                note+=" No face landmarks found. Check the crop manually."
            elif self.analysis.warning:
                note+=" Face map: "+self.analysis.warning
            if meta.get("small_face_count",0):
                note+=f" {meta['small_face_count']} face(s) may be too small for reliable detail. Try a closer crop or 768 px; review likeness after generation."
            if s.crop_mode=="manual":
                note+=" Drag again to adjust."
            self.note.setText(f"{note}  •  {out.width} × {out.height} px")
            self.use.setEnabled(True)
        except Exception as exc:
            self.note.setText(str(exc))

    def keep(self):
        self.selection=self.selected_settings()
        self.accept()

    def reject(self):
        if self.work:
            self.work.cancel();self.stop.setText("Cancelling…");self.stop.setEnabled(False)
        else:super().reject()

    def closeEvent(self,event):
        if self.work:
            event.ignore();self.reject()
        else:super().closeEvent(event)


def attach(host,layout):
    host.crop_cache24=None;host.crop_box24=None
    row=QHBoxLayout()
    row.addWidget(QLabel("Framing"))
    host.crop24=QComboBox();row.addWidget(host.crop24,1)
    host.crop24.setToolTip("Smart crop uses the original 25.0 face geometry or foreground mask. Trim white margins is optional for pre-cut photos. Original keeps the whole composition. Manual requires Preview crop.")
    host.crop_button24=QPushButton("Preview crop…");row.addWidget(host.crop_button24)
    host.crop_button24.setToolTip("Preview and adjust framing on CPU before starting ComfyUI.")
    layout.insertLayout(1,row)
    def changed(*_):
        # Subject changes must never retain an old manual selection or mask.
        group=host.subject18.currentData()
        host.crop_cache24=None;host.crop_box24=None
        host.crop24.clear();fill(host.crop24,group=="Portraits" or (not group and host.portrait.isChecked()))
        host.crop24.setCurrentIndex(max(0,host.crop24.findData(default_mode(group))))
        sync(host,bool(host.work))
    def mode_changed(*_):
        sync(host,bool(host.work))
        if host.crop24.currentData():
            photo=host.source
            if getattr(host,"manual_mask25",None) is not None:
                from .mask25 import composite
                photo,_,_=composite(host.source,host.manual_mask25,host.manual_mask25.sha)
            host.left.set_image(ImageOps.contain(photo,(1000,1000)))
            host.status.setText("Framing changed. Preview crop to verify before generating.")
    def invalidate(*_):
        host.crop_cache24=None
    host.subject18.currentIndexChanged.connect(changed)
    host.portrait.toggled.connect(lambda *_:changed() if not host.subject18.currentData() else None)
    host.isolate.toggled.connect(invalidate)
    host.isolate.toggled.connect(lambda *_:sync(host,bool(host.work)))
    host.crop24.currentIndexChanged.connect(mode_changed)
    host.crop_button24.clicked.connect(lambda:open_preview(host))
    changed()


def sync(host,busy):
    if not hasattr(host,"crop24"):return
    host.crop24.setEnabled(not busy)
    host.crop_button24.setEnabled(not busy)
    group=host.subject18.currentData()
    legacy=host.crop24.currentData()=="legacy"
    host.frame.setVisible(legacy and group not in ("Photo only","Landscape","Architecture"))
    if legacy:host.frame.setEnabled(not busy and (host.portrait.isChecked() or group=="Portraits" or host.isolate.isChecked()))


def configure(host,s):
    mode=host.crop24.currentData()
    return replace(s,crop_mode=mode,crop_box=host.crop_box24 if mode=="manual" else None,
                   auto_frame=s.auto_frame if mode=="legacy" else False)


def open_preview(host):
    if host.work:return
    from .dialog import ROOT
    from PySide6.QtWidgets import QMessageBox
    try:
        s=host.current_settings24()
        dialog=CropDialog(host,ROOT,s,host.crop_cache24)
        from .layout26 import scroll_dialog
        scroll_dialog(dialog)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            host.crop_cache24=dialog.analysis
            host.crop_box24=dialog.selection.crop_box
            host.crop24.setCurrentIndex(host.crop24.findData(dialog.selection.crop_mode))
            if dialog.selection.crop_mode=="legacy":
                host.frame.setChecked(dialog.selection.auto_frame)
            framed,meta=compose(dialog.analysis,dialog.selection)
            host.left.set_image(ImageOps.contain(framed,(1000,1000)))
            host.status.setText("Framing preview ready. Generate stencil when satisfied.")
        dialog.deleteLater()
    except Exception as exc:
        QMessageBox.warning(host,"Preview crop",str(exc))
