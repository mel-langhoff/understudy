"""Qt stencil-first workspace. Existing Fourth Wall remains the physical stage."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageDraw
from PySide6.QtCore import Qt,QThread,Signal,QPointF,QRectF
from PySide6.QtGui import QImage,QPixmap,QPainter,QPen,QColor
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,
    QComboBox,QSpinBox,QDoubleSpinBox,QCheckBox,QFileDialog,QMessageBox,QInputDialog,
    QGraphicsView,QGraphicsScene,QSplitter,QWidget,QListWidget,QProgressBar,QScrollArea)
from .stencil_layers import Plan,MODES,UNASSIGNED,COLORS,export,gray
from .cinematic_layers import CINEMATIC,OBJECTS,LOOKS,storyboard

def read(path):
    with Image.open(path) as im:return ImageOps.exif_transpose(im).convert("RGBA")
def pix(im):
    a=im.convert("RGB");return QPixmap.fromImage(QImage(a.tobytes(),a.width,a.height,a.width*3,QImage.Format.Format_RGB888).copy())

class Worker(QThread):
    progress=Signal(int,str);result=Signal(object);failure=Signal(str)
    def __init__(self,args):super().__init__();self.args=args
    def run(self):
        try:self.result.emit(Plan.separate(*self.args,report=self.progress.emit))
        except Exception as exc:self.failure.emit(str(exc))

class Canvas(QGraphicsView):
    def __init__(self,dialog):
        super().__init__();self.d=dialog;self.setScene(QGraphicsScene(self))
        self.item=self.scene().addPixmap(QPixmap());self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,False)
        self.start=None;self.last=None;self.gesture=None;self.rect=None
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QColor("#151d25"))
    def show_image(self,im,fit=False):
        old=self.item.pixmap().size();self.item.setPixmap(pix(im));self.scene().setSceneRect(self.item.boundingRect())
        if fit or old!=self.item.pixmap().size():self.fit()
    def fit(self):
        if not self.item.pixmap().isNull():self.fitInView(self.item,Qt.AspectRatioMode.KeepAspectRatio)
    def wheelEvent(self,e):self.scale(1.2 if e.angleDelta().y()>0 else 1/1.2,1.2 if e.angleDelta().y()>0 else 1/1.2)
    def point(self,e):
        pt=self.mapToScene(e.position().toPoint());return int(pt.x()),int(pt.y())
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.MiddleButton or self.d.tool.currentText()=="Pan":
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag);super().mousePressEvent(e);return
        p=self.d.plan
        if e.button()!=Qt.MouseButton.LeftButton or p is None or self.d.busy or self.d.view.currentText() in ("Original stencil","Reference photo","Layer storyboard"):
            super().mousePressEvent(e);return
        x,y=self.point(e);h,w=p.ink.shape
        if not 0<=x<w or not 0<=y<h:return
        self.start=self.last=(x,y);self.gesture=self.d.tool.currentText()
        if self.gesture=="Move connected region":
            label=p.groups[y,x]
            if label:p.assign(p.groups==label,self.d.target.currentIndex());self.d.changed=True;self.d.refresh()
            self.start=None
        elif self.gesture=="Rectangle assignment":
            self.rect=self.scene().addRect(QRectF(x,y,0,0),QPen(QColor("#ff73ad"),2))
            self.rect.setZValue(2)
        else:
            p.remember();self.d.changed=True;self.paint(self.last,self.last)
    def paint(self,a,b):
        p=self.d.plan;r=self.d.brush.value();m=Image.new("1",(p.ink.shape[1],p.ink.shape[0]));dr=ImageDraw.Draw(m)
        dr.line((a,b),fill=1,width=2*r+1)
        for x,y in (a,b):dr.ellipse((x-r,y-r,x+r,y+r),fill=1)
        idx=UNASSIGNED if self.gesture=="Unassign brush" else self.d.target.currentIndex()
        p.assign(np.asarray(m),idx,remember=False);self.d.refresh()
    def mouseMoveEvent(self,e):
        if self.start is None:super().mouseMoveEvent(e);return
        pt=self.point(e)
        if self.gesture=="Rectangle assignment":
            self.rect.setRect(QRectF(QPointF(*self.start),QPointF(*pt)).normalized())
        elif self.gesture in ("Paint assignment","Unassign brush"):
            self.paint(self.last,pt);self.last=pt
    def mouseReleaseEvent(self,e):
        if self.start is not None:
            if self.gesture=="Rectangle assignment":
                x,y=self.point(e);a,b=self.start;p=self.d.plan;h,w=p.ink.shape
                x0,x1=sorted((a,x));y0,y1=sorted((b,y))
                m=np.zeros((h,w),bool);m[max(0,y0):min(h,y1+1),max(0,x0):min(w,x1+1)]=True
                p.assign(m,self.d.target.currentIndex());self.d.changed=True;self.scene().removeItem(self.rect);self.rect=None;self.d.refresh()
            self.start=None;self.gesture=None
        super().mouseReleaseEvent(e);self.setDragMode(QGraphicsView.DragMode.NoDrag)

class Workspace(QDialog):
    def __init__(self,studio,path=None,photo_path=None):
        super().__init__(studio);self.studio=studio;self.setWindowTitle("Fourth Wall · Separate stencil");self.resize(1240,820)
        self.setAcceptDrops(True);self.image=None;self.photo=None;self.plan=None;self.busy=False;self.worker=None;self.changed=False
        layout=QVBoxLayout(self);top=QHBoxLayout();layout.addLayout(top)
        self.controls=[]
        def btn(row,label,slot,lock=True):
            b=QPushButton(label);b.clicked.connect(slot);row.addWidget(b)
            if lock:self.controls.append(b)
            return b
        btn(top,"Open stencil",self.open_stencil);btn(top,"Add aligned photo",self.open_photo);btn(top,"Open layer project",self.open_plan);btn(top,"Save layer project",self.save_plan)
        self.file=QLabel("Choose an approved stencil");layout.addWidget(self.file)
        splitter=QSplitter();layout.addWidget(splitter,1)
        center=QWidget();left=QVBoxLayout(center);splitter.addWidget(center)
        viewrow=QHBoxLayout();left.addLayout(viewrow);self.view=QComboBox();self.view.addItems(["Colored layers","Combined proof","Selected layer","Original stencil","Reference photo","Layer storyboard"]);viewrow.addWidget(self.view);self.view.currentTextChanged.connect(lambda _:self.refresh());btn(viewrow,"Fit",lambda:self.canvas.fit(),False)
        self.canvas=Canvas(self);left.addWidget(self.canvas,1)
        sidebar=QWidget();side=QVBoxLayout(sidebar);scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(sidebar);scroll.setMinimumWidth(340);splitter.addWidget(scroll);splitter.setSizes([900,340])
        form=QFormLayout();side.addLayout(form)
        self.mode=QComboBox();self.mode.addItems(MODES);self.mode.setCurrentText(CINEMATIC);form.addRow("Method",self.mode)
        self.help=QLabel();self.help.setWordWrap(True);side.addWidget(self.help);self.mode.currentIndexChanged.connect(self.hint)
        self.count=QSpinBox();self.count.setRange(2,8);self.count.setValue(3);form.addRow("Layers",self.count)
        self.threshold=QSpinBox();self.threshold.setRange(1,255);self.threshold.setValue(160);form.addRow("Ink threshold",self.threshold)
        self.invert=QCheckBox("White marks on black (invert)");side.addWidget(self.invert)
        btn(side,"Separate into layers",self.separate)
        self.layers=QListWidget();self.layers.setMinimumHeight(110);side.addWidget(self.layers);self.layers.currentRowChanged.connect(self.select_layer)
        self.target=QComboBox();form2=QFormLayout();side.addLayout(form2);form2.addRow("Move ink to",self.target);self.target.currentIndexChanged.connect(lambda _:self.refresh())
        self.tool=QComboBox();self.tool.addItems(["Move connected region","Paint assignment","Rectangle assignment","Unassign brush","Pan"]);form2.addRow("Correction tool",self.tool)
        self.brush=QSpinBox();self.brush.setRange(1,150);self.brush.setValue(12);form2.addRow("Brush radius (px)",self.brush)
        row=QHBoxLayout();side.addLayout(row);btn(row,"Undo",lambda:self.edit("undo"));btn(row,"Redo",lambda:self.edit("redo"));btn(row,"Reverse depth",lambda:self.edit("reverse"))
        row=QHBoxLayout();side.addLayout(row);btn(row,"Rename layer",self.rename);btn(row,"Assign missing",self.restore)
        self.stats=QLabel();self.stats.setWordWrap(True);side.addWidget(self.stats)
        form3=QFormLayout();side.addLayout(form3)
        self.width=QDoubleSpinBox();self.height=QDoubleSpinBox()
        for widget,val in ((self.width,studio.scene.width),(self.height,studio.scene.height)):widget.setRange(1,16);widget.setDecimals(2);widget.setValue(val)
        form3.addRow("Width (in)",self.width);form3.addRow("Height (in)",self.height)
        self.look=QComboBox();self.look.addItems(["Keep stage settings",*LOOKS]);self.look.setCurrentText("Sapphire");form3.addRow("Stage lighting",self.look)
        self.mirror=QCheckBox("Mirror every print layer");side.addWidget(self.mirror)
        btn(side,"Export registered print ZIP",self.export)
        side.addStretch()
        bottom=QHBoxLayout();layout.addLayout(bottom);bottom.addStretch();apply_btn=btn(bottom,"Apply to Fourth Wall",self.apply);apply_btn.setObjectName("primary")
        self.progress=QProgressBar();self.progress.setRange(0,100);self.progress.hide();layout.addWidget(self.progress)
        self.status=QLabel("Open an image, then separate. The original artwork never changes.");self.status.setWordWrap(True);layout.addWidget(self.status)
        self.hint();self.refresh()
        if path:
            try:self.set_source(read(path),Path(path).name)
            except Exception as e:self.error(e)
        if photo_path:
            try:self.photo=read(photo_path);self.file.setText(self.file.text()+" · reference loaded")
            except Exception as e:self.error(e)
    def hint(self,*_):
        self.help.setText(["Thin detail in front, broad ink fills behind.","Lower image positions nearer. A geometric guide, not measured depth.","Connected ink islands stay together; brush can split touching marks.","Uses existing local Depth Anything ONNX and an aligned photo.","Uses existing local SAM 2.1 + depth with an aligned photo. Slower.","Separate fine lines, supporting shapes and silhouettes. No photo or GPU needed.","Estimate objects and depth from the stencil itself using existing local models. Depth is approximate."][self.mode.currentIndex()])
    def error(self,e):QMessageBox.warning(self,"Fourth Wall",str(e));self.status.setText(str(e))
    def confirm(self):
        return not self.changed or QMessageBox.question(self,"Replace edits?","Discard unsaved layer corrections?")==QMessageBox.StandardButton.Yes
    def set_source(self,im,name):
        self.invert.setChecked(False);self.image=im;self.plan=None;self.photo=None;self.changed=False;self.layers.clear();self.target.clear();self.file.setText(name);self.refresh(True)
    def dragEnterEvent(self,e):
        if not self.busy and e.mimeData().hasUrls() and len(e.mimeData().urls())==1 and e.mimeData().urls()[0].isLocalFile():e.acceptProposedAction()
        else:e.ignore()
    def dropEvent(self,e):
        if self.busy or not self.confirm():return
        try:
            f=e.mimeData().urls()[0].toLocalFile();self.set_source(read(f),Path(f).name);e.acceptProposedAction()
        except Exception as exc:self.error(exc)
    def open_stencil(self):
        if not self.confirm():return
        f,_=QFileDialog.getOpenFileName(self,"Open stencil","","Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)")
        if f:
            try:self.set_source(read(f),Path(f).name)
            except Exception as e:self.error(e)
    def open_photo(self):
        f,_=QFileDialog.getOpenFileName(self,"Open aligned source photo","","Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)")
        if f:
            try:self.photo=read(f);self.status.setText("Reference loaded. It must match stencil framing; it is never regenerated.")
            except Exception as e:self.error(e)
    def set_busy(self,v):
        self.busy=v;self.progress.setVisible(v)
        for c in self.controls+[self.mode,self.count,self.threshold,self.tool,self.target,self.layers,self.width,self.height,self.invert,self.look]:c.setEnabled(not v)
    def separate(self):
        if self.image is None:return self.error("Open a stencil first.")
        if not self.confirm():return
        if self.mode.currentText() in ("Photo depth","Photo objects + depth") and self.photo is None:return self.error("Add an aligned original photo first.")
        self.set_busy(True);self.progress.setValue(0)
        source=ImageOps.invert(gray(self.image)) if self.invert.isChecked() else self.image.copy()
        self.worker=Worker((source,self.count.value(),self.mode.currentText(),self.threshold.value(),self.photo))
        self.worker.progress.connect(self.update_progress);self.worker.result.connect(self.done);self.worker.failure.connect(self.error)
        self.worker.finished.connect(lambda:self.set_busy(False));self.worker.start()
    def update_progress(self,n,s):self.progress.setValue(n);self.status.setText(s)
    def done(self,p):
        self.plan=p;self.changed=True;self.view.setCurrentText("Layer storyboard");self.rebuild();self.refresh(True);self.status.setText("Composition ready. Switch to Colored layers to move connected marks or paint corrections. Empty panes can be avoided by reducing the layer count.")
    def rebuild(self):
        if self.plan is None:return
        self.target.blockSignals(True);self.layers.blockSignals(True);self.target.clear();self.layers.clear()
        for i,name in enumerate(self.plan.names):
            self.target.addItem(name);self.layers.addItem(name)
            self.layers.item(i).setForeground(QColor(*map(int,COLORS[i])))
        self.target.setCurrentIndex(0);self.layers.setCurrentRow(0);self.target.blockSignals(False);self.layers.blockSignals(False)
    def select_layer(self,i):
        if i>=0:self.target.setCurrentIndex(i)
    def refresh(self,fit=False):
        p=self.plan
        if p is None:
            if self.image is not None:self.canvas.show_image(self.image,fit)
            self.stats.setText("No layers yet.");return
        k=min(len(p.names)-1,max(0,self.target.currentIndex()));v=self.view.currentText()
        im=storyboard(p) if v=="Layer storyboard" else p.color() if v=="Colored layers" else p.image() if v=="Combined proof" else p.image(k) if v=="Selected layer" else p.original() if v=="Original stencil" else p.photo if p.photo is not None else self.photo
        if im is None:im=p.original()
        self.canvas.show_image(im,fit)
        self.layers.blockSignals(True)
        for i,n in enumerate(p.stats()):
            item=self.layers.item(i)
            if item:item.setText(f"{i+1}. {p.names[i]} · {n:,} px")
        self.layers.setCurrentRow(k);self.layers.blockSignals(False)
        missing=int(p.missing().sum());self.stats.setText(f"{sum(p.stats()):,} assigned · {missing:,} missing · {sum(n==0 for n in p.stats())} empty layers")
    def edit(self,method):
        if self.plan:getattr(self.plan,method)();self.changed=True;self.rebuild();self.refresh()
    def restore(self):
        if self.plan:self.plan.assign(self.plan.missing(),self.target.currentIndex());self.changed=True;self.refresh()
    def rename(self):
        if self.plan:
            i=self.target.currentIndex();n,ok=QInputDialog.getText(self,"Rename layer","Name",text=self.plan.names[i])
            if ok and n.strip():self.plan.remember();self.plan.names[i]=n.strip()[:150];self.changed=True;self.rebuild();self.refresh()
    def save_plan(self):
        if not self.plan:return self.error("Separate the stencil first.")
        f,_=QFileDialog.getSaveFileName(self,"Save editable layer project","Stencil.fwplan","Fourth Wall plan (*.fwplan)")
        if f:
            try:self.plan.save(f,self.width.value(),self.height.value());self.changed=False;self.status.setText("Layer project saved.")
            except Exception as e:self.error(e)
    def open_plan(self):
        if not self.confirm():return
        f,_=QFileDialog.getOpenFileName(self,"Open layer project","","Fourth Wall plan (*.fwplan)")
        if f:
            try:
                p,w,h=Plan.load(f);self.invert.setChecked(False);self.image=p.original();self.photo=p.photo;self.plan=p;self.width.setValue(w);self.height.setValue(h);self.mode.setCurrentText(p.mode);self.count.setValue(len(p.names));self.threshold.setValue(p.threshold);self.rebuild();self.refresh(True);self.changed=False;self.file.setText(Path(f).name)
            except Exception as e:self.error(e)
    def export(self):
        if not self.plan:return self.error("Separate the stencil first.")
        f,_=QFileDialog.getSaveFileName(self,"Export print package","Fourth-Wall-Print.zip","ZIP (*.zip)")
        if f:
            try:export(self.plan,f,self.width.value(),self.height.value(),mirror=self.mirror.isChecked());self.status.setText("Exported native masks, 300 DPI print layers, PDF and registration guide. Print at 100%.")
            except Exception as e:self.error(e)
    def apply(self):
        if not self.plan:return self.error("Separate the stencil first.")
        if self.plan.missing().any():return self.error("Assign all missing red ink first.")
        if any(p.source is not None for p in self.studio.scene.panes) and QMessageBox.question(self,"Apply to stage?","Replace current stage panes with these registered layers? Stage Undo restores the previous composition. Save an editable layer project separately.")!=QMessageBox.StandardButton.Yes:return
        s=self.studio;s.remember();s.scene.width=self.width.value();s.scene.height=self.height.value();s.scene.panes=self.plan.panes();s.view.selected=0
        if self.look.currentText() in LOOKS:
            s.scene.material="Glass";s.scene.led=LOOKS[self.look.currentText()];s.scene.gap=.22;s.scene.brightness=90;s.scene.backdrop="Midnight"
        s.sync(True);s.front();s.view.yaw=24;s.view.pitch=12;s.view.update();s.footer.setText("Registered layers applied · Orbit, Explode, Solo and lighting are available.")
        self.changed=False;self.accept()
    def reject(self):
        if self.busy:return self.error("Separation is still running. Wait for the local model to finish.")
        if self.confirm():super().reject()
    def closeEvent(self,e):
        if self.busy:e.ignore();return
        if not self.confirm():e.ignore();return
        e.accept()
