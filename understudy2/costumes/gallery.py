import threading
from pathlib import Path
from PySide6.QtCore import Qt, QRect, QSettings, QThread, Signal, QTimer, QStandardPaths
from PySide6.QtGui import (
    QColor,
    QImage,
    QPainter,
    QFont,
    QPixmap,
    QPen,
    QShortcut,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QFileDialog,
    QComboBox,
    QMessageBox,
    QApplication,
    QLineEdit,
    QToolTip,
    QWidget,
    QSplitter,
    QSizePolicy,
)
from .render import label


def tile(i):
    if i == 1:
        return QRect(54, 248, 484, 552)
    if i < 10:
        r, c = divmod(i - 2, 4)
        c += 2
    else:
        r, c = divmod(i - 10, 6)
        r += 2
    return QRect(54 + c * 250, 248 + r * 285, 234, 267)


def qt(im):
    return QImage(
        im.tobytes(), im.width, im.height, im.width * 3, QImage.Format.Format_RGB888
    ).copy()


def poster(images, title, mono):
    sheet = QImage(1600, 3200, QImage.Format.Format_RGB32)
    dark = "#123636"
    cream = "#fff5dc"
    rust = "#9e401d"
    gold = "#f3c267"
    sheet.fill(QColor(dark))
    p = QPainter(sheet)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    def box(x, y, w, h, c):
        p.fillRect(x, y, w, h, QColor(c))

    def text(x, y, w, h, t, size, col, serif=False, right=False):
        f = QFont("Georgia" if serif else "Arial")
        f.setPixelSize(size)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(col))
        p.drawText(
            QRect(x, y, w, h),
            Qt.AlignmentFlag.AlignVCenter
            | (Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft),
            t,
        )

    box(14, 14, 1572, 3172, cream)
    box(36, 36, 1528, 188, dark)
    text(
        66,
        49,
        1090,
        46,
        "U N D E R S T U D Y    /    A R T   &   S T E N C I L   S T U D I E S",
        20,
        gold,
    )
    name = " ".join(title.split()) or "Portrait"
    if len(name) > 14:
        name = name[:13] + "…"
    text(
        62,
        86,
        1160,
        123,
        name + ", 57 Ways",
        min(100, 1750 // (len(name) + 9)),
        cream,
        True,
    )
    text(
        1170,
        70,
        352,
        50,
        "STENCIL STUDIES" if mono else "PORTRAIT STUDIES",
        28,
        cream,
        right=True,
    )
    text(1170, 116, 352, 68, "VOL. 02" if mono else "VOL. 01", 46, gold, True, True)
    for i in range(1, 58):
        rect = tile(i)
        x, y, w, h = rect.getRect()
        tag = 61 if i == 1 else 37
        box(x - 2, y - 2, w + 4, h + 4, "#decda9")
        box(x, y, w, h, "#fffefa")
        img = images.get(-i if mono else i)
        if img is not None:
            dest = QRect(x, y, w, h - tag)
            p.save()
            p.setClipRect(dest)
            size = img.size().scaled(
                dest.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding
            )
            r = QRect(0, 0, size.width(), size.height())
            r.moveCenter(dest.center())
            p.drawImage(r, img)
            p.restore()
        else:
            text(
                x + w // 2 - 30,
                y + (h - tag) // 2 - 25,
                60,
                50,
                f"{i:02}",
                34,
                "#cfbea1",
            )
        y += h - tag
        code, name = label(-i if mono else i).split("  ", 1)
        box(x, y, w, tag, dark if i == 1 else cream)
        cw = (72 if mono else 56) if i == 1 else (49 if mono else 37)
        text(x + 5, y, cw, tag, code, 29 if i == 1 else 20, gold if i == 1 else rust)
        text(
            x + cw,
            y,
            w - cw,
            tag,
            name,
            min(38 if i == 1 else 23, int((w - cw - 4) * 1.65 / len(name))),
            cream if i == 1 else dark,
            i == 1,
        )
        if i == 1:
            text(x + 360, y, 110, tag, "FEATURE", 20, gold, right=True)
    text(58, 3119, 620, 48, "UNDERSTUDY   /   COSTUME DEPARTMENT", 25, dark)
    text(
        780, 3119, 757, 48, "ONE PORTRAIT  •  57 INTERPRETATIONS", 24, rust, right=True
    )
    p.end()
    return sheet


class Board(QLabel):
    picked = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.selected = 1
        self.mono = False

    def locate(self, event):
        if not getattr(self, "interactive", True):
            return 0
        pos = event.position() * (1600 / self.width())
        return next((i for i in range(1, 58) if tile(i).contains(pos.toPoint())), 0)

    def mousePressEvent(self, event):
        i = self.locate(event)
        if i:
            self.picked.emit(i)

    def mouseMoveEvent(self, event):
        i = self.locate(event)
        if i:
            QToolTip.showText(
                event.globalPosition().toPoint(), label(-i if self.mono else i), self
            )

    def paintEvent(self, e):
        super().paintEvent(e)
        if not getattr(self, "interactive", True):
            return
        p = QPainter(self)
        p.scale(self.width() / 1600, self.width() / 1600)
        p.setPen(QPen(QColor("#ff226f" if self.iced else "#018879"), 7))
        p.drawRect(tile(self.selected))
        p.end()


from PySide6.QtWidgets import (
    QCheckBox,
    QListWidget,
    QListWidgetItem,
    QSlider,
    QInputDialog,
    QSpinBox,
    QFormLayout,
    QFrame,
    QAbstractItemView,
)
from PySide6.QtCore import QSize
from concurrent.futures import ThreadPoolExecutor
from .wardrobe import Recipe, Wardrobe, replace
from .processing import Session, export
from .frame import frame


class Department(QDialog):
    def __init__(self, studio, photo, path=None):
        super().__init__(studio)
        self.studio = studio
        self.original = photo
        self.cutout = getattr(studio.project, "isolated_photo", None)
        self.source = photo
        self.iced = (
            QApplication.instance().property("understudy_theme") == "george_foreman"
        )
        self.setWindowTitle("Understudy   /   The Costume Department   •   2.0")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        area = studio.screen().availableGeometry()
        self.resize(min(1390, area.width() - 35), min(900, area.height() - 65))
        bg, card, hot = (
            ("#180c1b", "#32142f", "#ff60bb")
            if self.iced
            else ("#07191e", "#103238", "#62e1cc")
        )
        self.setStyleSheet(f"""
        QWidget{{color:#f8f0dc;background:{bg};font:13px 'Segoe UI';}}
        QLabel#mast{{font:bold 25px Georgia;color:#ffe09c}}
        QLabel#sub{{font:bold 12px 'Segoe UI';color:{hot};letter-spacing:1px}}
        QListWidget,QComboBox,QLineEdit,QSpinBox,QPushButton{{background:{card};border:1px solid #85785f;border-radius:5px;padding:6px}}
        QListWidget::item{{padding:5px}} QListWidget::item:selected,QPushButton:checked,QPushButton:hover{{background:{hot};color:#100c15}}
        QPushButton#use:enabled{{background:#ffd484;color:#17121a;font:bold 15px 'Segoe UI';padding:10px}}
        QPushButton:disabled{{color:#837a80}} QScrollArea{{border:none}}
        QCheckBox::indicator{{width:15px;height:15px;border:1px solid {hot};background:{card}}}
        QCheckBox::indicator:checked{{background:{hot}}}
        """)
        self.db = Wardrobe(
            path or Path.home() / ".understudy" / "costumes-v2.json",
            QSettings("Understudy", "Desktop").value("atlas57/stars", "").split(","),
        )
        self.pool = ThreadPoolExecutor(1)
        self.cancel = threading.Event()
        self.session = self.future = self.result = self.detail = None
        self.pending = None
        self.key = None
        self.error = None
        self.generation = 0
        self.session_needed = False
        self.progress = 0
        self.total = 0
        self.stage = ""
        self.cache = {}
        self.todo = []
        layout = QVBoxLayout(self)

        def row(parent):
            r = QHBoxLayout()
            parent.addLayout(r)
            return r

        def title(parent, s, kind="sub"):
            t = QLabel(s)
            t.setObjectName(kind)
            parent.addWidget(t)
            return t

        def btn(parent, name, fn):
            b = QPushButton(name)
            b.setAutoDefault(False)
            b.clicked.connect(lambda checked=False: fn())
            parent.addWidget(b)
            return b

        def combo(parent, items):
            box = QComboBox()
            box.addItems(items)
            parent.addWidget(box)
            return box

        header = row(layout)
        title(header, "The Costume Department", "mast")
        header.addStretch()
        title(header, "UNDERSTUDY    /    VOL. 02")
        self.body = QWidget()
        layout.addWidget(self.body, 1)
        split = QSplitter()
        QHBoxLayout(self.body).addWidget(split)

        def column(width):
            wid = QWidget()
            wid.setMinimumWidth(width)
            split.addWidget(wid)
            col = QVBoxLayout(wid)
            col.setContentsMargins(4, 3, 4, 3)
            return col

        left = column(205)
        center = column(255)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        split.addWidget(scroll)
        scroll.setMinimumWidth(246)
        opts = QWidget()
        scroll.setWidget(opts)
        right = QVBoxLayout(opts)
        split.setSizes([245, 640, 292])
        title(left, "01    /    WARDROBE")
        self.group = combo(left, [])
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a costume…")
        left.addWidget(self.search)
        self.list = QListWidget()
        left.addWidget(self.list, 1)
        self.favorite = btn(left, "Favorite", self.star)
        line = row(left)
        btn(line, "Duplicate", self.duplicate)
        btn(line, "Remove", self.remove)
        btn(left, "Restore hidden originals", self.restore)
        line = row(left)
        btn(line, "Import", self.load)
        btn(line, "Export list", self.save_list)
        self.board = Board()
        self.board.iced = self.iced
        self.board.picked.connect(self.pick_tile)
        self.view = combo(
            center,
            [
                "Original Banjo poster",
                "My portrait proofs",
                "My stencil proofs",
                "Selected print",
                "Source photograph",
            ],
        )
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setWidget(self.board)
        center.addWidget(self.scroll, 1)
        bar = row(center)
        self.zoom = combo(bar, ["Fit", "Fit width", "150%", "200%"])
        self.sheet = btn(bar, "Poster", self.save_poster)
        self.batch = btn(bar, "Prints ZIP", self.batch_export)
        title(right, "02    /    SOURCE")
        self.isolate = QCheckBox("AI background removal")
        right.addWidget(self.isolate)
        self.fit = QCheckBox("Fit subject to frame")
        self.fit.setChecked(True)
        right.addWidget(self.fit)
        line = row(right)
        btn(line, "Crop", self.crop)
        btn(line, "Reset frame", self.reset)
        self.source_note = QLabel("Original photo")
        self.source_note.setWordWrap(True)
        right.addWidget(self.source_note)
        title(right, "03    /    ALTERATIONS")
        self.heading = QLabel()
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.heading.setWordWrap(True)
        right.addWidget(self.heading)
        self.base = combo(
            right, [label(i) for i in range(1, 58)] + [label(-i) for i in range(1, 58)]
        )
        self.mode = combo(right, ["Artistic", "Stencil"])
        self.fields = {}
        form = QFormLayout()
        right.addLayout(form)
        for name, cap, lo, hi in [
            ("ink", "Ink threshold", 1, 254),
            ("weight", "Line weight", -3, 3),
            ("contrast", "Contrast", 25, 220),
            ("detail", "Detail", 0, 100),
        ]:
            spin = QSpinBox()
            spin.setRange(lo, hi)
            form.addRow(cap, spin)
            self.fields[name] = spin
            spin.valueChanged.connect(self.alter)
        self.inverse = QCheckBox("Invert")
        right.addWidget(self.inverse)
        self.preview = QLabel("Choose a style")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(125)
        self.preview.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding
        )
        right.addWidget(self.preview, 1)
        self.big = btn(
            right, "Inspect full print", lambda: self.view.setCurrentIndex(3)
        )
        self.save = btn(right, "Save alterations", self.update_recipe)
        btn(right, "Create a costume…", self.create)
        self.png = btn(right, "Save print PNG", self.save_print)
        self.use = btn(center, "Use in Studio", self.apply)
        self.use.setObjectName("use")
        bottom = row(layout)
        self.status = QLabel()
        bottom.addWidget(self.status, 1)
        self.abort = btn(bottom, "Cancel export", self.cancel.set)
        self.abort.hide()
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.tick)
        self.reload()
        self.group.currentIndexChanged.connect(self.populate)
        self.search.textChanged.connect(self.populate)
        self.list.currentRowChanged.connect(self.select)
        self.view.currentIndexChanged.connect(self.board_change)
        self.zoom.currentIndexChanged.connect(self.redraw)
        split.splitterMoved.connect(self.redraw)
        self.mode.currentIndexChanged.connect(self.alter)
        self.base.currentIndexChanged.connect(self.alter)
        self.inverse.toggled.connect(self.alter)
        self.fit.toggled.connect(self.rebuild)
        self.isolate.toggled.connect(self.reset)
        self.isolate.setChecked(True)
        self.timer.start()

    def reset(self, *args):
        if self.isolate.isChecked() and self.cutout is None:
            try:
                from ..background_eraser import BackgroundDialog

                dlg = BackgroundDialog(self, self.original)
                dlg.exec()
                self.cutout = dlg.result_image
                if self.cutout is None and dlg.failure:
                    raise RuntimeError(dlg.failure)
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    "Subject isolation unavailable",
                    str(exc) + "\nContinuing with your original photo.",
                )
            if self.cutout is None:
                self.isolate.setChecked(False)
                return
        self.source = self.cutout if self.isolate.isChecked() else self.original
        self.fit.setEnabled(self.isolate.isChecked())
        self.source_note.setText(
            "Subject isolated locally"
            if self.isolate.isChecked()
            else "Using the full photograph"
        )
        self.rebuild()

    def crop(self):
        im = frame(self, self.source, qt)
        if im is not None:
            self.source = im
            self.rebuild()

    def rebuild(self, *args):
        self.generation += 1
        self.cache.clear()
        self.session_needed = True
        self.invalidate()
        self.board_change()

    def reload(self, key=None):
        self.group.blockSignals(True)
        self.group.clear()
        self.group.addItems(
            [
                "All costumes",
                "★ Favorites",
                "My Wardrobe",
                "Portrait studies",
                "Engraving",
            ]
            + sorted(
                {
                    r.collection
                    for k, r in self.db.items.items()
                    if k not in self.db.defaults and r.collection != "My Wardrobe"
                }
            )
        )
        self.group.blockSignals(False)
        self.search.clear()
        self.populate()
        if key in self.ids:
            self.list.setCurrentRow(self.ids.index(key))

    def populate(self, *args):
        g = self.group.currentIndex()
        query = self.search.text().casefold()
        self.ids = []
        self.list.blockSignals(True)
        self.list.clear()
        for k, r in self.db.items.items():
            if k in self.db.hidden:
                continue
            if g == 1 and k not in self.db.stars or g == 2 and k in self.db.defaults:
                continue
            if g >= 3 and self.group.currentText() != r.collection:
                continue
            text = label(r.base) if k in self.db.defaults else r.name
            if query not in (text + " " + r.collection).casefold():
                continue
            self.ids.append(k)
            self.list.addItem(("★ " if k in self.db.stars else "") + text)
        self.list.setCurrentRow(self.ids.index(self.key) if self.key in self.ids else 0)
        self.list.blockSignals(False)
        self.select(self.list.currentRow())
        self.batch.setText(f"ZIP · {len(self.ids)}")

    def select(self, j):
        self.key = self.ids[j] if j >= 0 else None
        self.loading = True
        if self.key:
            r = self.db.items[self.key]
            self.heading.setText(r.name)
            self.base.setCurrentIndex(r.base - 1 if r.base > 0 else 56 - r.base)
            self.mode.setCurrentText(r.mode)
            self.inverse.setChecked(r.inverse)
            for name, w in self.fields.items():
                w.setValue(getattr(r, name))
            self.favorite.setText(
                "★ Remove favorite" if self.key in self.db.stars else "☆ Favorite"
            )
            if self.view.currentIndex() < 3 and self.key in self.db.defaults:
                self.board.selected = abs(r.base)
                self.board.update()
        else:
            self.heading.setText("No matching costumes")
        self.save.setEnabled(bool(self.key and self.key not in self.db.defaults))
        self.loading = False
        self.alter()

    def recipe(self):
        j = self.base.currentIndex()
        return replace(
            self.db.items[self.key],
            base=j + 1 if j < 57 else 56 - j,
            mode=self.mode.currentText(),
            inverse=self.inverse.isChecked(),
            **{k: w.value() for k, w in self.fields.items()},
        )

    def alter(self, *args):
        if self.loading:
            return
        for k in ("weight", "ink"):
            self.fields[k].setEnabled(self.mode.currentIndex() == 1)
        self.invalidate()
        if self.view.currentIndex() == 3:
            self.redraw()

    def invalidate(self):
        self.result = self.detail = None
        self.error = None
        self.preview.setText("Rendering…" if self.key else "No selection")
        self.pending = self.recipe() if self.key else None
        self.use.setEnabled(False)
        self.png.setEnabled(False)

    def star(self):
        if self.key:
            self.db.stars.symmetric_difference_update({self.key})
            self.db.save()
            if self.group.currentIndex() == 1:
                self.populate()
            else:
                self.favorite.setText(
                    "★ Remove favorite" if self.key in self.db.stars else "☆ Favorite"
                )
                self.list.currentItem().setText(
                    ("★ " if self.key in self.db.stars else "")
                    + (
                        label(self.recipe().base)
                        if self.key in self.db.defaults
                        else self.recipe().name
                    )
                )

    def remove(self):
        if not self.key:
            return
        action = "Hide" if self.key in self.db.defaults else "Delete"
        if (
            QMessageBox.question(
                self, action, action + " " + self.db.items[self.key].name + "?"
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.db.remove(self.key)
            self.populate()
            self.board_change()

    def restore(self):
        self.db.hidden.clear()
        self.db.save()
        self.reload()
        self.board_change()

    def duplicate(self):
        if self.key:
            self.reload(
                self.db.put(
                    replace(
                        self.recipe(),
                        name=self.recipe().name[:73] + " copy",
                        collection="My Wardrobe",
                    )
                )
            )

    def create(self):
        if not self.key:
            return
        r = self.recipe()
        name, ok = QInputDialog.getText(
            self, "Create a costume", "Name", text=r.name + " custom"
        )
        if not ok:
            return
        group, ok = QInputDialog.getText(
            self, "Collection", "Collection name", text="My Wardrobe"
        )
        if ok:
            try:
                self.reload(
                    self.db.put(replace(r, name=name.strip(), collection=group.strip()))
                )
            except ValueError as exc:
                QMessageBox.warning(self, "Recipe", str(exc))

    def update_recipe(self):
        if self.key and self.key not in self.db.defaults:
            r = self.recipe()
            name, ok = QInputDialog.getText(
                self, "Save alterations", "Name", text=r.name
            )
            if not ok:
                return
            group, ok = QInputDialog.getText(
                self, "Save alterations", "Collection", text=r.collection
            )
            if not ok:
                return
            try:
                self.reload(
                    self.db.put(
                        replace(r, name=name.strip(), collection=group.strip()),
                        self.key,
                    )
                )
            except ValueError as exc:
                QMessageBox.warning(self, "Recipe", str(exc))

    def load(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import wardrobe", "", "Recipes (*.json)"
        )
        if path:
            try:
                self.reload(self.db.load(path))
            except Exception as exc:
                QMessageBox.warning(self, "Import failed", str(exc))

    def save_list(self):
        if not self.ids:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export visible recipes", "Wardrobe.json", "Recipes (*.json)"
        )
        if path:
            self.db.export(path, self.ids)

    def pick_tile(self, i):
        if self.view.currentIndex() > 2:
            return
        key = str(-i if self.view.currentIndex() == 2 else i)
        if key in self.db.hidden:
            self.status.setText("Hidden style. Restore hidden originals to use it.")
            return
        self.reload(key)

    def board_change(self, *args):
        j = self.view.currentIndex()
        self.board.mono = j == 2
        self.todo = (
            [
                i * (-1 if j == 2 else 1)
                for i in range(1, 58)
                if str(i * (-1 if j == 2 else 1)) not in self.db.hidden
            ]
            if j in (1, 2)
            else []
        )
        if j == 0:
            from PIL import Image

            with Image.open(Path(__file__).with_name("banjo.webp")) as im:
                self.sheet_image = qt(im.convert("RGB"))
        if j == 4:
            im = self.original.copy()
            im.thumbnail((2000, 2000))
            self.sheet_image = qt(im.convert("RGB"))
        self.refresh_sheet()

    def refresh_sheet(self):
        j = self.view.currentIndex()
        if j in (1, 2):
            self.sheet_image = poster(
                {k: v for k, v in self.cache.items() if str(k) not in self.db.hidden},
                self.studio.project.name,
                j == 2,
            )
        self.sheet.setEnabled(
            j == 0 or j in (1, 2) and all(i in self.cache for i in self.todo)
        )
        self.redraw()

    def redraw(self, *args):
        if not hasattr(self, "sheet_image"):
            return
        j = self.view.currentIndex()
        self.board.interactive = j < 3
        img = self.detail if j == 3 else self.sheet_image
        if img is None:
            self.board.clear()
            return
        vp = self.scroll.viewport()
        ratio = img.width() / img.height()
        w = max(
            1,
            int(
                [
                    min(vp.width() - 3, (vp.height() - 3) * ratio),
                    vp.width() - 18,
                    vp.width() * 1.5,
                    vp.width() * 2,
                ][self.zoom.currentIndex()]
            ),
        )
        pix = QPixmap.fromImage(img).scaledToWidth(
            w, Qt.TransformationMode.SmoothTransformation
        )
        self.board.setFixedSize(pix.size())
        self.board.setPixmap(pix)
        if self.detail is not None:
            self.preview.setPixmap(
                QPixmap.fromImage(self.detail).scaled(
                    self.preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.redraw)

    def submit(self, stage, item, fn, *args):
        self.stage = stage
        self.item = item
        self.token = self.generation
        self.future = self.pool.submit(fn, *args)

    def batch_export(self):
        if not self.ids or self.session is None or self.session_needed:
            self.status.setText("Choose a costume and wait for its preview first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export visible costumes", "Costumes.zip", "ZIP (*.zip)"
        )
        if not path:
            return
        self.body.setEnabled(False)
        self.abort.show()
        self.cancel.clear()
        self.progress = 0
        self.total = len(self.ids)
        self.batch_request = (
            [self.recipe() if k == self.key else self.db.items[k] for k in self.ids],
            path,
        )

    def tick(self):
        if self.future:
            if not self.future.done():
                if self.stage == "batch":
                    self.status.setText(f"Exporting {self.progress} / {self.total}")
                return
            job = self.future
            self.future = None
            try:
                value = job.result()
                if self.stage == "init":
                    self.session = value
                elif self.stage == "batch":
                    self.status.setText(value)
                elif self.token == self.generation:
                    if self.stage == "full" and self.key and self.recipe() == self.item:
                        self.result = value
                        self.detail = qt(value)
                        self.redraw()
                        self.use.setEnabled(True)
                        self.png.setEnabled(True)
                        self.status.setText(
                            f"{value.width} × {value.height}   •   {self.item.mode}   •   {self.item.name}"
                        )
                    elif self.stage == "thumb":
                        self.cache[self.item] = qt(value)
                        if self.view.currentIndex() in (1, 2):
                            self.refresh_sheet()
            except Exception as exc:
                self.status.setText(str(exc))
                self.error = exc
            finally:
                if self.stage == "batch":
                    self.body.setEnabled(True)
                    self.abort.hide()
        if self.session_needed:
            self.session_needed = False
            old = self.session
            self.session = None
            if old:
                old.close()
            self.submit("init", None, Session, self.source, self.fit.isChecked())
            return
        if not self.session:
            return
        if getattr(self, "batch_request", None):
            recipes, path = self.batch_request
            self.batch_request = None
            self.submit(
                "batch",
                None,
                export,
                self.session,
                recipes,
                path,
                lambda n: setattr(self, "progress", n),
                self.cancel,
            )
        elif self.pending:
            r = self.pending
            self.pending = None
            self.submit("full", r, self.session.render, r)
        elif not self.error:
            for i in self.todo:
                if i not in self.cache:
                    self.status.setText(
                        f"Building proof sheet  ·  {sum(k in self.cache for k in self.todo)} / {len(self.todo)}"
                    )
                    self.submit(
                        "thumb", i, self.session.render, self.db.defaults[str(i)], True
                    )
                    break
            else:
                if self.todo:
                    self.status.setText("Proof sheet ready")
                    self.todo = []

    def save_poster(self):
        self.save_image(self.sheet_image, "Style-atlas")

    def save_print(self):
        self.save_image(self.detail, "Print")

    def save_image(self, image, name):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save print", name + ".png", "PNG (*.png)"
        )
        if path:
            self.status.setText(
                "Saved " + path if image.save(path, "PNG") else "Could not write PNG"
            )

    def apply(self):
        if self.result is None:
            return
        s = self.studio
        s.project.change(self.result.copy())
        s.dirty = True
        s.reset_controls()
        s.sync()
        self.accept()

    def shutdown(self):
        self.timer.stop()
        self.cancel.set()
        self.pool.shutdown(wait=True)
        if self.future and self.stage == "init" and not self.future.exception():
            self.future.result().close()
        if self.session:
            self.session.close()


def show(studio):
    if studio.project.photo is None:
        studio.pick("photo")
    if studio.project.photo is None:
        return
    from .designer import Designer

    ai = Designer(studio)
    try:
        ai.exec()
    finally:
        ai.deleteLater()
    if not ai.tools:
        return
    d = Department(studio, studio.project.photo)
    try:
        d.exec()
    finally:
        d.shutdown()
        d.deleteLater()


# COSTUME_DEPARTMENT_4_ENTRY
_wardrobe4_legacy_show = show
def show(studio):
    if studio.project.photo is None:
        studio.pick("photo")
    if studio.project.photo is None:
        return
    from .wardrobe4_ui import Designer
    dialog = Designer(studio)
    try:
        dialog.exec()
        tools = dialog.tools
    finally:
        dialog.deleteLater()
    if tools:
        # Invoke the existing quick-filter Department directly, not a legacy
        # show() that may itself redirect to Designer.
        legacy = Department(studio, studio.project.photo)
        try:
            legacy.exec()
        finally:
            legacy.shutdown()
            legacy.deleteLater()


# UNDERSTUDY_57_BABIES_INTEGRATED
_57babies_legacy_show = show
def show(studio):
    from ..babies57.embedded import open_window
    return open_window(studio, _57babies_legacy_show)
