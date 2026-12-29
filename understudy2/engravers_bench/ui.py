"""The Engraver's Bench: local editing and physically scaled advisory overlays."""
from pathlib import Path
import math, traceback
import numpy as np
from PIL import Image
from PySide6.QtCore import Qt,QRectF,QTimer,QThread,Signal
from PySide6.QtGui import (QImage,QPixmap,QPen,QColor,QBrush,QPainter,QFont,QFontMetrics,
                            QKeySequence,QShortcut)
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QGridLayout,QLabel,
    QComboBox,QDoubleSpinBox,QSpinBox,QCheckBox,QPushButton,QScrollArea,QWidget,QSplitter,
    QGraphicsView,QGraphicsScene,QGraphicsRectItem,QMessageBox,QFileDialog,QInputDialog,
    QFontDialog,QProgressBar,QGroupBox)
from . import inventory, analysis, exports
from .geometry import PrintFit,parse_size,print_page,calibration_page
from .editing import EditSession
from .tool_ui import ToolChest,btn

def note(text):
    l=QLabel(text);l.setWordWrap(True);return l

def group(parent,title):
    w=QGroupBox(title);layout=QVBoxLayout(w);layout.setSpacing(5);parent.addWidget(w);return layout

def combo(items):
    w=QComboBox();w.addItems(items);return w

def decimal(minimum,maximum,value,step,unit,precision=2):
    w=QDoubleSpinBox();w.setDecimals(precision);w.setRange(minimum,maximum);w.setSingleStep(step)
    w.setSuffix(unit);w.setValue(value);return w

def pixmap(image):
    im=image.convert("RGB");buf=im.tobytes()
    q=QImage(buf,im.width,im.height,im.width*3,QImage.Format.Format_RGB888).copy()
    return QPixmap.fromImage(q)

class Surface(QGraphicsView):
    """Zoomable native-size canvas; rectangle selection or connected fill."""
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.setScene(QGraphicsScene(self))
        self.setMinimumSize(380,260);self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.Antialiasing);self.setMouseTracking(True)
        self.item=self.scene().addPixmap(QPixmap());self.item.setZValue(0)
        self.rects=[];self.anchor=None;self.drag_item=None;self._size=None
        self.setBackgroundBrush(QBrush(QColor("#25242a")))
    def set_image(self,image):
        prior=self._size;self._size=image.size
        self.item.setPixmap(pixmap(image))
        self.item.setTransformationMode(Qt.TransformationMode.FastTransformation)
        self.setSceneRect(QRectF(0,0,*image.size))
        if prior!=self._size:self.fit()
        self.redraw_selection()
        self.configure_tool()
    def fit(self):
        if self._size:self.fitInView(self.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
    def wheelEvent(self,e):
        f=1.2 if e.angleDelta().y()>0 else 1/1.2
        self.scale(f,f);e.accept()
    def redraw_selection(self):
        for item in self.rects:self.scene().removeItem(item)
        self.rects=[]
        if self.owner.mode.currentText()!="Working stencil":return
        def rect(box,color,dash):
            x,y,u,v=box
            stroke=QPen(QColor(color),2);stroke.setCosmetic(True)
            if dash:stroke.setStyle(Qt.PenStyle.DashLine)
            item=self.scene().addRect(QRectF(x,y,u-x,v-y),stroke)
            item.setZValue(2);self.rects.append(item)
        for r in self.owner.protected_boxes:rect(r,"#14bfa9",False)
        if self.owner.edit.selection:rect(self.owner.edit.selection,"#ea468f",True)
    def configure_tool(self):
        pan=self.owner.mode.currentText()!="Working stencil" or self.owner.tool.currentText()=="Pan / zoom"
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag if pan else QGraphicsView.DragMode.NoDrag)
        self.viewport().setCursor(Qt.CursorShape.OpenHandCursor if pan else Qt.CursorShape.CrossCursor)
    def point(self,e):
        p=self.mapToScene(e.position().toPoint());return int(math.floor(p.x())),int(math.floor(p.y()))
    def mousePressEvent(self,e):
        if self.owner.mode.currentText()!="Working stencil" or self.owner.tool.currentText()=="Pan / zoom":
            return super().mousePressEvent(e)
        if e.button()!=Qt.MouseButton.LeftButton:return super().mousePressEvent(e)
        x,y=self.point(e);w,h=self.owner.edit.source.size
        if not (0<=x<w and 0<=y<h):return
        tool=self.owner.tool.currentText()
        if tool=="Select rectangle":
            self.anchor=(x,y)
            pen=QPen(QColor("#ea468f"),2,Qt.PenStyle.DashLine);pen.setCosmetic(True)
            self.drag_item=self.scene().addRect(QRectF(x,y,1,1),pen);self.drag_item.setZValue(3)
        elif tool in ("Fill black","Fill white"):
            self.owner.do_fill(x,y,tool=="Fill black")
        e.accept()
    def mouseMoveEvent(self,e):
        if self.anchor is not None:
            x,y=self.anchor;u,v=self.point(e)
            if self.drag_item:self.drag_item.setRect(QRectF(x,y,u-x,v-y).normalized())
            e.accept();return
        super().mouseMoveEvent(e)
    def mouseReleaseEvent(self,e):
        if self.anchor is not None:
            x,y=self.anchor;u,v=self.point(e);self.anchor=None
            if self.drag_item:self.scene().removeItem(self.drag_item);self.drag_item=None
            self.owner.select_rectangle((min(x,u),min(y,v),max(x,u)+1,max(y,v)+1));e.accept();return
        super().mouseReleaseEvent(e)

class Analyzer(QThread):
    done=Signal(object)
    error=Signal(str)
    def __init__(self,black,fit,width,basis,polarity,parent):
        super().__init__(parent);self.black=black;self.fit=fit;self.width=width;self.basis=basis;self.polarity=polarity
    def run(self):
        try:self.done.emit(analysis.analyze(self.black,self.fit,self.width,self.basis,self.polarity))
        except Exception as e:self.error.emit(str(e))

class Bench(QDialog):
    def __init__(self,studio,rows):
        super().__init__(studio);self.studio=studio;self.rows=list(rows)
        self.setWindowTitle("Understudy · The Engraver's Bench");self.resize(1360,870)
        self.edit=EditSession(studio.preview);self.protected_boxes=[];self.result=None;self.worker=None
        self._loading=True;self._closed=False
        try:self.photo=studio.project.generation_photo()
        except AttributeError:self.photo=studio.project.photo
        try:w,h=parse_size(studio.sizebox.currentText())
        except (ValueError,AttributeError):w,h=4.,6.
        outer=QVBoxLayout(self);outer.setContentsMargins(12,10,12,10)
        header=QHBoxLayout();outer.addLayout(header)
        heading=QLabel("The Engraver's Bench");heading.setObjectName("heading");header.addWidget(heading)
        header.addStretch();header.addWidget(QLabel("View"))
        self.mode=combo(["Working stencil","Input stencil","Photograph","Burr fit","Engraving map","Material proof"]);header.addWidget(self.mode)
        self.tool=combo(["Pan / zoom","Select rectangle","Fill black","Fill white"]);header.addWidget(self.tool)
        self.fit_button=btn(header,"Fit",lambda:self.surface.fit())
        self.body=QSplitter(Qt.Orientation.Horizontal);outer.addWidget(self.body,1)
        canvas=QWidget();cl=QVBoxLayout(canvas);cl.setContentsMargins(0,0,6,0)
        self.image_label=note("Binary working copy · original stencil stays unchanged until Apply")
        cl.addWidget(self.image_label);self.surface=Surface(self);cl.addWidget(self.surface,1)
        self.legend=note("");cl.addWidget(self.legend);self.body.addWidget(canvas)
        right=QScrollArea();right.setWidgetResizable(True);right.setMinimumWidth(300);right.setMaximumWidth(440)
        panel=QWidget();self.panel=panel;side=QVBoxLayout(panel);side.setSpacing(8);side.setContentsMargins(5,0,5,0)
        right.setWidget(panel);self.body.addWidget(right);self.body.setSizes([900,370])
        scale=group(side,"Physical print scale")
        f=QFormLayout();scale.addLayout(f)
        self.width=decimal(.5,36,w,.25," in");self.height=decimal(.5,36,h,.25," in")
        self.margin=decimal(0,2,.15,.05," in")
        f.addRow("Page width",self.width);f.addRow("Page height",self.height);f.addRow("Margin each side",self.margin)
        self.dimensions=note("");scale.addWidget(self.dimensions)
        self.mirror=QCheckBox("Mirror for transfer (PDF/SVG only)");scale.addWidget(self.mirror)
        bit=group(side,"The Tool Chest")
        self.burr=QComboBox();bit.addWidget(self.burr)
        btn(bit,"Edit burr inventory",self.edit_inventory)
        f=QFormLayout();bit.addLayout(f)
        self.contact=decimal(0,100,0,.05," mm",3);self.contact.setSpecialValueText("Enter width")
        f.addRow("Contact-width scenario",self.contact)
        self.basis=note("");bit.addWidget(self.basis)
        self.polarity=combo(["Black marks engraved","White marks engraved"]);bit.addWidget(self.polarity)
        self.analyze_button=btn(bit,"Analyze burr fit",self.start_analysis);self.analyze_button.setObjectName("primary")
        self.report=note("Choose a burr and analyze at the selected print size.");bit.addWidget(self.report)
        layers=group(side,"Engraving map & material")
        self.warn_black=QCheckBox("Orange: fine ink risk");self.warn_black.setChecked(True);layers.addWidget(self.warn_black)
        self.warn_white=QCheckBox("Cyan: narrow unmarked gaps");self.warn_white.setChecked(True);layers.addWidget(self.warn_white)
        self.show_outline=QCheckBox("Contour band");self.show_outline.setChecked(True);layers.addWidget(self.show_outline)
        self.show_fill=QCheckBox("Solid interior");self.show_fill.setChecked(True);layers.addWidget(self.show_fill)
        self.show_fine=QCheckBox("Fine detail");self.show_fine.setChecked(True);layers.addWidget(self.show_fine)
        self.material=combo(["Clear glass / dark backing","Black ceramic","Mirror","Wood","Bone / ivory tone"]);layers.addWidget(self.material)
        btn(layers,"Show material proof",lambda:self.mode.setCurrentText("Material proof"))
        edit=group(side,"Precision editing")
        f=QFormLayout();edit.addLayout(f)
        self.threshold=QSpinBox();self.threshold.setRange(1,255);self.threshold.setValue(128);f.addRow("Threshold from an input stencil",self.threshold)
        btn(edit,"Rebuild binary proof",self.rethreshold)
        self.scope=QCheckBox("Edit selected rectangle only");self.scope.setEnabled(False);edit.addWidget(self.scope)
        er=QHBoxLayout();edit.addLayout(er);btn(er,"Protect selection",self.protect);btn(er,"Clear protection",self.clear_protection)
        btn(edit,"Clear selection",lambda:self.select_rectangle(None))
        self.selection_info=note("Select a rectangle to limit or protect an edit.");edit.addWidget(self.selection_info)
        f=QFormLayout();edit.addLayout(f)
        self.offset=decimal(.01,5,.15,.05," mm");f.addRow("Black edge offset",self.offset)
        rr=QHBoxLayout();edit.addLayout(rr);btn(rr,"Thicken",lambda:self.change_offset(True));btn(rr,"Thin",lambda:self.change_offset(False))
        btn(edit,"Smooth contours (3 px median)",lambda:self.perform(self.edit.smooth,"Smoothed contours"))
        self.area=decimal(.001,100,.15,.05," mm²",3);f.addRow("Maximum island area",self.area)
        rr=QHBoxLayout();edit.addLayout(rr);btn(rr,"Remove black specks",lambda:self.specks(True));btn(rr,"Fill white holes",lambda:self.specks(False))
        btn(edit,"Repair lettering in selection",self.lettering)
        handoff=group(side,"Print & export")
        btn(handoff,"Print-ready PDF…",self.export_pdf)
        btn(handoff,"Calibration PDF…",self.export_calibration)
        btn(handoff,"Pixel-faithful SVG…",self.export_svg)
        btn(handoff,"Bench report ZIP…",self.export_zip)
        side.addStretch()
        footer=QHBoxLayout();outer.addLayout(footer)
        self.status=note("Ready. Changes remain in this window until Apply.");footer.addWidget(self.status,1)
        self.progress=QProgressBar();self.progress.setRange(0,0);self.progress.setMaximumWidth(150);self.progress.hide();footer.addWidget(self.progress)
        self.undo=btn(footer,"Undo",lambda:self.history(True));self.redo=btn(footer,"Redo",lambda:self.history(False))
        self.close_button=btn(footer,"Cancel",self.reject)
        self.apply_button=btn(footer,"Apply to Studio",self.commit);self.apply_button.setObjectName("primary")
        self.mode.currentTextChanged.connect(self.refresh_view);self.tool.currentTextChanged.connect(lambda *_:self.surface.configure_tool())
        for widget in (self.width,self.height,self.margin,self.contact):
            widget.valueChanged.connect(self.settings_changed)
        self.burr.currentIndexChanged.connect(self.burr_changed)
        self.polarity.currentIndexChanged.connect(self.settings_changed)
        for widget in (self.warn_black,self.warn_white,self.show_outline,self.show_fill,self.show_fine):
            widget.toggled.connect(self.refresh_view)
        self.material.currentTextChanged.connect(self.refresh_view)
        self.scope.toggled.connect(self.scope_changed)
        for keys,fn in [("Ctrl+Z",lambda:self.history(True)),("Ctrl+Shift+Z",lambda:self.history(False)),("Ctrl+Y",lambda:self.history(False))]:
            shortcut=QShortcut(QKeySequence(keys),self);shortcut.activated.connect(fn)
        self.populate_burrs();self._loading=False
        self.settings_changed();self.refresh_view();self.refresh_history()
        QTimer.singleShot(0,self.surface.fit)

    def fit(self):
        return PrintFit(self.edit.source.size,self.width.value(),self.height.value(),self.margin.value())

    def current_burr(self):
        i=self.burr.currentIndex()
        return self.rows[i] if 0<=i<len(self.rows) else None

    def populate_burrs(self,identifier=None):
        self.burr.blockSignals(True);self.burr.clear()
        for b in self.rows:self.burr.addItem(b.label,b.id)
        self.burr.addItem("Custom contact width",None)
        index=self.burr.findData(identifier) if identifier else 0
        self.burr.setCurrentIndex(max(0,index));self.burr.blockSignals(False);self.burr_changed()

    def burr_changed(self,*_):
        b=self.current_burr()
        self.contact.blockSignals(True);self.contact.setValue((b.working_mm or 0) if b else 0);self.contact.blockSignals(False)
        if not self._loading:self.settings_changed()

    def width_basis(self):
        b=self.current_burr()
        if b and b.working_mm is not None and math.isclose(self.contact.value(),b.working_mm,abs_tol=.0005):
            return b.width_basis
        return "artist-entered contact-width scenario"

    def edit_inventory(self):
        try:
            b=self.current_burr();identifier=b.id if b else None
            d=ToolChest(self,self.rows)
            if d.exec()==QDialog.DialogCode.Accepted:
                inventory.save(d.result_rows)
                self.rows=d.result_rows;self.populate_burrs(identifier)
        except Exception as e:self.warn(str(e))

    def settings_changed(self,*_):
        if self._loading:return
        self.basis.setText(self.width_basis()+". Actual tapered-tip contact varies with use.")
        try:
            fit=self.fit();w,h=fit.artwork_mm;sy,sx=fit.sampling_mm
            self.dimensions.setText(f"Fitted artwork: {w:.1f} × {h:.1f} mm\nSource sampling: {sx:.3f} × {sy:.3f} mm/px")
        except Exception as e:self.dimensions.setText(str(e))
        self.invalidate()
        if self.mode.currentText()=="Material proof":self.refresh_view()

    def invalidate(self):
        self.result=None;self.report.setText("Analyze at the current settings to see geometric risks.")
        if self.mode.currentText() in ("Burr fit","Engraving map"):self.mode.setCurrentText("Working stencil")

    def refresh_view(self,*_):
        if self._loading:return
        view=self.mode.currentText()
        if view=="Working stencil":im=self.edit.image;legend="Pink rectangle: selected area · teal rectangles: protected areas. Edits affect only the working copy."
        elif view=="Input stencil":im=self.edit.source;legend="Unedited stencil at the time this bench was opened."
        elif view=="Photograph":
            im=self.photo or self.edit.source
            legend="Current source photograph." if self.photo is not None else "No photograph is attached; showing the input stencil."
        elif view=="Material proof":
            im=analysis.material_preview(self.edit.ink,self.material.currentText(),self.polarity.currentIndex()==1)
            legend="Illustrative flat material palette; not predicted etch depth, opacity, lighting or surface curvature."
        else:
            if self.result is None:
                im=self.edit.image;legend="Run burr-fit analysis for this size and stencil first."
            elif view=="Burr fit":
                im=analysis.overlay(self.result,self.warn_black.isChecked(),self.warn_white.isChecked())
                legend="Orange: selected mark area not reached by the round probe. Cyan: narrow unmarked gaps. Corners can also be flagged."
            else:
                im=analysis.layer_map(self.result,self.show_outline.isChecked(),self.show_fill.isChecked(),self.show_fine.isChecked())
                legend="Ochre: contour band · charcoal: interior fills · magenta: fine-detail risk. Geometric bands, not semantic paths."
        self.image_label.setText(view);self.legend.setText(legend);self.surface.set_image(im)

    def refresh_history(self):
        enabled=self.worker is None
        self.undo.setEnabled(enabled and bool(self.edit.undo));self.redo.setEnabled(enabled and bool(self.edit.redo))
        self.scope.setEnabled(self.edit.selection is not None)
        self.selection_info.setText((f"Selection: {self.edit.selection[2]-self.edit.selection[0]} × {self.edit.selection[3]-self.edit.selection[1]} px" if self.edit.selection else "No rectangle selected")+
                    f" · {len(self.protected_boxes)} protected rectangle(s).")
    def scope_changed(self,checked):self.edit.selection_only=checked and self.edit.selection is not None
    def select_rectangle(self,rect):
        try:
            self.edit.set_selection(rect)
            if rect is None:self.scope.setChecked(False)
            self.refresh_history();self.surface.redraw_selection()
        except ValueError as e:self.warn(str(e))
    def protect(self):
        try:self.edit.protect_selection();self.protected_boxes.append(self.edit.selection);self.refresh_history();self.refresh_view()
        except ValueError as e:self.warn(str(e))
    def clear_protection(self):
        self.edit.clear_protection();self.protected_boxes.clear();self.refresh_history();self.refresh_view()
    def changed(self,description,n):
        if n:self.invalidate()
        self.status.setText(f"{description}: {n:,} pixel(s) changed." if n else f"{description}: no pixels changed.")
        self.mode.setCurrentText("Working stencil");self.refresh_view();self.refresh_history()
    def perform(self,fn,description):
        if self.worker is not None:return
        try:self.changed(description,fn())
        except Exception as e:self.warn(str(e))
    def do_fill(self,x,y,black):self.perform(lambda:self.edit.flood(x,y,black),"Filled black" if black else "Filled white")
    def history(self,back):
        if self.worker is not None:return
        if self.edit.step(back):
            self.invalidate();self.mode.setCurrentText("Working stencil");self.refresh_view();self.refresh_history()
            self.status.setText("Undid last edit." if back else "Redid edit.")
    def rethreshold(self):
        if QMessageBox.question(self,"Rebuild proof","Re-threshold from the stencil you opened? This replaces unprotected pixels and is undoable.")==QMessageBox.StandardButton.Yes:
            self.perform(lambda:self.edit.rethreshold(self.threshold.value()),"Rebuilt binary proof")
    def change_offset(self,thicken):
        self.perform(lambda:self.edit.offset(self.offset.value()*(1 if thicken else -1),self.fit().sampling_mm),"Thickened black" if thicken else "Thinned black")
    def specks(self,black):
        if self.worker is not None:return
        try:
            n,c=self.edit.specks(self.fit().px_area(self.area.value()),black)
            self.changed(f"Cleanup ({c} qualifying component(s) before region protection)",n)
        except Exception as e:self.warn(str(e))
    def lettering(self):
        try:
            if not self.edit.selection:raise ValueError("Use Select rectangle to frame the lettering.")
            x,y,u,v=self.edit.selection;w,h=u-x,v-y
            if self.edit.protection[y:v,x:u].any():raise ValueError("The lettering rectangle overlaps a protected area. Clear protection or select a different rectangle.")
            text,ok=QInputDialog.getText(self,"Exact lettering","Replacement text (the selected rectangle will become white with black lettering):")
            if not ok or not text.strip():return
            font,ok=QFontDialog.getFont(QFont("Segoe UI",12,QFont.Weight.Bold),self,"Choose lettering font")
            if not ok:return
            room_w=max(1,w-round(w*.10));room_h=max(1,h-round(h*.10))
            lo,hi=1,max(1,h)
            while lo<hi:
                mid=(lo+hi+1)//2;font.setPixelSize(mid);m=QFontMetrics(font)
                if m.horizontalAdvance(text)<=room_w and m.height()<=room_h:lo=mid
                else:hi=mid-1
            font.setPixelSize(lo);m=QFontMetrics(font)
            if m.horizontalAdvance(text)>room_w or m.height()>room_h:
                raise ValueError("Text cannot fit into the selected rectangle at this raster resolution.")
            q=QImage(w,h,QImage.Format.Format_RGB32);q.fill(QColor("white"))
            painter=QPainter(q);painter.setFont(font);painter.setPen(QColor("black"))
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            painter.drawText(QRectF(0,0,w,h),Qt.AlignmentFlag.AlignCenter,text);painter.end()
            gray=q.convertToFormat(QImage.Format.Format_Grayscale8)
            raw=np.frombuffer(gray.constBits(),dtype=np.uint8,count=gray.bytesPerLine()*h).reshape(h,gray.bytesPerLine())[:,:w]
            self.perform(lambda:self.edit.replace_rectangle(raw<128),"Replaced lettering")
        except Exception as e:self.warn(str(e))
    def start_analysis(self):
        if self.worker is not None:return
        try:
            fit=self.fit();width=self.contact.value()
            if width<=0:raise ValueError("Enter a measured or estimated contact width in millimeters.")
            self.worker=Analyzer(self.edit.ink.copy(),fit,width,self.width_basis(),self.polarity.currentIndex()==1,self)
            self.worker.done.connect(self.analysis_done);self.worker.error.connect(self.analysis_error);self.worker.finished.connect(self.analysis_finished)
            self.panel.setEnabled(False);self.mode.setEnabled(False);self.tool.setEnabled(False)
            self.surface.setEnabled(False);self.undo.setEnabled(False);self.redo.setEnabled(False);self.apply_button.setEnabled(False)
            self.progress.show();self.status.setText("Analyzing physical detail on CPU…")
            self.worker.start()
        except Exception as e:self.warn(str(e))
    def analysis_done(self,result):
        self.result=result;r=result.report()
        msg=(f"{r['unreached_ink_percent']:.2f}% of selected mark area flagged.\n"
             f"{r['unreached_white_pixels']:,} unmarked pixels flagged as narrow.\n"
             f"Probe diameter ≈ {r['probe_diameters_in_source_pixels_yx'][1]:.1f} source pixels.")
        if r["resolution_warning"]:msg+="\nSampling is coarse relative to this probe; interpret cautiously."
        msg+="\nInspect the orange/cyan regions. Try a smaller calibrated width or enlarge the print if appropriate."
        self.report.setText(msg);self.mode.setCurrentText("Burr fit");self.refresh_view()
        self.status.setText("Analysis complete · no stencil pixels altered.")
    def analysis_error(self,error):
        self.status.setText("Analysis failed; working stencil preserved.");self.warn(error)
    def analysis_finished(self):
        worker=self.worker;self.worker=None
        if worker:worker.deleteLater()
        self.panel.setEnabled(True);self.mode.setEnabled(True);self.tool.setEnabled(True);self.surface.setEnabled(True)
        self.apply_button.setEnabled(True);self.progress.hide();self.refresh_history()
    def choose_save(self,title,default,kind,suffix):
        p,_=QFileDialog.getSaveFileName(self,title,default,kind)
        if not p:return None
        path=Path(p)
        if path.suffix.lower()!=suffix:path=Path(str(path)+suffix)
        if path.exists() and str(path)!=p:
            if QMessageBox.question(self,"Replace file",f"Overwrite {path.name}?")!=QMessageBox.StandardButton.Yes:return None
        return path
    def export_pdf(self):
        try:
            fit=self.fit();p=self.choose_save("Print-ready proof","Stencil-print.pdf","PDF (*.pdf)",".pdf")
            if p:p.write_bytes(exports.pdf_bytes(print_page(self.edit.image,fit,self.mirror.isChecked()),fit.dpi));self.status.setText("Saved PDF. Print at Actual size / 100%.")
        except Exception as e:self.warn(str(e))
    def export_calibration(self):
        try:
            p=self.choose_save("Printer scale calibration","Understudy-calibration.pdf","PDF (*.pdf)",".pdf")
            if p:p.write_bytes(exports.pdf_bytes(calibration_page(),300));self.status.setText("Measure the 25.4 mm and 50 mm reference marks after printing.")
        except Exception as e:self.warn(str(e))
    def export_svg(self):
        try:
            p=self.choose_save("Pixel-faithful SVG","Stencil.svg","SVG (*.svg)",".svg")
            if p:p.write_text(exports.svg_text(self.edit.ink,self.fit(),self.mirror.isChecked()),"utf8");self.status.setText("Saved exact raster-cell vector (not smooth outline tracing).")
        except Exception as e:self.warn(str(e))
    def export_zip(self):
        try:
            if self.result is None:raise ValueError("Analyze burr fit at the current settings first.")
            p=self.choose_save("Bench report","Understudy-Bench.zip","ZIP (*.zip)",".zip")
            if p:
                exports.export_bundle(p,self.edit.ink,self.result,self.fit(),self.current_burr(),self.mirror.isChecked())
                self.status.setText("Saved proof, calibration, vector, advisory layers and report.")
        except Exception as e:self.warn(str(e))
    def warn(self,msg):QMessageBox.warning(self,"Engraver's Bench",msg)
    def commit(self):
        if self.worker is not None:return
        try:
            if QMessageBox.question(self,"Apply binary stencil","Apply the working binary stencil to Studio? This is a single undoable Studio edit; your source photograph is unchanged.")!=QMessageBox.StandardButton.Yes:return
            self.studio.project.change(self.edit.image);self.studio.dirty=True
            self.studio.reset_controls();self.studio.sync()
            self.accept()
        except Exception as e:self.warn(str(e))
    def reject(self):
        if self.worker is not None:
            self.status.setText("Please wait for CPU analysis to finish before closing.");return
        super().reject()
    def closeEvent(self,e):
        if self.worker is not None:
            self.status.setText("Please wait for CPU analysis to finish.");e.ignore()
        else:super().closeEvent(e)

def open_chest(studio):
    try:
        rows=inventory.load();dialog=ToolChest(studio,rows)
        if dialog.exec()==QDialog.DialogCode.Accepted:inventory.save(dialog.result_rows)
    except Exception as e:QMessageBox.warning(studio,"Tool Chest",str(e))

def open_bench(studio):
    if studio.preview is None:
        studio.message("Import or generate a stencil before opening the Engraver's Bench.")
        return
    try:
        rows=inventory.load();dialog=Bench(studio,rows);dialog.exec();dialog.deleteLater()
    except Exception as e:
        traceback.print_exc();QMessageBox.warning(studio,"Engraver's Bench",str(e))
