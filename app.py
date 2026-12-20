from pathlib import Path
import math
import sys
from PIL import Image, ImageOps
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QImage,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
    QTransform,
    QAction,
)
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QFrame,
    QSlider,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QMessageBox,
    QTabWidget,
    QStackedWidget,
    QGraphicsView,
    QGraphicsScene,
    QListWidget,
    QDoubleSpinBox,
    QInputDialog,
    QSplitter,
    QScrollArea,
    QLayout,
)
from .core import Project, load_image, adjust, transform, export_pdf

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
FILTER = "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)"
STYLE = """
* {font-family:'Segoe UI',sans-serif;font-size:13px;color:#fff1ff;}
QMainWindow,QWidget#root,QWidget {background:#160a22;}
QFrame#header {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #310b38,stop:0.5 #241038,stop:1 #470c46);border-bottom:1px solid #ff269f;}
QFrame#panel {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #32183f,stop:1 #1e102f);border:2px solid #d646bd;border-top:2px solid #ff71d5;border-bottom:4px solid #75136e;border-radius:8px;}
QFrame#panel QLabel,QFrame#panel QCheckBox {background:transparent;}
QLabel#brand {font-size:25px;font-weight:800;letter-spacing:3px;color:#ff8ed9;background:transparent;}
QLabel#subtitle {font-size:11px;font-weight:600;letter-spacing:2px;color:#e1bcff;background:transparent;}
QLabel#heading {font-family:'Consolas',monospace;font-size:14px;font-weight:700;color:#ff8edc;background:transparent;}
QLabel#muted {color:#e1b9ed;font-size:12px;background:transparent;}
QPushButton {
    font-family:'Segoe UI',sans-serif;font-weight:600;
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #813263,stop:.13 #673057,stop:.74 #412043,stop:1 #481e45);
    color:#fff2ff;border:1px solid #ee62c6;border-top:2px solid #ffabdf;border-bottom:5px solid #d91693;
    border-radius:7px;padding:6px 11px;
}
QPushButton:hover {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #bd448e,stop:1 #733263);border-top:2px solid #ffe0f7;border-bottom:5px solid #ff36b0;}
QPushButton:pressed {background:#c12b88;border-top:2px solid #712054;border-bottom:2px solid #ff4fbd;padding-top:9px;}
QPushButton[accent="violet"] {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #6e469e,stop:.2 #523374,stop:1 #372253);border:1px solid #bb86ff;border-top:2px solid #e5caff;border-bottom:5px solid #a34cff;}
QPushButton[accent="violet"]:hover {background:#7047a0;border-bottom:5px solid #d49dff;}
QPushButton[accent="violet"]:pressed {background:#8958bd;border-top:2px solid #402961;border-bottom:2px solid #ad6fff;}
QPushButton#primary,QPushButton:checked {
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ff80d1,stop:.12 #ff46b4,stop:.8 #e70e8e,stop:1 #af086f);
    color:#fff8ff;font-weight:800;border:1px solid #ff9bdc;border-top:2px solid #ffd1ed;border-bottom:5px solid #ff14a8;
}
QPushButton#primary:hover,QPushButton:checked:hover {background:#ff45b5;border-bottom:5px solid #ffb3e5;}
QPushButton#primary:pressed,QPushButton:checked:pressed {background:#b81379;border-top:2px solid #a10a62;border-bottom:2px solid #ff75c8;}
QPushButton:disabled {color:#997ba8;background:#292039;border:1px solid #533b60;border-bottom:4px solid #3e294d;}
QTabWidget::pane {border:2px solid #bf36b5;border-radius:8px;top:-1px;background:#190e27;}
QTabBar::tab {background:#432651;color:#e5caf8;padding:10px 21px;border:1px solid #8953b2;border-top:3px solid #b784fb;border-bottom:4px solid #8750d1;border-top-left-radius:7px;border-top-right-radius:7px;margin-right:3px;font-weight:600;}
QTabBar::tab:selected {color:#fff;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ee2aab,stop:1 #951066);border:1px solid #ff87d6;border-top:3px solid #ffb7e9;border-bottom:4px solid #ff3ba9;}
QTabBar::tab:hover {background:#773c86;}
QSlider::groove:horizontal {height:8px;background:#170d23;border:1px solid #a0449a;border-radius:4px;}
QSlider::sub-page:horizontal {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #a64bfc,stop:.55 #ed37d0,stop:1 #ff248d);border-radius:4px;}
QSlider::handle:horizontal {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffc3e8,stop:.3 #ff57c4,stop:1 #d70a88);width:16px;margin:-5px 0;border:1px solid #ffc8ed;border-bottom:3px solid #a70e79;border-radius:4px;}
QComboBox,QSpinBox,QDoubleSpinBox,QListWidget {background:#251334;border:1px solid #d868d5;border-bottom:3px solid #9c4cce;border-radius:5px;padding:5px;}
QListWidget::item {padding:7px;} QListWidget::item:selected {background:#bd218b;}
QCheckBox::indicator {width:15px;height:15px;border:1px solid #f36dc9;border-radius:4px;background:#251334;}
QCheckBox::indicator:checked {background:#ff159b;border:2px solid #ffc3e9;}
QGraphicsView {background:#17121b;border:1px solid #b76ad6;border-radius:5px;}
QScrollArea {border:0;background:transparent;}
QScrollBar:vertical {background:#23102f;width:8px;margin:0;}
QScrollBar::handle:vertical {background:#d43aa9;min-height:30px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
QStatusBar {background:#300d37;color:#f0bce8;} QMenuBar,QMenu {background:#35143e;}
QMenu::item:selected,QMenuBar::item:selected {background:#bd208d;}
"""


def label(s, name="muted"):
    x = QLabel(s)
    x.setObjectName(name)
    return x


def button(s, fn, primary=False, accent=None):
    b = QPushButton(s)
    b.setMinimumHeight(34)
    if primary:
        b.setObjectName("primary")
    if accent:
        b.setProperty("accent", accent)
    b.clicked.connect(fn)
    return b


def panel():
    p = QFrame()
    p.setObjectName("panel")
    return p


def pixmap(im):
    rgb = im.convert("RGBA")
    return QPixmap.fromImage(
        QImage(
            rgb.tobytes(),
            rgb.width,
            rgb.height,
            rgb.width * 4,
            QImage.Format.Format_RGBA8888,
        ).copy()
    )


class Canvas(QGraphicsView):
    dropped = Signal(str)

    def __init__(self, hint):
        super().__init__()
        self.hint = hint
        self.setScene(QGraphicsScene(self))
        self.setAcceptDrops(True)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setMinimumSize(200, 250)
        self.item = None
        self.set_image(None)

    def set_image(self, im):
        self.scene().clear()
        self.resetTransform()
        self.item = None
        if im is not None:
            self.item = self.scene().addPixmap(pixmap(im))
            self.scene().setSceneRect(self.item.boundingRect())
            self.fit()
        else:
            t = self.scene().addText(self.hint, QFont("Segoe UI", 12))
            t.setDefaultTextColor(QColor("#ae97c5"))
            self.scene().setSceneRect(t.boundingRect().adjusted(-25, -25, 25, 25))
            self.centerOn(t)

    def fit(self):
        if self.item:
            self.fitInView(self.item, Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def wheelEvent(self, e):
        if self.item:
            f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
            if 0.03 < self.transform().m11() * f < 20:
                self.scale(f, f)
            e.accept()
        else:
            super().wheelEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = e.mimeData().urls()
        if paths and paths[0].isLocalFile():
            self.dropped.emit(paths[0].toLocalFile())
            e.acceptProposedAction()


class Studio(QWidget):
    renamed = Signal(str)

    def __init__(self, project):
        super().__init__()
        self.project = project
        self.path = None
        self.dirty = False
        self.preview = None
        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(12)
        tools = panel()
        left = QVBoxLayout(tools)
        left.setContentsMargins(12, 12, 12, 12)
        left.setSpacing(5)
        left.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        left.addWidget(label("IMPORT", "heading"))
        left.addWidget(button("Open photograph", lambda: self.pick("photo")))
        left.addWidget(button("Import stencil", lambda: self.pick("stencil"), True))
        left.addWidget(button("Copy photo to editor", self.copy_photo))
        left.addSpacing(12)
        left.addWidget(label("TONE & INK", "heading"))
        self.binary = QCheckBox("Two-tone threshold")
        self.binary.toggled.connect(self.update_preview)
        self.binary.toggled.connect(self.mark_dirty)
        left.addWidget(self.binary)
        self.sliders = {}
        self.slider_labels = {}
        for title, key, minval, maxval, val in [
            ("Threshold", "threshold", 0, 255, 128),
            ("Contrast", "contrast", 30, 230, 100),
            ("Brightness", "brightness", 30, 200, 100),
        ]:
            row = QHBoxLayout()
            row.addWidget(label(title))
            v = label(str(val))
            row.addStretch()
            row.addWidget(v)
            left.addLayout(row)
            s = QSlider(Qt.Orientation.Horizontal)
            s.setRange(minval, maxval)
            s.setValue(val)
            s.valueChanged.connect(lambda n, v=v: v.setText(str(n)))
            s.valueChanged.connect(self.update_preview)
            left.addWidget(s)
            self.sliders[key] = s
            self.slider_labels[key] = v
            s.valueChanged.connect(self.mark_dirty)
        left.addWidget(button("Apply adjustments", self.apply_preview, True))
        left.addWidget(button("Reset adjustments", self.reset_controls))
        left.addSpacing(10)
        left.addWidget(label("OUTPUT SIZE", "heading"))
        self.sizebox = QComboBox()
        self.sizebox.addItems(
            ["4 × 6", "6 × 4", "8 × 10", "8 × 14", "14 × 8", "10 × 16", "16 × 10"]
        )
        left.addWidget(self.sizebox)
        left.addWidget(button("Export PNG", self.export_png, accent="violet"))
        left.addWidget(button("Print-ready PDF", self.export_pdf, accent="violet"))
        left.addStretch()
        tool_scroll = QScrollArea()
        tool_scroll.setWidgetResizable(True)
        tool_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tool_scroll.setFixedWidth(241)
        tool_scroll.setWidget(tools)
        outer.addWidget(tool_scroll)
        center = QVBoxLayout()
        center.setSpacing(9)
        outer.addLayout(center, 1)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        for title, key in [
            ("Invert", "invert"),
            ("Mirror", "mirror"),
            ("Rotate ↻", "rotate"),
            ("Crop margins", "crop"),
            ("Thicker", "bold"),
            ("Thinner", "thin"),
        ]:
            bar.addWidget(
                button(
                    title,
                    lambda checked=False, k=key: self.operation(k),
                    accent="violet" if key in {"mirror", "crop", "thin"} else None,
                )
            )
        bar.addStretch()
        bar.addWidget(button("Undo", self.undo, accent="violet"))
        bar.addWidget(button("Redo", self.redo, accent="violet"))
        bar.addWidget(button("Fit", self.fit, accent="violet"))
        center.addLayout(bar)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.original = Canvas("Drop source photograph")
        self.result = Canvas("Drop a generated stencil")
        for title, canvas, key in [
            ("SOURCE PHOTOGRAPH", self.original, "photo"),
            ("STENCIL / WORKING CANVAS", self.result, "stencil"),
        ]:
            card = panel()
            layout = QVBoxLayout(card)
            layout.setContentsMargins(12, 12, 12, 12)
            layout.addWidget(label(title, "heading"))
            layout.addWidget(canvas, 1)
            canvas.dropped.connect(lambda path, k=key: self.import_file(k, path))
            split.addWidget(card)
        split.setSizes([500, 500])
        center.addWidget(split, 1)
        footer = QHBoxLayout()
        self.info = label("")
        footer.addWidget(self.info)
        footer.addStretch()
        footer.addWidget(label("Scroll to zoom  •  Drag to pan"))
        center.addLayout(footer)
        self.sync()

    def message(self, s):
        QMessageBox.information(self, "Understudy", s)

    def pick(self, key):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import " + key, str(Path.home() / "Pictures"), FILTER
        )
        if path:
            self.import_file(key, path)

    def import_file(self, key, path):
        try:
            im = load_image(path)
            if key == "photo":
                self.project.photo = im
                if self.project.name == "Untitled":
                    self.project.name = Path(path).stem
                    self.renamed.emit(self.project.name)
            else:
                self.project.change(im)
            self.dirty = True
            self.reset_controls()
            self.sync()
        except Exception as e:
            self.message(str(e))

    def copy_photo(self):
        if self.project.photo is None:
            return self.message("Open a photograph first.")
        self.project.change(self.project.photo.copy())
        self.dirty = True
        self.reset_controls()
        self.sync()

    def sync(self):
        self.original.set_image(self.project.photo)
        self.update_preview()

    def update_preview(self, *args):
        im = self.project.stencil
        if im is not None:
            values = {k: s.value() for k, s in self.sliders.items()}
            self.preview = adjust(
                im,
                values["threshold"] if self.binary.isChecked() else None,
                values["contrast"],
                values["brightness"],
            )
            self.info.setText(f"{im.width} × {im.height} px  |  Local image editor")
        else:
            self.preview = None
            self.info.setText("Import a stencil or copy the photograph to edit.")
        self.result.set_image(self.preview)

    def mark_dirty(self, *args):
        if self.project.stencil is not None:
            self.dirty = True

    def reset_controls(self):
        for k, s in self.sliders.items():
            s.blockSignals(True)
            s.setValue(128 if k == "threshold" else 100)
            s.blockSignals(False)
            self.slider_labels[k].setText(str(s.value()))
        self.binary.blockSignals(True)
        self.binary.setChecked(False)
        self.binary.blockSignals(False)
        self.update_preview()

    def apply_preview(self):
        if self.preview is not None:
            self.project.change(self.preview)
            self.dirty = True
            self.reset_controls()

    def operation(self, key):
        if self.project.stencil is None:
            return self.message("Import a stencil first.")
        self.project.change(transform(self.preview, key))
        self.dirty = True
        self.reset_controls()

    def undo(self):
        self.project.undo()
        self.dirty = True
        self.reset_controls()

    def redo(self):
        self.project.redo()
        self.dirty = True
        self.reset_controls()

    def fit(self):
        self.original.fit()
        self.result.fit()

    def export_png(self):
        if self.preview is None:
            return self.message("No stencil to export.")
        p, _ = QFileDialog.getSaveFileName(
            self, "Export stencil", self.project.name + ".png", "PNG (*.png)"
        )
        if p:
            try:
                self.preview.save(
                    p if p.lower().endswith(".png") else p + ".png", "PNG"
                )
            except Exception as e:
                self.message(str(e))

    def export_pdf(self):
        if self.preview is None:
            return self.message("No stencil to export.")
        p, _ = QFileDialog.getSaveFileName(
            self, "Print-ready PDF", self.project.name + ".pdf", "PDF (*.pdf)"
        )
        if p:
            try:
                w, h = map(float, self.sizebox.currentText().split(" × "))
                export_pdf(
                    self.preview, p if p.lower().endswith(".pdf") else p + ".pdf", w, h
                )
            except Exception as e:
                self.message(str(e))

    def save(self, as_new=False):
        if not self.path or as_new:
            p, _ = QFileDialog.getSaveFileName(
                self,
                "Save project",
                self.project.name + ".understudy",
                "Understudy project (*.understudy)",
            )
            if not p:
                return False
            self.path = Path(p if p.endswith(".understudy") else p + ".understudy")
        try:
            # Persist applied edits only; apply pending tone preview before writing.
            if self.preview is not None and (
                self.binary.isChecked()
                or any(
                    self.sliders[k].value() != 100 for k in ("brightness", "contrast")
                )
            ):
                self.apply_preview()
            self.project.save(self.path)
            self.dirty = False
            return True
        except Exception as e:
            self.message(str(e))
            return False


class LayerPreview(QWidget):
    def __init__(self):
        super().__init__()
        self.layers = []
        self.angle = 35
        self.spacing = 3.175
        self.glow = True
        self.setMinimumSize(340, 350)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#100c17"))
        n = len(self.layers)
        if not n:
            p.setPen(QColor("#bfa5d4"))
            p.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Add individual engraving panes.",
            )
            return
        theta = math.radians(self.angle)
        s = min(
            (self.width() - 90)
            / (
                4 * math.cos(theta)
                + max(0, n - 1) * self.spacing / 25.4 * math.sin(theta)
                + 0.8
            ),
            (self.height() - 100) / 7,
        )
        h = 6 * s
        w = 4 * s * math.cos(theta)
        slant = 0.36 * w * math.sin(theta)
        dx = self.spacing / 25.4 * s * math.sin(theta)
        dy = -dx * 0.32
        total = w + max(0, n - 1) * dx
        x = (self.width() - total) / 2
        y = (self.height() - h) / 2
        # Orthographic, transparent pane approximation.
        base = QPolygonF(
            [
                QPointF(x - 18, y + h + 18),
                QPointF(x + w + 20, y + h + slant / 2 + 18),
                QPointF(x + total + 24, y + h + max(0, n - 1) * dy + slant / 2 + 5),
                QPointF(x + max(0, n - 1) * dx - 12, y + h + max(0, n - 1) * dy + 2),
            ]
        )
        p.setBrush(QColor("#4b2b36"))
        p.setPen(QPen(QColor("#94617b"), 2))
        p.drawPolygon(base)
        for i in reversed(range(n)):
            im = self.layers[i][1]
            x0 = x + i * dx
            y0 = y + i * dy
            p.save()
            p.translate(x0, y0)
            p.shear(0, slant / (w or 1))
            p.setBrush(QColor(149, 106, 220, 20))
            p.setPen(QPen(QColor(182, 140, 245, 130), 1.2))
            p.drawRect(QRectF(0, 0, w, h))
            p.drawPixmap(QRectF(0, 0, w, h), im, QRectF(im.rect()))
            if self.glow:
                p.setPen(QPen(QColor("#ff4bad"), 2))
                p.drawLine(QPointF(0, h), QPointF(w, h))
            p.restore()
        p.setPen(QColor("#cbb0df"))
        p.drawText(
            18, 26, f"{n} PANES   /   4 × 6 in   /   {self.spacing:.2f} mm spacing"
        )


class LayerLab(QWidget):
    def __init__(self):
        super().__init__()
        self.layers = []
        layout = QHBoxLayout(self)
        left = panel()
        left.setFixedWidth(255)
        v = QVBoxLayout(left)
        v.addWidget(label("PANE STACK", "heading"))
        v.addWidget(label("Front to back"))
        self.list = QListWidget()
        v.addWidget(self.list, 1)
        v.addWidget(button("Import engraving panes", self.add, True))
        v.addWidget(button("Add blank pane", self.blank))
        row = QHBoxLayout()
        row.addWidget(button("↑ Up", lambda: self.move(-1)))
        row.addWidget(button("↓ Down", lambda: self.move(1)))
        v.addLayout(row)
        v.addWidget(button("Remove pane", self.remove))
        v.addWidget(label("Viewing angle"))
        self.angle = QSlider(Qt.Orientation.Horizontal)
        self.angle.setRange(0, 70)
        self.angle.setValue(35)
        v.addWidget(self.angle)
        v.addWidget(label("Pane spacing (mm)"))
        self.spacing = QDoubleSpinBox()
        self.spacing.setDecimals(3)
        self.spacing.setRange(1, 30)
        self.spacing.setSingleStep(0.125)
        self.spacing.setValue(3.175)
        v.addWidget(self.spacing)
        self.glow = QCheckBox("LED edge preview")
        self.glow.setChecked(True)
        v.addWidget(self.glow)
        v.addWidget(button("Export preview PNG", self.export))
        layout.addWidget(left)
        right = QVBoxLayout()
        right.addWidget(label("LAYER LAB  /  TRANSPARENT PANE PREVIEW", "heading"))
        self.preview = LayerPreview()
        right.addWidget(self.preview, 1)
        right.addWidget(
            label(
                "Approximate 3D composition • white is transparent; dark ink becomes light etching."
            )
        )
        layout.addLayout(right, 1)
        self.angle.valueChanged.connect(self.refresh_preview)
        self.spacing.valueChanged.connect(self.refresh_preview)
        self.glow.toggled.connect(self.refresh_preview)

    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Import panes", "", FILTER)
        for path in paths:
            try:
                self.add_image(Path(path).stem, load_image(path))
            except Exception as e:
                QMessageBox.warning(self, "Import failed", str(e))

    def add_image(self, name, im):
        if len(self.layers) >= 20:
            return
        mask = ImageOps.invert(im.convert("L"))
        mask = ImageOps.contain(mask, (480, 720))
        canvas = Image.new("L", (480, 720))
        canvas.paste(mask, ((480 - mask.width) // 2, (720 - mask.height) // 2))
        ink = Image.new("RGBA", canvas.size, (240, 218, 255, 0))
        ink.putalpha(canvas)
        self.layers.append((name, pixmap(ink)))
        self.refresh()

    def blank(self):
        self.add_image(
            f"Blank pane {len(self.layers)+1}", Image.new("RGB", (400, 600), "white")
        )

    def move(self, d):
        i = self.list.currentRow()
        j = i + d
        if 0 <= i < len(self.layers) and 0 <= j < len(self.layers):
            self.layers[i], self.layers[j] = self.layers[j], self.layers[i]
            self.refresh()
            self.list.setCurrentRow(j)

    def remove(self):
        i = self.list.currentRow()
        if 0 <= i < len(self.layers):
            self.layers.pop(i)
            self.refresh()

    def refresh(self):
        self.list.clear()
        self.list.addItems([name for name, _ in self.layers])
        self.refresh_preview()

    def refresh_preview(self, *args):
        self.preview.layers = self.layers
        self.preview.angle = self.angle.value()
        self.preview.spacing = self.spacing.value()
        self.preview.glow = self.glow.isChecked()
        self.preview.update()

    def export(self):
        p, _ = QFileDialog.getSaveFileName(
            self, "Save layer preview", "layers.png", "PNG (*.png)"
        )
        if p:
            self.preview.grab().save(p if p.endswith(".png") else p + ".png", "PNG")


class StarStrip(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(13)
        self.phase = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(65)

    def tick(self):
        self.phase = (self.phase + 1) % 360
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        w = self.width()
        p.fillRect(self.rect(), QColor("#1d0a28"))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, x in enumerate(range(4, w, 19)):
            wave = math.sin(x / 95 - self.phase * math.pi / 90)
            hue = int((302 + 27 * wave) % 360)
            spark = max(0, math.sin(i * 2.399 - self.phase * math.pi / 45)) ** 7
            glow = QColor.fromHsv(hue, 220, int(110 + 90 * (wave + 1) / 2 + 55 * spark))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow.darker(180))
            p.drawRoundedRect(QRectF(x - 1, 1, 16, 11), 3, 3)
            p.setBrush(glow)
            p.drawRoundedRect(QRectF(x, 2, 14, 7), 2, 2)
            p.setBrush(glow.lighter(155))
            p.drawRoundedRect(QRectF(x + 2, 3, 10, 2), 1, 1)


class Window(QMainWindow):
    def __init__(self, demo=True):
        super().__init__()
        self.setWindowTitle("Understudy — Technically Art")
        self.resize(1450, 860)
        self.setMinimumSize(1050, 650)
        self.setWindowIcon(QIcon(str(ASSETS / "logo.png")))
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        header = QFrame()
        header.setObjectName("header")
        h = QHBoxLayout(header)
        h.setContentsMargins(18, 9, 18, 9)
        h.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(
            QPixmap(str(ASSETS / "logo.png")).scaled(
                65,
                65,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        logo.setStyleSheet("background:transparent")
        h.addWidget(logo)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        brand.addWidget(label("UNDERSTUDY", "brand"))
        brand.addWidget(label("TECHNICALLY ART", "subtitle"))
        h.addLayout(brand)
        h.addSpacing(30)
        self.studio_button = button("The Studio", lambda: self.show_page(0))
        self.layer_button = button("Layer Lab", lambda: self.show_page(1))
        for b in (self.studio_button, self.layer_button):
            b.setCheckable(True)
            h.addWidget(b)
        h.addStretch()
        h.addWidget(label("●  LOCAL WORKSPACE"))
        h.addWidget(button("+ New project", self.new_project, True))
        v.addWidget(header)
        v.addWidget(StarStrip())
        self.stack = QStackedWidget()
        v.addWidget(self.stack, 1)
        page = QWidget()
        pv = QVBoxLayout(page)
        pv.setContentsMargins(12, 12, 12, 12)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        pv.addWidget(self.tabs)
        self.stack.addWidget(page)
        self.lab = LayerLab()
        self.stack.addWidget(self.lab)
        file = self.menuBar().addMenu("File")
        for title, shortcut, fn in [
            ("New project", "Ctrl+N", self.new_project),
            ("Open project", "Ctrl+O", self.open_project),
            ("Save project", "Ctrl+S", self.save_project),
            ("Save project as", "Ctrl+Shift+S", lambda: self.save_project(True)),
            ("Send current stencil to Layer Lab", "", self.send_layer),
        ]:
            action = QAction(title, self)
            action.triggered.connect(fn)
            if shortcut:
                action.setShortcut(shortcut)
            file.addAction(action)
        self.show_page(0)
        self.statusBar().showMessage(
            "Offline editing ready  •  Import generated artwork from Backstage"
        )
        if demo and all(
            (ASSETS / f).is_file() for f in ("demo_photo.webp", "demo_stencil.webp")
        ):
            self.demo()
        else:
            self.new_project()

    def show_page(self, i):
        self.stack.setCurrentIndex(i)
        self.studio_button.setChecked(i == 0)
        self.layer_button.setChecked(i == 1)

    def add_project(self, p):
        widget = Studio(p)
        idx = self.tabs.addTab(widget, p.name)
        self.tabs.setCurrentIndex(idx)
        widget.renamed.connect(
            lambda name: self.tabs.setTabText(self.tabs.indexOf(widget), name)
        )
        self.show_page(0)
        return widget

    def new_project(self):
        return self.add_project(Project())

    def demo(self):
        return self.add_project(
            Project(
                "Local demo",
                load_image(ASSETS / "demo_photo.webp"),
                load_image(ASSETS / "demo_stencil.webp"),
            )
        )

    def current(self):
        return self.tabs.currentWidget()

    def save_project(self, as_new=False):
        if self.stack.currentIndex() == 0 and self.current():
            self.current().save(as_new)

    def open_project(self):
        p, _ = QFileDialog.getOpenFileName(
            self, "Open project", "", "Understudy (*.understudy)"
        )
        if p:
            try:
                self.add_project(Project.read(p)).path = Path(p)
            except Exception as e:
                QMessageBox.warning(self, "Open failed", str(e))

    def send_layer(self):
        c = self.current()
        if c and c.preview is not None:
            self.lab.add_image(c.project.name, c.preview)
            self.show_page(1)

    def confirm(self, w):
        if not w.dirty:
            return True
        answer = QMessageBox.question(
            self,
            "Save project?",
            f"Save changes to {w.project.name}?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        return answer == QMessageBox.StandardButton.Discard or (
            answer == QMessageBox.StandardButton.Save and w.save()
        )

    def close_tab(self, i):
        w = self.tabs.widget(i)
        if self.confirm(w):
            self.tabs.removeTab(i)
            w.deleteLater()
            if not self.tabs.count():
                self.new_project()

    def closeEvent(self, e):
        for i in range(self.tabs.count()):
            if not self.confirm(self.tabs.widget(i)):
                e.ignore()
                return
        e.accept()


class Splash(QWidget):
    def __init__(self):
        super().__init__(
            None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.SplashScreen
        )
        self.setFixedSize(510, 370)
        v = QVBoxLayout(self)
        v.setContentsMargins(3, 12, 3, 3)
        v.addStretch()
        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(
            QPixmap(str(ASSETS / "logo.png")).scaled(
                220,
                220,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        v.addWidget(logo)
        t = label("U N D E R S T U D Y", "brand")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)
        sub = label("TECHNICALLY ART", "subtitle")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(sub)
        v.addStretch()
        v.addWidget(StarStrip())


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    app.setApplicationName("Understudy")
    if "--no-splash" in sys.argv:
        window = Window()
        window.show()
        return app.exec()
    splash = Splash()
    splash.show()
    window = Window()

    def finish():
        window.show()
        splash.close()

    QTimer.singleShot(1150, finish)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
