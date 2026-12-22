from pathlib import Path
import math
import ctypes
from pathlib import Path
from PySide6.QtGui import QIcon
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
from .backstage_bridge import generate_for_studio
from .stencil_lab_ui import open_lab
from .background_eraser import add_eraser_buttons, sync_eraser
from .refine_ui import add_tools, connect_size

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
FILTER = "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)"
from .themes.art_deco import STYLE
from .themes.appearance import (ThemedPanel as DecoPanel, ThemedMarquee as Marquee,
    restore_theme, install_appearance, is_foreman, loading_widgets)


from .themes.iced_studio import (build_iced_studio, update_glass, open_backstage, open_gallery, open_report, open_settings)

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
    p = DecoPanel()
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
            t.setDefaultTextColor(QColor("#B8D4DA"))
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
        self.iced_glass = self.iced_stack = None
        self._build_layout()

    def _build_layout(self):
        self._built_iced = is_foreman()
        self.iced_glass = self.iced_stack = None
        if self._built_iced:
            build_iced_studio(self, Canvas, panel, label, button)
            connect_size(self)
            self.sync()
            return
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
        from .costumes.gallery import show as dress
        left.addWidget(button("Costume Department", lambda: dress(self), True))
        left.addWidget(button("Import stencil", lambda: self.pick("stencil"), True))
        add_eraser_buttons(self, left, button)
        add_tools(self, left, button)
        from .opening_night.ui import open_finish
        left.addWidget(button("Finishing Room", lambda: open_finish(self.window())))
        left.addWidget(button("Copy photo to editor", self.copy_photo))
        left.addWidget(button("Generate stencil", lambda: open_lab(self), True))
        left.addWidget(button("Quick generation / Portrait Lab", lambda: generate_for_studio(self)))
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
        connect_size(self)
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

    def refresh_iced_layout(self):
        if self._built_iced == is_foreman():
            return
        values = {k: v.value() for k, v in self.sliders.items()}
        threshold = self.binary.isChecked()
        dimensions = self.sizebox.currentText()
        dirty = self.dirty
        old = QWidget()
        old.setLayout(self.layout())
        old.hide()
        old.deleteLater()
        self._build_layout()
        self.sizebox.setCurrentText(dimensions)
        for key, value in values.items():
            self.sliders[key].blockSignals(True)
            self.sliders[key].setValue(value)
            self.sliders[key].blockSignals(False)
            self.slider_labels[key].setText(str(value))
        self.binary.blockSignals(True)
        self.binary.setChecked(threshold)
        self.binary.blockSignals(False)
        self.dirty = dirty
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
                self.project.set_photo(im)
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
        self.project.change(self.project.generation_photo())
        self.dirty = True
        self.reset_controls()
        self.sync()

    def sync(self):
        self.cutout_tool.setEnabled(self.project.photo is not None)
        sync_eraser(self)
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
        self.ink_tool.setEnabled(self.preview is not None)
        self.result.set_image(self.preview)
        update_glass(self)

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
        p.fillRect(self.rect(), QColor("#101418"))
        n = len(self.layers)
        if not n:
            p.setPen(QColor("#B8D4DA"))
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
        p.setBrush(QColor("#43311C"))
        p.setPen(QPen(QColor("#BE9659"), 2))
        p.drawPolygon(base)
        for i in reversed(range(n)):
            im = self.layers[i][1]
            x0 = x + i * dx
            y0 = y + i * dy
            p.save()
            p.translate(x0, y0)
            p.shear(0, slant / (w or 1))
            p.setBrush(QColor(38, 175, 194, 20))
            p.setPen(QPen(QColor(99, 225, 235, 130), 1.2))
            p.drawRect(QRectF(0, 0, w, h))
            p.drawPixmap(QRectF(0, 0, w, h), im, QRectF(im.rect()))
            if self.glow:
                p.setPen(QPen(QColor("#3CF5DC"), 2))
                p.drawLine(QPointF(0, h), QPointF(w, h))
            p.restore()
        p.setPen(QColor("#FFE2A1"))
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
        ink = Image.new("RGBA", canvas.size, (232, 255, 252, 0))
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


class Window(QMainWindow):
    def __init__(self, demo=True):
        super().__init__()
        self.setWindowTitle("Understudy 5.0 · Opening Night")
        self.resize(1450, 860)
        self.setMinimumSize(1050, 650)
        self.setWindowIcon(QIcon(str(ASSETS / "understudy.ico")))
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
        self.brand_logo = logo
        h.addWidget(logo)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        self.brand_title = label("UNDERSTUDY", "brand")
        self.brand_subtitle = label("TECHNICALLY ART", "subtitle")
        self.brand_wordmark = QLabel()
        self.brand_wordmark.hide()
        brand.addWidget(self.brand_title)
        brand.addWidget(self.brand_subtitle)
        brand.addWidget(self.brand_wordmark)
        h.addLayout(brand)
        h.addSpacing(30)
        self.studio_button = button("The Studio", lambda: self.show_page(0))
        self.layer_button = button("Layer Lab", lambda: self.show_page(1))
        from .opening_night.ui import open_queue, director
        self.batch_button = button("Batch", lambda: open_queue(self))
        self.gallery_button = button("Gallery", lambda: open_gallery(self))
        self.dean_button = button("The Director", lambda: director(self))
        self.settings_button = button("Settings", lambda: open_settings(self, self.settings_button))
        self.iced_nav = [self.batch_button, self.gallery_button, self.dean_button, self.settings_button]
        self.studio_button.setCheckable(True)
        self.layer_button.setCheckable(True)
        for b in (self.studio_button, self.batch_button, self.layer_button, self.gallery_button, self.dean_button, self.settings_button):
            h.addWidget(b)
        h.addStretch()
        self.iced_header_layout = h
        self.local_label = label("●  LOCAL WORKSPACE")
        h.addWidget(self.local_label)
        self.new_button = button("+ New project", self.new_project, True)
        h.addWidget(self.new_button)
        # TRAP_BARBIE_BANNER
        from .themes.trap_banner import TrapBanner
        self.trap_banner = TrapBanner()
        v.addWidget(self.trap_banner)
        v.addWidget(header)
        v.addWidget(Marquee())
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
        install_appearance(self)
        from .private_tutor import install_tutor
        install_tutor(self)
        from .opening_night.ui import install as install_opening_night
        install_opening_night(self)
        self.refresh_iced_layout()
        self.show_page(0)
        self.statusBar().showMessage(
            "Offline workspace  •  Generate with local Backstage / ComfyUI"
        )
        if demo and all(
            (ASSETS / f).is_file() for f in ("demo_photo.webp", "demo_stencil.webp")
        ):
            self.demo()
        else:
            self.new_project()

    def refresh_iced_layout(self):
        if not hasattr(self, "tabs"):
            return
        iced = is_foreman()
        self.brand_logo.setPixmap(QPixmap(str(ASSETS/"logo.png")).scaled(
            100 if iced else 65, 100 if iced else 65,
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        mark = Path(__file__).parent/"themes"/"graphics"/"wordmark.png"
        has_mark = iced and mark.is_file()
        self.trap_banner.setVisible(iced)
        self.brand_logo.setVisible(not iced)
        self.brand_wordmark.setVisible(False)
        self.brand_title.setVisible(not has_mark)
        self.brand_subtitle.setVisible(not has_mark)
        if has_mark:
            self.brand_wordmark.setPixmap(QPixmap(str(mark)).scaled(320,106,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        self.studio_button.setText("◆\nStudio" if iced else "The Studio")
        self.layer_button.setText("▣\nLayer Lab" if iced else "Layer Lab")
        for b, title in zip(self.iced_nav, ("▤\nBatch","▧\nGallery","✓\nThe Director","⚙\nSettings")):
            b.setVisible(iced)
            b.setText(title)
        for b in [self.studio_button,self.layer_button,*self.iced_nav]:
            b.setObjectName("nav" if iced else "")
            b.style().unpolish(b)
            b.style().polish(b)
            b.setMinimumHeight(68 if iced else 34)
        for b in [self.studio_button,self.layer_button,*self.iced_nav]:
            self.iced_header_layout.setStretchFactor(b, 1 if iced else 0)
        for i in range(self.iced_header_layout.count()):
            if self.iced_header_layout.itemAt(i).spacerItem() is not None:
                self.iced_header_layout.setStretch(i, 0 if iced else 1)
        self.local_label.setVisible(not iced)
        self.new_button.setText("+" if iced else "+ New project")
        self.new_button.setToolTip("New project")
        for i in range(self.tabs.count()):
            self.tabs.widget(i).refresh_iced_layout()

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
        self.setFixedSize(690, 545) if is_foreman() else self.setFixedSize(510, 370)
        v = QVBoxLayout(self)
        v.setContentsMargins(3, 12, 3, 3)
        v.addStretch()
        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(
            QPixmap(str(ASSETS / "logo.png")).scaled(
                132 if is_foreman() else 220,
                132 if is_foreman() else 220,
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
        self.grill = loading_widgets(v) if is_foreman() else None
        v.addStretch()
        v.addWidget(Marquee())


def main():
    # Understudy Windows icon
    import ctypes
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Understudy.TechnicallyArt.Desktop"
        )
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ASSETS / "understudy.ico")))
    app.setApplicationName("Understudy")
    restore_theme(app)
    if "--george-foreman" in sys.argv or "--trap-barbie" in sys.argv:
        from .themes.appearance import apply_theme, settings
        apply_theme(app, "george_foreman", settings())
    if "--no-splash" in sys.argv:
        window = Window()
        window.show()
        return app.exec()
    splash = Splash()
    splash.show()
    window = Window()
    if splash.grill is not None:
        splash.grill.setValue(100)

    def finish():
        window.show()
        splash.close()

    QTimer.singleShot(2100 if is_foreman() else 1150, finish)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
