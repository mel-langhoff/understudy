"""Qt editor, inheriting the current Understudy theme when launched in Studio."""
from pathlib import Path
import numpy as np
from PIL import Image
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QImage,QPixmap,QPen,QColor
from PySide6.QtWidgets import (QApplication,QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,QComboBox,
 QSpinBox,QDoubleSpinBox,QCheckBox,QFileDialog,QMessageBox,QGraphicsView,QGraphicsScene,QSplitter,QWidget,QScrollArea,
 QTabWidget,QTableWidget,QTableWidgetItem,QInputDialog)
from .core import Document,binary,stroke,component,scale_for
from .toolroom import Library,MATERIALS,analyze,COLORS
from .export import export,export_coupon

def read(path):
    with Image.open(path) as im:return im.copy()
def pix(im):
    im=im.convert("RGB");return QPixmap.fromImage(QImage(im.tobytes(),im.width,im.height,im.width*3,QImage.Format.Format_RGB888).copy())
def button(layout,name,fn):
    b=QPushButton(name);b.clicked.connect(fn);layout.addWidget(b);return b
def choose(parent,save,title,pattern,initial=""):
    fn=QFileDialog.getSaveFileName if save else QFileDialog.getOpenFileName
    return fn(parent,title,initial,pattern)[0]

class Canvas(QGraphicsView):
    def __init__(self,w):
        super().__init__();self.w=w;self.setScene(QGraphicsScene(self));self.item=self.scene().addPixmap(QPixmap());self.box=None;self.start=None;self.last=None;self.action=None
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QColor("#211828"))
    def display(self,im,fit=False):
        old=self.item.pixmap().size();self.item.setPixmap(pix(im));self.scene().setSceneRect(self.item.boundingRect())
        if fit or old!=self.item.pixmap().size():self.fit()
    def fit(self):
        if not self.item.pixmap().isNull():self.fitInView(self.item,Qt.AspectRatioMode.KeepAspectRatio)
    def wheelEvent(self,e):s=1.2 if e.angleDelta().y()>0 else 1/1.2;self.scale(s,s)
    def point(self,e):
        p=self.mapToScene(e.position().toPoint());return int(p.x()),int(p.y())
    def mousePressEvent(self,e):
        w=self.w;d=w.doc
        if w.action.currentText()=="Pan":
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag);super().mousePressEvent(e);return
        if d is None or e.button()!=Qt.MouseButton.LeftButton or w.view.currentText()!="Edit stencil":super().mousePressEvent(e);return
        p=self.point(e);x,y=p
        if not (0<=x<d.ink.shape[1] and 0<=y<d.ink.shape[0]):return
        self.action=w.action.currentText();self.start=self.last=p
        if self.action=="Rectangle selection":
            self.box=self.scene().addRect(QRectF(x,y,0,0),QPen(QColor("#ff45a4"),2));self.box.setZValue(3)
        elif self.action=="Select black island":
            d.selection=component(d.ink,x,y);w.refresh();self.start=None
        else:
            d.remember();self.paint(p,p)
    def paint(self,a,b):
        self.w.doc.brush(stroke(self.w.doc.ink.shape,[a,b],self.w.radius.value()),self.action,False)
        self.w.changed=True;self.w.refresh()
    def mouseMoveEvent(self,e):
        if self.start is None:super().mouseMoveEvent(e);return
        p=self.point(e)
        if self.action=="Rectangle selection":self.box.setRect(QRectF(QPointF(*self.start),QPointF(*p)).normalized())
        else:self.paint(self.last,p);self.last=p
    def mouseReleaseEvent(self,e):
        if self.start is not None and self.action=="Rectangle selection":
            self.w.doc.select_rect(self.start,self.point(e));self.scene().removeItem(self.box);self.box=None;self.w.refresh()
        self.start=None;self.action=None;super().mouseReleaseEvent(e);self.setDragMode(QGraphicsView.DragMode.NoDrag)

class Workshop(QDialog):
    def __init__(self,studio=None,calibration_path=None):
        super().__init__(studio);self.studio=studio;self.doc=None;self.changed=False;self.host_stencil=None
        self.lib=Library(calibration_path or Path.home()/".understudy"/"toolroom-calibration.json")
        self.setWindowTitle("Understudy · Icon Workshop & The Toolroom");self.resize(1250,850)
        layout=QVBoxLayout(self);top=QHBoxLayout();layout.addLayout(top)
        button(top,"Open stencil",self.open_image);button(top,"Open project",self.open_project);button(top,"Save project",self.save_project)
        button(top,"Export print & analysis",self.save_export);button(top,"Save stencil PNG",self.save_png)
        if studio:button(top,"Apply to Studio",self.apply_studio)
        split=QSplitter();layout.addWidget(split,1)
        center=QWidget();left=QVBoxLayout(center);split.addWidget(center)
        row=QHBoxLayout();left.addLayout(row);self.view=QComboBox();self.view.addItems(["Edit stencil","Original stencil","Changes","Glass preview","Toolroom map"]);row.addWidget(self.view);self.view.currentTextChanged.connect(lambda *_:self.refresh())
        button(row,"Fit",lambda:self.canvas.fit());self.canvas=Canvas(self);left.addWidget(self.canvas,1)
        self.tabs=QTabWidget();self.tabs.setMinimumWidth(350);split.addWidget(self.tabs);split.setSizes([850,400])
        def page(title):
            sc=QScrollArea();sc.setWidgetResizable(True);body=QWidget();box=QVBoxLayout(body);sc.setWidget(body);self.tabs.addTab(sc,title);return box
        edit=page("Icon Workshop");form=QFormLayout();edit.addLayout(form)
        self.action=QComboBox();self.action.addItems(["Ink","Erase","Protect","Unprotect","Rectangle selection","Select black island","Pan"]);form.addRow("Tool",self.action)
        self.radius=QSpinBox();self.radius.setRange(1,120);self.radius.setValue(5);form.addRow("Brush radius (px)",self.radius)
        row=QHBoxLayout();edit.addLayout(row);button(row,"Undo",lambda:self.history("undo"));button(row,"Redo",lambda:self.history("redo"));button(row,"Clear selection",self.clear_selection)
        self.op=QComboBox();self.op.addItems(["Thicken","Thin","Bridge gaps","Simplify specks","Restore baseline","Clear selected ink"]);form.addRow("Refinement",self.op)
        self.amount=QSpinBox();self.amount.setRange(1,20);self.amount.setValue(1);form.addRow("Radius (px)",self.amount)
        button(edit,"Apply refinement",self.refine)
        note=QLabel("Select a face, lettering or detail to restrict edits. Paint Protect to lock pixels. Protected pixels appear pink; selections have a blue tint. Original artwork is preserved.");note.setWordWrap(True);edit.addWidget(note)
        form2=QFormLayout();edit.addLayout(form2)
        self.width=QDoubleSpinBox();self.height=QDoubleSpinBox()
        for x,v in ((self.width,4),(self.height,6)):x.setRange(1,16);x.setDecimals(2);x.setValue(v);x.valueChanged.connect(self.settings)
        form2.addRow("Print width (in)",self.width);form2.addRow("Print height (in)",self.height)
        self.material=QComboBox();self.material.addItems(MATERIALS);form2.addRow("Material",self.material);self.material.currentTextChanged.connect(self.material_changed)
        self.mirror=QCheckBox("Mirror print");self.mirror.toggled.connect(self.settings);edit.addWidget(self.mirror);edit.addStretch()
        tool=page("The Toolroom")
        text=QLabel("Enter actual measured repeatable mark widths and smallest reliable clear gap in millimeters. Leave unknown values blank. Calibration is saved separately for each glass material.");text.setWordWrap(True);tool.addWidget(text)
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(["Burr","Min mm","Max mm","Gap mm","Notes"]);self.table.setMinimumHeight(290);tool.addWidget(self.table)
        button(tool,"Save measured calibration",self.save_calibration);button(tool,"Export calibration test sheet",self.save_coupon);button(tool,"Analyze current stencil",self.show_analysis)
        self.results=QLabel("No analysis yet.");self.results.setWordWrap(True);tool.addWidget(self.results);tool.addStretch()
        self.status=QLabel("Open a finished stencil. No AI generation is used here.");self.status.setWordWrap(True);layout.addWidget(self.status)
        self.load_calibration()
        if studio is not None:
            im=getattr(studio.project,"stencil",None)
            if isinstance(im,Image.Image):self.host_stencil=im.copy();self.set_doc(Document(im))
    def error(self,e):QMessageBox.warning(self,"Icon Workshop",str(e))
    def ensure(self):
        if self.doc is None:raise ValueError("Open or import an approved stencil first.")
        return self.doc
    def confirm(self):return not self.changed or QMessageBox.question(self,"Discard edits?","Unsaved workshop edits will be discarded.")==QMessageBox.StandardButton.Yes
    def set_doc(self,d):
        self.doc=d
        for w,v in ((self.width,d.width),(self.height,d.height)):
            w.blockSignals(True);w.setValue(v);w.blockSignals(False)
        self.material.blockSignals(True);self.material.setCurrentText(d.material);self.material.blockSignals(False)
        self.mirror.blockSignals(True);self.mirror.setChecked(d.mirror);self.mirror.blockSignals(False)
        self.load_calibration();self.changed=False;self.view.setCurrentText("Edit stencil");self.refresh(True)
    def open_image(self):
        if not self.confirm():return
        f=choose(self,False,"Open approved stencil","Images (*.png *.jpg *.jpeg *.webp *.tif *.bmp)")
        if f:
            try:
                im=read(f);threshold,ok=QInputDialog.getInt(self,"Binary stencil","Ink threshold (pixels darker than this become black)",160,1,255)
                if ok:self.set_doc(Document(im,threshold))
            except Exception as e:self.error(e)
    def open_project(self):
        if not self.confirm():return
        f=choose(self,False,"Open editable Icon project","Icon project (*.iconwork)")
        if f:
            try:self.set_doc(Document.load(f))
            except Exception as e:self.error(e)
    def save_project(self):
        try:
            d=self.ensure();f=choose(self,True,"Save project","Icon project (*.iconwork)","Artwork.iconwork")
            if f:d.save(f);self.changed=False;self.status.setText("Editable project saved.")
        except Exception as e:self.error(e)
    def save_png(self):
        try:
            d=self.ensure();f=choose(self,True,"Save working stencil","PNG (*.png)","Stencil.png")
            if f:binary(d.ink).save(f)
        except Exception as e:self.error(e)
    def save_export(self):
        try:
            d=self.ensure();f=choose(self,True,"Export print and Toolroom report","ZIP (*.zip)","Icon-Print.zip")
            if f:export(d,self.lib.rows(d.material),f);self.status.setText("Exported actual-size PDF, stencil, glass illustration and tool analysis.")
        except Exception as e:self.error(e)
    def settings(self,*_):
        if self.doc:
            self.doc.width=self.width.value();self.doc.height=self.height.value();self.doc.mirror=self.mirror.isChecked();self.changed=True;self.refresh()
    def material_changed(self,v):
        if self.doc:self.doc.material=v;self.changed=True
        self.load_calibration();self.refresh()
    def load_calibration(self):
        rows=self.lib.rows(self.material.currentText());self.table.setRowCount(len(rows))
        for i,r in enumerate(rows):
            for j,k in enumerate(("name","minimum","maximum","gap","notes")):
                item=QTableWidgetItem("" if r.get(k) is None else str(r[k]))
                if j==0:
                    item.setFlags(item.flags()&~Qt.ItemFlag.ItemIsEditable)
                    if r["minimum"] is not None:item.setForeground(QColor(*COLORS[i%len(COLORS)]))
                self.table.setItem(i,j,item)
        self.table.resizeColumnsToContents();self.results.setText("Calibration loaded for "+self.material.currentText()+".")
    def read_table(self):
        rows=[]
        for i in range(self.table.rowCount()):
            cells=[self.table.item(i,j).text().strip() for j in range(5)]
            rows.append(dict(name=cells[0],minimum=float(cells[1]) if cells[1] else None,maximum=float(cells[2]) if cells[2] else None,gap=float(cells[3]) if cells[3] else None,notes=cells[4]))
        return rows
    def save_calibration(self):
        try:self.lib.save(self.material.currentText(),self.read_table());self.results.setText("Measured calibration saved.");self.refresh()
        except Exception as e:self.error(e)
    def save_coupon(self):
        try:
            f=choose(self,True,"Export calibration guide","ZIP (*.zip)","Burr-calibration.zip")
            if f:export_coupon(f);self.results.setText("Calibration sheet exported. Check printed scale bar and measure your own marks.")
        except Exception as e:self.error(e)
    def show_analysis(self):
        try:self.ensure();self.view.setCurrentText("Toolroom map");self.refresh()
        except Exception as e:self.error(e)
    def history(self,op):
        if self.doc:getattr(self.doc,op)();self.changed=True;self.refresh()
    def clear_selection(self):
        if self.doc:self.doc.reset_selection();self.refresh()
    def refine(self):
        try:
            d=self.ensure()
            if d.selection is None and QMessageBox.question(self,"Whole stencil?","No selection is active. Apply to all unprotected pixels?")==QMessageBox.StandardButton.No:return
            d.apply(self.op.currentText(),self.amount.value());self.changed=True;self.refresh()
        except Exception as e:self.error(e)
    def refresh(self,fit=False):
        d=self.doc
        if d is None:return
        v=self.view.currentText()
        if v=="Original stencil":im=binary(d.baseline)
        elif v=="Glass preview":im=d.proof(d.material)
        elif v=="Toolroom map":
            im,s=analyze(d,self.lib.rows(d.material))
            msg=f"{s['measured_tools']} measured burrs · {s['mm_per_pixel']:.3f} mm per source pixel."
            if s["measured_tools"]:
                msg+=f" {s['unmatched_ink']:,} ink pixels outside measured ranges (red)."
                msg+="\n"+"\n".join(f"{r['name']}: {r['pixels']:,} px" for r in s["assignments"] if r["pixels"])
            else:msg+=" No measured ranges yet; no burr recommendations made."
            if s["tight_gap_pixels"] is not None:msg+=f"\n{s['tight_gap_pixels']:,} narrow gap pixels (amber)."
            msg+="\nWidths are axis-aligned estimates, not a cutting-path guarantee."
            self.results.setText(msg)
        else:
            a=np.asarray(binary(d.ink).convert("RGB")).copy()
            if v=="Changes":
                a[d.ink&~d.baseline]=[30,143,171];a[~d.ink&d.baseline]=[244,98,145]
            else:
                if d.selection is not None:a[d.selection]=(a[d.selection].astype(float)*.82+np.array([80,166,250])*.18).astype(np.uint8)
                a[d.protected]=(a[d.protected].astype(float)*.4+np.array([255,92,166])*.6).astype(np.uint8)
            im=Image.fromarray(a)
        self.canvas.display(im,fit)
        self.status.setText(f"{d.ink.shape[1]} × {d.ink.shape[0]} px · {np.count_nonzero(d.ink!=d.baseline):,} changed pixels · {int(d.protected.sum()):,} protected · {scale_for(d.ink.shape,d.width,d.height):.3f} mm/source pixel")
    def apply_studio(self):
        try:
            d=self.ensure();p=self.studio.project
            current=getattr(p,"stencil",None)
            same=self.host_stencil is not None and isinstance(current,Image.Image) and current.size==self.host_stencil.size and current.convert("RGBA").tobytes()==self.host_stencil.convert("RGBA").tobytes()
            if not same:raise ValueError("Studio's current stencil is absent or differs from when Workshop opened. Save PNG and import explicitly instead.")
            if QMessageBox.question(self,"Apply revisions?","Replace the current Studio stencil with this working version? The Workshop project remains separate.")!=QMessageBox.StandardButton.Yes:return
            p.change(binary(d.ink).convert("RGB"));self.studio.dirty=True;self.studio.reset_controls();self.studio.sync()
            self.host_stencil=p.stencil.copy();self.status.setText("Applied to Studio. Save your Studio project as usual.")
        except Exception as e:self.error(e)
    def reject(self):
        if self.confirm():super().reject()
    def closeEvent(self,e):
        if self.confirm():e.accept()
        else:e.ignore()
