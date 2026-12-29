"""Edge-guided foreground editing, without calling ComfyUI."""
from pathlib import Path
from dataclasses import replace
import queue
import tempfile
from PIL import Image, ImageOps
from PySide6.QtCore import Qt, QTimer, QRect, QPointF
from PySide6.QtGui import QPainter, QPen, QColor, QPainterPath
from PySide6.QtWidgets import (QDialog, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QSpinBox, QCheckBox, QProgressBar,
    QMessageBox)
from ..ui import pix, Preview
from . import mask25 as m


class Canvas(QWidget):
    def __init__(self,editor):
        super().__init__()
        self.editor=editor
        self.pm=None;self.down=False;self.last=None
        self.setMinimumSize(290,300)
        self.setMouseTracking(True)
        self.cursor_pos=None

    def set_photo(self,image):
        self.pm=pix(image);self.update()

    def bounds(self):
        if not self.pm:return QRect()
        s=self.pm.size().scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
        return QRect((self.width()-s.width())//2,(self.height()-s.height())//2,s.width(),s.height())

    def coord(self,event):
        r=self.bounds();p=event.position();w,h=self.editor.photo.size
        return (max(0,min(w-1,round((p.x()-r.x())*w/max(1,r.width())))),
                max(0,min(h-1,round((p.y()-r.y())*h/max(1,r.height())))))

    def paintEvent(self,event):
        if self.pm is None:return
        p=QPainter(self);r=self.bounds()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(r,self.pm)
        w,h=self.editor.photo.size
        def pxy(q):return QPointF(r.x()+q[0]*r.width()/w,r.y()+q[1]*r.height()/h)
        if self.editor.trace:
            path=QPainterPath(pxy(self.editor.trace[0]))
            for q in self.editor.trace[1:]:path.lineTo(pxy(q))
            if not self.down and not self.editor.smart_tool():path.closeSubpath()
            pen=QPen(QColor(247,48,145,92),2*(self.editor.brush_size.value() if self.editor.smart_tool() else self.editor.band.value())*r.width()/w)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap);pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen);p.drawPath(path)
            p.setPen(QPen(QColor("#ff329b"),1.5));p.drawPath(path)
        if self.editor.snapped:
            path=QPainterPath(pxy(self.editor.snapped[0]))
            for q in self.editor.snapped[1:]:path.lineTo(pxy(q))
            path.closeSubpath()
            p.setPen(QPen(QColor("#ffeb40"),2.5));p.drawPath(path)
        if self.cursor_pos and self.bounds().contains(self.cursor_pos.toPoint()):
            radius=(self.editor.band.value() if self.editor.tool.currentData()=="edge" else self.editor.brush_size.value())*r.width()/w
            p.setPen(QPen(QColor("#ff329b"),1.4));p.drawEllipse(self.cursor_pos,radius,radius)
        p.end()

    def mousePressEvent(self,event):
        if self.editor.work or event.button()!=Qt.MouseButton.LeftButton or not self.bounds().contains(event.position().toPoint()):return
        self.down=True;self.last=self.coord(event)
        self.editor.stroke_start(self.last)
        self.update()

    def mouseMoveEvent(self,event):
        self.cursor_pos=event.position()
        if self.down:
            point=self.coord(event)
            self.editor.stroke(self.last,point);self.last=point
        self.update()

    def mouseReleaseEvent(self,event):
        if self.down:
            self.down=False
            point=self.coord(event)
            self.editor.stroke(self.last,point)
            self.editor.stroke_end()
            self.update()

    def leaveEvent(self,event):
        self.cursor_pos=None;self.update()


class Editor(QDialog):
    def __init__(self,host,root,source,existing=None,auto=None):
        super().__init__(host)
        self.setWindowTitle("Icon Gold 27.0 · Edge finder & background")
        self.source=source.convert("RGB").copy()
        self.root=root
        self.photo=m.work_photo(self.source)
        self.fields=m.edge_field(self.photo)
        self.edge_map=m.edge_view(self.fields)
        self.mask=Image.new("L",self.photo.size,255)
        self.history=[];self.trace=[];self.snapped=[];self.work=None;self.cancelling=False
        self.selected=None
        if existing is not None:self.mask=existing.image(self.source).resize(self.photo.size,Image.Resampling.BILINEAR)
        elif auto is not None:self.mask=auto.convert("L").resize(self.photo.size,Image.Resampling.BILINEAR)
        self.start_mask=self.mask.copy()
        layout=QVBoxLayout(self)
        note=QLabel("Loosely highlight the subject's boundary in one loop. The edge finder searches the pink band and proposes a yellow outline. Apply it when the boundary looks right.")
        note.setWordWrap(True);layout.addWidget(note)
        row=QHBoxLayout();layout.addLayout(row)
        self.tool=QComboBox()
        for label,key in (("Find edge · rough outline","edge"),("Erase brush","erase"),("Restore brush","restore"),("Smart erase · color","smart_erase"),("Smart restore · color","smart_restore")):self.tool.addItem(label,key)
        row.addWidget(self.tool,1)
        self.band=QSpinBox();self.band.setRange(4,90);self.band.setValue(max(12,round(max(self.photo.size)*.027)));self.band.setSuffix(" px")
        self.band.setToolTip("Half-width of the highlighted search band. Increase if the rough stroke is further from the real edge.")
        row.addWidget(QLabel("Edge search"));row.addWidget(self.band)
        self.sensitivity=QSpinBox();self.sensitivity.setRange(0,100);self.sensitivity.setValue(70);self.sensitivity.setSuffix("%")
        self.sensitivity.setToolTip("Edge attraction. Lower keeps the rough stroke closer; higher follows stronger detected boundaries.")
        row.addWidget(QLabel("Snap strength"));row.addWidget(self.sensitivity)
        self.brush_size=QSpinBox();self.brush_size.setRange(1,120);self.brush_size.setValue(18);self.brush_size.setSuffix(" px")
        self.brush_size.setToolTip("Brush radius on the editing canvas.");row.addWidget(QLabel("Brush"));row.addWidget(self.brush_size)
        row=QHBoxLayout();layout.addLayout(row)
        self.tolerance=QSpinBox();self.tolerance.setRange(4,90);self.tolerance.setValue(28)
        self.tolerance.setToolTip("Smart brush color tolerance. Lower protects similar-looking fur; higher grows into more varied color. Paint on the unwanted scrap, not the dog.")
        row.addWidget(QLabel("Color tolerance"));row.addWidget(self.tolerance)
        self.zoom26=QComboBox()
        for label,value in (("Fit",0),("100%",100),("150%",150),("200%",200)):
            self.zoom26.addItem(label,value)
        self.zoom26.setToolTip("Zoom the editing canvas and scroll to inspect ears, hair, paws and small holes.")
        row.addWidget(QLabel("Zoom"));row.addWidget(self.zoom26);row.addStretch()
        row=QHBoxLayout();layout.addLayout(row)
        self.auto=QPushButton("Load automatic mask");self.auto.clicked.connect(self.auto_start);row.addWidget(self.auto)
        self.auto.setToolTip("Start from the existing local U2-Net model, then correct it. If missing, trace by hand instead.")
        self.all=QPushButton("Keep all");self.all.clicked.connect(lambda:self.reset_fill(255));row.addWidget(self.all)
        self.none=QPushButton("Clear all");self.none.clicked.connect(lambda:self.reset_fill(0));row.addWidget(self.none)
        self.undo=QPushButton("Undo");self.undo.clicked.connect(self.undo_mask);row.addWidget(self.undo)
        self.reset=QPushButton("Reset");self.reset.clicked.connect(self.reset_mask);row.addWidget(self.reset)
        self.edges=QCheckBox("Show detected edges");row.addWidget(self.edges)
        row=QHBoxLayout();layout.addLayout(row)
        self.canvas=Canvas(self);self.preview=Preview("Cutout preview")
        from .layout26 import scroll
        self.canvas_scroll26=scroll(self.canvas)
        self.canvas_scroll26.setMinimumSize(300,310)
        self.zoom26.currentIndexChanged.connect(self.zoom_canvas)
        for name,view in (("Original · draw along the edge",self.canvas_scroll26),("Foreground on white",self.preview)):
            col=QVBoxLayout();row.addLayout(col,1);col.addWidget(QLabel(name));col.addWidget(view,1)
        layout.setStretchFactor(row,1)
        row=QHBoxLayout();layout.addLayout(row)
        self.action=QComboBox()
        for label,key in (("Keep inside · replace mask","keep"),("Restore inside · add foreground","restore"),("Erase inside · remove region","erase")):
            self.action.addItem(label,key)
        row.addWidget(self.action,1)
        self.apply=QPushButton("Apply found outline");self.apply.clicked.connect(self.apply_trace);row.addWidget(self.apply)
        self.discard=QPushButton("Discard outline");self.discard.clicked.connect(self.clear_trace);row.addWidget(self.discard)
        self.status=QLabel("Start with an automatic mask or highlight a rough loop around the subject.")
        self.status.setWordWrap(True);layout.addWidget(self.status)
        self.progress=QProgressBar();self.progress.setRange(0,0);self.progress.hide();layout.addWidget(self.progress)
        actions=QHBoxLayout();layout.addLayout(actions)
        self.use=QPushButton("Use edited background mask");self.use.clicked.connect(self.keep);actions.addWidget(self.use)
        self.save26=QPushButton("Save cutout PNG…");self.save26.clicked.connect(self.save_cutout);actions.addWidget(self.save26)
        self.cancel=QPushButton("Cancel");self.cancel.clicked.connect(self.reject);actions.addWidget(self.cancel)
        self.tool.currentIndexChanged.connect(self.tool_changed)
        self.edges.toggled.connect(self.redraw)
        self.band.valueChanged.connect(self.resnap)
        self.sensitivity.valueChanged.connect(self.resnap)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll)
        self.redraw_timer=QTimer(self);self.redraw_timer.setSingleShot(True);self.redraw_timer.timeout.connect(self.live_redraw)
        self.redraw()
        screen=self.screen().availableGeometry()
        self.resize(min(1200,screen.width()-50),min(800,screen.height()-80))

    def zoom_canvas(self,*_):
        value=self.zoom26.currentData()
        if not value:
            self.canvas.setMinimumSize(290,300);self.canvas.setMaximumSize(16777215,16777215)
            self.canvas_scroll26.setWidgetResizable(True)
        else:
            self.canvas_scroll26.setWidgetResizable(False)
            self.canvas.setFixedSize(max(290,round(self.photo.width*value/100)),max(300,round(self.photo.height*value/100)))
        self.canvas.update()

    def save_cutout(self):
        from PySide6.QtWidgets import QFileDialog
        try:
            if self.work or self.trace:return
            mask=m.make_mask(self.source,self.mask)
            output,_,_=m.composite(self.source,mask,mask.sha)
            filename,_=QFileDialog.getSaveFileName(self,"Save cutout",str(Path.home()/"Cutout.png"),"PNG (*.png)")
            if filename:output.save(filename if filename.lower().endswith(".png") else filename+".png","PNG")
        except Exception as exc:QMessageBox.warning(self,"Save cutout",str(exc))

    def smart_tool(self):
        return self.tool.currentData() in ("smart_erase","smart_restore")

    def save_history(self):
        self.history=(self.history+[self.mask.copy()])[-18:]

    def controls(self):
        busy=self.work is not None
        for control in (self.tool,self.band,self.brush_size,self.sensitivity,self.tolerance,self.zoom26,self.auto,self.all,self.none,self.reset,self.edges,self.action):
            control.setEnabled(not busy)
        self.apply.setEnabled(not busy and bool(self.snapped))
        self.discard.setEnabled(not busy and bool(self.trace))
        self.undo.setEnabled(not busy and bool(self.history))
        self.use.setEnabled(not busy and bool(self.mask.getbbox()) and not self.trace)
        self.save26.setEnabled(self.use.isEnabled())

    def redraw(self,*_):
        removed=ImageOps.invert(self.mask).point(lambda x:round(x*.38))
        overlay=Image.composite(Image.new("RGB",self.photo.size,"#e83280"),self.photo,removed)
        if self.edges.isChecked():
            strength=self.edge_map.point(lambda x:round(x*.58))
            overlay=Image.composite(Image.new("RGB",self.photo.size,"#fff04b"),overlay,strength)
        self.canvas.set_photo(overlay)
        self.preview.set_image(Image.composite(self.photo,Image.new("RGB",self.photo.size,"white"),self.mask))
        self.controls()

    def clear_trace(self,*_):
        self.trace=[];self.snapped=[];self.redraw()

    def tool_changed(self,*_):
        self.clear_trace()
        if self.smart_tool():
            self.status.setText("Paint over an unwanted background scrap or missing foreground. Color-matched pixels grow only within the brush corridor. Undo to try another tolerance.");return
        self.status.setText("Trace a loose loop; the yellow line follows detected edges." if self.tool.currentData()=="edge" else "Paint to erase or restore foreground. The original photograph remains unchanged.")

    def stroke_start(self,p):
        if self.tool.currentData()=="edge" or self.smart_tool():
            self.trace=[p];self.snapped=[]
        else:
            self.trace=[];self.snapped=[];self.save_history()
            m.brush(self.mask,p,p,self.brush_size.value(),self.tool.currentData()=="restore")
            self.redraw()

    def stroke(self,a,b):
        if self.tool.currentData()=="edge" or self.smart_tool():
            if not self.trace or self.trace[-1]!=b:self.trace.append(b)
        else:
            m.brush(self.mask,a,b,self.brush_size.value(),self.tool.currentData()=="restore")
            if not self.redraw_timer.isActive():self.redraw_timer.start(35)

    def live_redraw(self):
        if self.isVisible():self.redraw()

    def stroke_end(self):
        if self.tool.currentData()=="edge":self.resnap()
        elif self.smart_tool():
            try:
                from .edge26 import smart_region
                changed=smart_region(self.photo,self.mask,self.trace,self.brush_size.value(),
                                     self.tool.currentData()=="smart_restore",self.tolerance.value())
                self.save_history();self.mask=changed
                self.status.setText("Color-guided correction applied inside the search corridor. Undo if it crossed the desired boundary.")
            except ValueError as exc:self.status.setText(str(exc))
            self.clear_trace()
        else:self.redraw()

    def resnap(self,*_):
        if not self.trace or self.canvas.down or self.smart_tool():return
        self.snapped=[]
        try:
            if len(self.trace)<3:raise ValueError("Highlight a loop around the subject.")
            self.status.setText("Finding edges inside your highlighted band…")
            self.snapped=m.snap_outline(self.trace,self.fields,self.band.value(),self.sensitivity.value()/100)
            gap=((self.trace[0][0]-self.trace[-1][0])**2+(self.trace[0][1]-self.trace[-1][1])**2)**.5
            self.status.setText(("The loop was closed automatically; check the closing edge. " if gap>2*self.band.value() else "")+
                                "Yellow = proposed boundary. Adjust the search width, redraw, or Apply found outline.")
        except ValueError as exc:self.status.setText(str(exc))
        self.redraw()

    def apply_trace(self):
        if not self.snapped:return
        self.save_history();self.mask=m.apply_outline(self.mask,self.snapped,self.action.currentData())
        self.clear_trace();self.status.setText("Outline applied. Trace another region or use the erase/restore brush.")

    def reset_fill(self,value):
        self.save_history();self.mask=Image.new("L",self.photo.size,value);self.clear_trace()

    def reset_mask(self):
        self.save_history();self.mask=self.start_mask.copy();self.clear_trace()

    def undo_mask(self):
        if self.history:self.mask=self.history.pop();self.clear_trace()

    def auto_start(self):
        if self.work:return
        from ...babies57.jobs import Work
        from .foreground import isolate
        source=self.source
        def job(emit,cancel):
            with tempfile.TemporaryDirectory(prefix="icon-mask25-") as d:
                path=Path(d)/"source.png";source.save(path)
                emit("Finding foreground with existing local U2-Net…")
                _,mask,_=isolate(path,source,self.root)
                if cancel():raise InterruptedError("Cancelled.")
                return mask
        self.work=Work(job);self.cancelling=False
        self.status.setText("Finding foreground on CPU…");self.progress.show();self.controls()
        self.work.start();self.timer.start(100)

    def poll(self):
        while self.work:
            try:event=self.work.events.get_nowait()
            except queue.Empty:return
            if event[0]=="progress":
                self.status.setText(str(event[1][0]));continue
            _,result,error=event;self.timer.stop();self.work.join();self.work=None
            self.progress.hide();self.cancel.setEnabled(True)
            if self.cancelling:
                super().reject();return
            if error:
                self.status.setText("Automatic mask unavailable. The manual tools still work: "+str(error).splitlines()[0])
            else:
                self.save_history();self.mask=result.convert("L").resize(self.photo.size,Image.Resampling.BILINEAR)
                self.trace=[];self.snapped=[]
                self.status.setText("Automatic mask loaded. Highlight the correct outline or restore/erase areas.")
            self.redraw()

    def keep(self):
        try:
            self.selected=m.make_mask(self.source,self.mask)
            self.accept()
        except ValueError as exc:QMessageBox.warning(self,"Edited mask",str(exc))

    def reject(self):
        if self.work:
            self.cancelling=True;self.work.cancel();self.cancel.setEnabled(False)
            self.status.setText("Waiting for local segmentation to finish cancelling…")
        else:super().reject()

    def closeEvent(self,event):
        if self.work:event.ignore();self.reject()
        else:super().closeEvent(event)


def sync(host,busy=False):
    if not hasattr(host,"mask_btn25"):return
    active=host.manual_mask25 is not None
    host.mask_btn25.setEnabled(not busy)
    host.mask_clear25.setEnabled(not busy and active)
    host.mask_state25.setText("Manual mask active" if active else "Automatic / original")
    if active:host.isolate.setEnabled(False)
    if hasattr(host,"summary27"):
        from .ui27 import sync as sync27
        sync27(host)


def configure(host,s):
    mask=getattr(host,"manual_mask25",None)
    if mask is None:return s
    return replace(s,remove_background=True,manual_mask_sha=mask.sha)


def attach(host,layout):
    host.manual_mask25=None
    host.mask_auto25=host.isolate.isChecked()
    row=QHBoxLayout()
    host.mask_btn25=QPushButton("Edit background · Find edges…")
    host.mask_btn25.setToolTip("Highlight a loose outline, find the real boundary, and review the cutout. Works for every subject. CPU only.")
    row.addWidget(host.mask_btn25,2)
    host.mask_state25=QLabel("Automatic / original");row.addWidget(host.mask_state25,1)
    host.mask_clear25=QPushButton("Use automatic / original")
    host.mask_clear25.setToolTip("Discard the edited mask and restore the existing Remove background setting.")
    row.addWidget(host.mask_clear25,1)
    layout.insertLayout(0,row)
    host.mask_btn25.clicked.connect(lambda:open_editor(host))
    def clear(*_):
        host.manual_mask25=None;host.crop_cache24=None
        host.studio._icon_mask26=None
        host.isolate.setChecked(host.mask_auto25)
        from .subjects18 import sync as sync_subject
        sync_subject(host,bool(host.work))
        host.isolate.setEnabled(not host.work)
        sync(host,bool(host.work))
        host.left.set_image(ImageOps.contain(host.source,(1000,1000)))
        host.status.setText("Edited mask removed. Automatic/original background setting restored.")
    host.mask_clear25.clicked.connect(clear)
    sync(host)


def open_editor(host):
    if host.work:return
    from .dialog import ROOT
    try:
        cache=getattr(host,"crop_cache24",None)
        from .crop24 import digest
        auto=cache.matte if cache and cache.key[0]==digest(host.source) else None
        editor=Editor(host,ROOT,host.source,host.manual_mask25,auto)
        from .layout26 import scroll_dialog
        scroll_dialog(editor)
        if editor.exec()==QDialog.DialogCode.Accepted:
            if host.manual_mask25 is None:host.mask_auto25=host.isolate.isChecked()
            host.manual_mask25=editor.selected
            host.studio._icon_mask26=editor.selected
            host.isolate.setChecked(True)
            host.crop_cache24=None
            sync(host)
            cutout,_,_=m.composite(host.source,host.manual_mask25,host.manual_mask25.sha)
            host.left.set_image(ImageOps.contain(cutout,(1000,1000)))
            host.status.setText("Edited foreground ready. Preview crop if needed, then Generate stencil.")
        editor.deleteLater()
    except Exception as exc:QMessageBox.warning(host,"Manual background editing",str(exc))
