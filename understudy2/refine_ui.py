"""Local mask painting, print framing, and stencil retouching."""
import math
from PIL import Image
from PySide6.QtCore import Qt, QRectF, QTimer
from PySide6.QtGui import QBrush, QColor, QPainter, QPixmap, QImage, QPen, QShortcut, QKeySequence
from PySide6.QtWidgets import (QDialog, QGraphicsView, QGraphicsScene, QLabel, QPushButton,
    QHBoxLayout, QVBoxLayout, QSpinBox, QCheckBox, QComboBox, QMessageBox, QSlider)
from .refinement import Brush, frame, clean


def action(layout, title, fn):
    b = QPushButton(title)
    b.clicked.connect(lambda checked=False: fn())
    layout.addWidget(b)
    return b


class Surface(QGraphicsView):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.model = editor.model
        self.setScene(QGraphicsScene(self))
        self.setSceneRect(QRectF(0, 0, *self.model.data.size))
        self.setMinimumSize(340, 230)
        self.setMouseTracking(True)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.last = self.pointer = None
        self.preview = None
        tile = QPixmap(28, 28)
        tile.fill(QColor("#e5e5e5"))
        p = QPainter(tile)
        for pos in (0,14):
            p.fillRect(pos,pos,14,14,QColor("#bfc2c6"))
        p.end()
        self.pattern = QBrush(tile)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def fit(self):
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def show_preview(self, im):
        self.end()
        self.preview = im
        self.pointer = None
        self.setSceneRect(QRectF(0, 0, *(im.size if im else self.model.data.size)))
        self.fit()
        self.viewport().update()

    def drawBackground(self, p, rect):
        p.fillRect(rect, QColor("#15151c"))
        region = rect.intersected(self.sceneRect()).toAlignedRect()
        if region.isEmpty():
            return
        p.save()
        p.setClipRect(self.sceneRect())
        if self.model.photo is not None:
            screen = p.transform().mapRect(self.sceneRect())
            p.save()
            p.resetTransform()
            p.fillRect(screen, self.pattern)
            p.restore()
        box = region.x(), region.y(), region.x()+region.width(), region.y()+region.height()
        im = self.preview.crop(box) if self.preview else self.model.image(box)
        im = im.convert("RGBA")
        raw = im.tobytes()
        q = QImage(raw, im.width, im.height, 4*im.width, QImage.Format.Format_RGBA8888)
        p.drawImage(region.topLeft(), q)
        p.restore()

    def drawForeground(self, p, rect):
        if self.pointer is None or self.preview or self.editor.pan.isChecked():
            return
        radius = self.editor.size_px.value()/2
        for color, width in [("black",3),("white",1)]:
            pen = QPen(QColor(color), width)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(self.pointer, radius, radius)

    def wheelEvent(self, e):
        factor = 1.25 if e.angleDelta().y() > 0 else .8
        if .002 < self.transform().m11()*factor < 80:
            self.scale(factor,factor)
        e.accept()

    def point(self, e):
        pt = self.mapToScene(e.position().toPoint())
        return math.floor(pt.x()), math.floor(pt.y())

    def stroke(self, pt):
        region = self.model.line(self.last, pt, self.editor.size_px.value(), self.white)
        self.last = pt
        if region:
            x,y,u,v = region
            self.viewport().update(self.mapFromScene(QRectF(x,y,u-x,v-y)).boundingRect().adjusted(-3,-3,3,3))

    def mousePressEvent(self, e):
        if self.editor.pan.isChecked() or self.preview:
            return super().mousePressEvent(e)
        if e.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            pt = self.point(e)
            if self.sceneRect().contains(*pt):
                self.model.begin()
                self.last = pt
                self.white = (self.editor.tool.currentIndex()==1) ^ (e.button()==Qt.MouseButton.RightButton)
                self.stroke(pt)
                e.accept()

    def mouseMoveEvent(self, e):
        old = self.pointer
        self.pointer = self.mapToScene(e.position().toPoint())
        r = int(self.editor.size_px.value()*self.transform().m11()/2)+5
        for pt in (old, self.pointer):
            if pt is not None:
                pos = self.mapFromScene(pt)
                self.viewport().update(pos.x()-r,pos.y()-r,2*r+1,2*r+1)
        if self.last is not None:
            self.stroke(self.point(e))
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.last is not None:
            self.stroke(self.point(e))
            self.end()
        else:
            super().mouseReleaseEvent(e)

    def leaveEvent(self, e):
        self.pointer = None
        self.viewport().update()
        super().leaveEvent(e)

    def end(self):
        if self.last is not None:
            self.last = None
            self.model.finish()
            self.editor.refresh()


class Retouch(QDialog):
    def __init__(self, studio, source):
        super().__init__(studio)
        self.studio, self.source = studio, source
        project = studio.project
        if source:
            image = project.isolated_photo if project.use_isolated else project.photo.convert("RGBA")
            self.model = Brush(image, project.photo)
        else:
            self.model = Brush(studio.preview)
        self.setWindowTitle("Refine cutout" if source else "Edit stencil")
        self.resize(1040, 740)
        layout = QVBoxLayout(self)
        tools = QHBoxLayout()
        layout.addLayout(tools)
        self.tool = QComboBox()
        self.tool.addItems(["Erase background","Restore photo"] if source else ["Draw black","Erase to white"])
        tools.addWidget(self.tool)
        tools.addWidget(QLabel("Brush"))
        self.size_px = QSpinBox()
        self.size_px.setRange(1, 1000)
        self.size_px.setSuffix(" px")
        self.size_px.setValue(max(2, min(160, min(self.model.data.size)//(35 if source else 150))))
        tools.addWidget(self.size_px)
        self.pan = QCheckBox("Pan")
        tools.addWidget(self.pan)
        self.surface = Surface(self)
        self.pan.toggled.connect(self.pan_mode)
        action(tools,"Fit",self.surface.fit)
        tools.addStretch()
        self.back = action(tools,"Undo",lambda:self.history(True))
        self.forward = action(tools,"Redo",lambda:self.history(False))
        for key, fn in [("Ctrl+Z",self.back.click),("Ctrl+Y",self.forward.click),
                        ("Ctrl+Shift+Z",self.forward.click),("[",self.size_px.stepDown),
                        ("]",self.size_px.stepUp)]:
            QShortcut(QKeySequence(key),self,activated=fn)
        layout.addWidget(self.surface,1)
        line = QHBoxLayout()
        layout.addLayout(line)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.preview_now)
        self.compare = QCheckBox("Preview framing" if source else "Preview cleanup")
        if source:
            self.center = QCheckBox("Auto-center")
            self.center.setChecked(project.auto_frame)
            line.addWidget(self.center)
            line.addWidget(QLabel(studio.sizebox.currentText()+" in"))
            line.addWidget(QLabel("Minimum margin"))
            self.margin = QSpinBox()
            self.margin.setRange(0,35)
            self.margin.setSuffix("%")
            self.margin.setValue(project.frame_margin)
            line.addWidget(self.margin)
            self.center.toggled.connect(self.schedule)
            self.margin.valueChanged.connect(self.schedule)
        else:
            line.addWidget(QLabel("Ink threshold"))
            self.threshold = QSlider(Qt.Orientation.Horizontal)
            self.threshold.setRange(1,255)
            self.threshold.setValue(studio.sliders["threshold"].value())
            line.addWidget(self.threshold,1)
            self.readout = QLabel(str(self.threshold.value()))
            self.threshold.valueChanged.connect(lambda v:self.readout.setText(str(v)))
            line.addWidget(self.readout)
            self.detail = QComboBox()
            self.detail.addItems(["Keep fine detail","Light smoothing","Medium smoothing","Strong smoothing"])
            line.addWidget(self.detail)
            self.threshold.valueChanged.connect(self.schedule)
            self.detail.currentIndexChanged.connect(self.schedule)
        line.addStretch()
        line.addWidget(self.compare)
        self.compare.toggled.connect(self.preview_now)
        if not source:
            action(line,"Apply B&W",self.apply_clean)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        footer.addStretch()
        action(footer,"Cancel",self.reject)
        save = action(footer,"Apply to source" if source else "Apply to stencil", self.accept)
        save.setObjectName("primary")
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.refresh()
        QTimer.singleShot(0,self.surface.fit)

    def pan_mode(self, enabled):
        self.surface.end()
        self.surface.setDragMode(QGraphicsView.DragMode.ScrollHandDrag if enabled else QGraphicsView.DragMode.NoDrag)
        if not enabled:
            self.surface.setCursor(Qt.CursorShape.CrossCursor)

    def refresh(self):
        self.back.setEnabled(bool(self.model.undo))
        self.forward.setEnabled(bool(self.model.redo))
        if self.compare.isChecked():
            self.hint.setText("White background preview. Turn off preview to paint." if self.source else "Turn off preview to paint. Apply to stencil includes the cleanup shown here.")
        else:
            self.hint.setText("Drag to paint  •  Right-drag for the opposite brush  •  Wheel to zoom  •  [ ] resize  •  Ctrl+Z undo")

    def history(self, backwards):
        self.surface.end()
        self.model.step(backwards)
        if self.compare.isChecked():
            self.preview_now()
        self.surface.viewport().update()
        self.refresh()

    def schedule(self, *args):
        if self.compare.isChecked():
            self.timer.start(130)

    def processed(self):
        if not self.source:
            return clean(self.model.data,self.threshold.value(),self.detail.currentIndex())
        im = self.model.image()
        if self.center.isChecked():
            im = frame(im,self.studio.sizebox.currentText(),self.margin.value())
        return Image.alpha_composite(Image.new("RGBA",im.size,"white"),im)

    def preview_now(self, *args):
        self.timer.stop()
        try:
            self.surface.show_preview(self.processed() if self.compare.isChecked() else None)
        except ValueError as exc:
            self.compare.setChecked(False)
            QMessageBox.warning(self,"Refine",str(exc))
        self.refresh()

    def apply_clean(self):
        self.surface.end()
        result = self.processed()
        self.compare.setChecked(False)
        self.model.replace(result)
        self.surface.viewport().update()
        self.refresh()

    def accept(self):
        self.surface.end()
        studio = self.studio
        p = studio.project
        if self.source:
            manual = p.manual_only or not p.use_isolated
            try:
                p.set_isolated(self.model.image())
            except ValueError as exc:
                QMessageBox.warning(self,"Refine cutout",str(exc))
                return
            p.manual_only = manual
            p.auto_frame = self.center.isChecked()
            p.frame_margin = self.margin.value()
            p.frame_size = studio.sizebox.currentText()
        else:
            p.change(self.processed() if self.compare.isChecked() else self.model.image())
            studio.reset_controls()
        studio.dirty = True
        studio.sync()
        super().accept()


def edit(studio, source):
    dialog = Retouch(studio,source)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()


def add_tools(studio, layout, button):
    studio.cutout_tool = button("Refine cutout",lambda:edit(studio,True))
    studio.ink_tool = button("Edit stencil",lambda:edit(studio,False))
    layout.addWidget(studio.cutout_tool)
    layout.addWidget(studio.ink_tool)


def connect_size(studio):
    studio.sizebox.setCurrentText(studio.project.frame_size)
    def resize(text):
        studio.project.frame_size = text
        if studio.project.photo is not None or studio.project.stencil is not None:
            studio.dirty = True
        if studio.project.auto_frame:
            studio.original.set_image(studio.project.source_preview())
    studio.sizebox.currentTextChanged.connect(resize)


# UNDERSTUDY_ENGRAVERS_BENCH_1
_bench_original_add_tools = add_tools
def add_tools(studio, layout, button):
    _bench_original_add_tools(studio, layout, button)
    def open_bench():
        from .engravers_bench.ui import open_bench as launch
        launch(studio)
    def open_chest():
        from .engravers_bench.ui import open_chest as launch
        launch(studio)
    layout.addWidget(button("Engraver's Bench", open_bench))
    layout.addWidget(button("Tool Chest", open_chest))
