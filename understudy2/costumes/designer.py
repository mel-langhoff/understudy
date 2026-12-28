"""Local generative front door. Only the supplied source and explicit reference reach FLUX."""

from pathlib import Path
import secrets, json, tempfile
from .takes import Archive, read
from .direction import FREEDOM, IDENTITY, atlas_image, atlas_id
from PySide6.QtWidgets import QInputDialog, QSpinBox
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PIL import ImageOps
from PIL import Image
from PySide6.QtCore import Qt, QSettings, QTimer
from PySide6.QtGui import QPixmap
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
    QPlainTextEdit,
    QCheckBox,
    QSplitter,
    QWidget,
    QSizePolicy,
)
from .gallery import Board, qt
from .wardrobe import Wardrobe, write
from .render import label
from .direction import compose, prepare_source
from .frame import frame


class Designer(QDialog):
    def __init__(self, studio, home=None):
        super().__init__(studio)
        self.studio = studio
        self.original = studio.project.photo.copy()
        self.cutout = getattr(studio.project, "isolated_photo", None)
        self.source = self.original
        self.ref = None
        self.output = None
        self.loaded = None
        self.tools = False
        self.home = Path(home or Path.home() / ".understudy")
        self.archive = Archive(self.home, self.original)
        self.history = self.archive.list()
        self.db = Wardrobe(
            self.home / "costumes-v2.json",
            QSettings("Understudy", "Desktop").value("atlas57/stars", "").split(","),
        )
        self.drafts = self.home / "art-direction.json"
        self.notes = (
            json.loads(self.drafts.read_text("utf8")) if self.drafts.exists() else {}
        )
        self.keys = [k for k in self.db.items if k not in self.db.hidden]
        self.setWindowTitle("Understudy   /   Costume Department   •   AI Studio")
        screen = studio.screen().availableGeometry()
        self.resize(min(1260, screen.width() - 32), min(860, screen.height() - 60))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        iced = QApplication.instance().property("understudy_theme") == "george_foreman"
        bg, card, hot = (
            ("#190b1b", "#36132f", "#ff62bf")
            if iced
            else ("#06181e", "#103139", "#6ce1cd")
        )
        self.setStyleSheet(f"""
        QWidget{{background:{bg};color:#fff4de;font:14px 'Segoe UI'}}
        QLabel#brand{{font:bold 26px Georgia;color:#ffda92}}
        QLabel#cap{{color:{hot};font:bold 12px 'Segoe UI';letter-spacing:1px}}
        QPushButton,QComboBox,QPlainTextEdit,QLineEdit{{padding:7px;background:{card};border:1px solid #987950;border-radius:6px}}
        QPushButton:hover{{border-color:{hot};color:{hot}}}
        QPushButton:disabled{{color:#938c90}}
        QPushButton#go{{background:#ffd585;color:#1d1421;font:bold 16px 'Segoe UI';padding:11px}}
        QScrollArea{{border:none}}
        """)
        outer = QVBoxLayout(self)

        def row(col):
            r = QHBoxLayout()
            col.addLayout(r)
            return r

        def title(col, s, kind="cap"):
            t = QLabel(s)
            t.setObjectName(kind)
            col.addWidget(t)
            return t

        def btn(col, s, fn):
            b = QPushButton(s)
            b.setAutoDefault(False)
            b.clicked.connect(lambda checked=False: fn())
            col.addWidget(b)
            return b

        def combo(col, items):
            c = QComboBox()
            c.addItems(items)
            c.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            c.setMinimumContentsLength(8)
            col.addWidget(c)
            return c

        head = row(outer)
        title(head, "The Costume Department   /   Opening Night", "brand")
        head.addStretch()
        btn(head, "Wardrobe & quick filters", self.open_tools)
        split = QSplitter()
        outer.addWidget(split, 1)
        left = QWidget()
        split.addWidget(left)
        view = QVBoxLayout(left)
        bar = row(view)
        self.view = combo(bar, ["Selected photo", "Banjo, 57 Ways"])
        self.compare = combo(
            bar, ["Artwork", "Source + take", "Previous + take", "Raw + finished"]
        )
        self.compare.currentIndexChanged.connect(self.redraw)
        self.zoom = combo(bar, ["Fit", "Fill width", "150%", "200%"])
        self.stage = QScrollArea()
        self.stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        view.addWidget(self.stage, 1)
        self.panel = Board()
        self.panel.iced = iced
        self.panel.interactive = False
        self.stage.setWidget(self.panel)
        with Image.open(Path(__file__).with_name("banjo.webp")) as image:
            self.poster = qt(image.convert("RGB"))
        self.caption = QLabel()
        self.caption.setWordWrap(True)
        self.caption.setTextFormat(Qt.TextFormat.PlainText)
        view.addWidget(self.caption)
        bottom = row(view)
        self.save = btn(bottom, "Save PNG", self.download)
        self.apply = btn(bottom, "Use in Studio", self.commit)
        self.refine = btn(bottom, "Refine This Take", self.refine_take)
        extra = row(view)
        self.info = btn(extra, "Take details", self.details)
        self.adjust_ink = btn(extra, "Adjust ink locally", self.local_ink)
        self.raw_save = btn(extra, "Save raw PNG", self.download_raw)
        self.folder = btn(head, "History folder", self.open_folder)
        for idx, (_, data) in enumerate(self.history, 1):
            self.view.addItem(f"Take {idx} · {data['style']}")
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setMinimumWidth(324)
        split.addWidget(sc)
        box = QWidget()
        sc.setWidget(box)
        form = QVBoxLayout(box)
        title(form, "01    /    SUBJECT")
        self.remove = QCheckBox("Remove background with local AI")
        if self.cutout is not None and studio.project.use_isolated:
            self.remove.setChecked(True)
            self.source = self.cutout
        form.addWidget(self.remove)
        self.fit = QCheckBox("Frame isolated subject")
        self.fit.setChecked(True)
        form.addWidget(self.fit)
        pair = row(form)
        btn(pair, "Crop", self.crop)
        btn(pair, "Reset crop", self.reset)
        title(form, "02    /    ART DIRECTION")
        self.style = combo(
            form,
            [
                (
                    label(int(k))
                    if k in self.db.defaults
                    else "Custom · " + self.db.items[k].name
                )
                for k in self.keys
            ],
        )
        self.mode = combo(form, ["Artistic", "Stencil"])
        title(form, "TRANSFORMATION")
        self.freedom = combo(form, list(FREEDOM))
        self.freedom.setCurrentText("Illustrative")
        title(form, "IDENTITY PRESERVATION")
        self.identity = combo(form, list(IDENTITY))
        self.ink = QSpinBox()
        self.ink.setRange(1, 254)
        self.ink.setValue(128)
        self.ink.setPrefix("Stencil ink threshold   ")
        form.addWidget(self.ink)
        self.mode.currentTextChanged.connect(
            lambda m: self.ink.setVisible(m == "Stencil")
        )
        self.ink.setVisible(self.mode.currentText() == "Stencil")
        self.custom = QCheckBox("Use my direction instead of the preset")
        form.addWidget(self.custom)
        self.prompt = QPlainTextEdit()
        self.prompt.setFixedHeight(108)
        self.prompt.setPlaceholderText(
            "Make an Art Nouveau portrait of Biggie Smalls. Keep the tilted crown and full chin. Weave gold irises into the arch."
        )
        form.addWidget(self.prompt)
        pair = row(form)
        btn(pair, "Remember notes", self.remember)
        btn(pair, "View prompt", self.inspect)
        pair = row(form)
        btn(pair, "Style image…", self.reference)
        btn(pair, "Clear", lambda: self.set_ref(None))
        self.atlas = QCheckBox("Send Banjo style image (optional)")
        self.atlas.setToolTip("Off by default: use the style direction and palette only. A visual reference can leak its composition into a result.")
        form.addWidget(self.atlas)
        self.atlas.toggled.connect(self.choose_atlas)
        self.swatch = QLabel()
        form.addWidget(self.swatch)
        self.guide = QLabel("Optional • style only")
        self.guide.setWordWrap(True)
        self.guide.setTextFormat(Qt.TextFormat.PlainText)
        form.addWidget(self.guide)
        title(form, "03    /    LOCAL FLUX")
        self.seed = QLineEdit()
        self.seed.setPlaceholderText("Random seed each time")
        form.addWidget(self.seed)
        self.second_pass = QCheckBox("Optional second pass · repaint subject")
        self.second_pass.setToolTip("Uses a second local GPU generation to correct photo-like faces and style inconsistency. First draft stays in history.")
        form.addWidget(self.second_pass)
        self.go = btn(form, "Generate with AI", self.generate)
        self.go.setObjectName("go")
        self.status = QLabel("One selected photo per generation. Nothing queued.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        form.addWidget(self.status)
        form.addStretch()
        split.setSizes([740, 380])
        self.view.currentIndexChanged.connect(self.redraw)
        self.zoom.currentIndexChanged.connect(self.redraw)
        self.panel.picked.connect(self.tile)
        split.splitterMoved.connect(self.redraw)
        self.style.currentIndexChanged.connect(self.select)
        self.remove.toggled.connect(self.reset)
        self.fit.toggled.connect(self.refresh)
        self.select()
        self.refresh()
        QTimer.singleShot(0, self.initial)

    def initial(self):
        if self.isVisible():
            self.remove.setChecked(True)

    def select(self, *args):
        if not self.keys:
            self.go.setEnabled(False)
            self.status.setText("Restore a style in Wardrobe first.")
            return
        k = self.keys[self.style.currentIndex()]
        self.mode.setCurrentText(self.db.items[k].mode)
        self.prompt.setPlainText(self.notes.get(k, ""))
        self.update_guide()

    def remember(self):
        if self.keys:
            self.notes[self.keys[self.style.currentIndex()]] = self.prompt.toPlainText()
            write(self.drafts, self.notes)
            self.status.setText("Notes saved on this computer for this costume.")

    def tile(self, i):
        if self.view.currentIndex() != 1:
            return
        if str(i) in self.keys:
            self.style.setCurrentIndex(self.keys.index(str(i)))
            self.view.setCurrentIndex(0)
        else:
            self.status.setText("Restore this hidden style in Wardrobe.")

    def reset(self, *args):
        if self.remove.isChecked() and self.cutout is None:
            try:
                from ..background_eraser import BackgroundDialog

                dialog = BackgroundDialog(self, self.original)
                dialog.exec()
                self.cutout = dialog.result_image
                if self.cutout is None and dialog.failure:
                    raise RuntimeError(dialog.failure)
            except Exception as exc:
                self.status.setText(
                    "Isolation unavailable. Using original photo. " + str(exc)[-220:]
                )
            if self.cutout is None:
                self.remove.setChecked(False)
                return
        self.fit.setEnabled(self.remove.isChecked())
        self.source = self.cutout if self.remove.isChecked() else self.original
        self.refresh()

    def crop(self):
        im = frame(self, self.source, qt)
        if im is not None:
            self.source = im
            self.refresh()

    def refresh(self, *args):
        try:
            self.input = prepare_source(self.source, self.fit.isChecked())
        except ValueError as exc:
            self.go.setEnabled(False)
            self.status.setText(str(exc))
            return
        self.go.setEnabled(bool(self.keys))
        self.photo = qt(self.input)
        self.view.setCurrentIndex(0)
        self.redraw()

    def redraw(self, *args):
        if not hasattr(self, "photo"):
            return
        j = self.view.currentIndex()
        self.panel.interactive = j == 1
        self.output = None
        if j == 0:
            img = self.photo
            msg = "This is the image sent to FLUX. Choose a style, add instructions and generate."
        elif j == 1:
            img = self.poster
            msg = "Click a Banjo illustration to select its style. The poster is never sent as the subject."
        else:
            path, data = self.history[j - 2]
            try:
                if self.loaded != path:
                    self.cached = read(path / "art.png")
                    self.loaded = path
                self.output = self.cached
                msg = f"{data['style']} · {data['mode']} · seed {data['seed']} · {data['identity']} / {data['freedom']}"
                a = self.compare.currentIndex()
                img = qt(self.output)
                if a:
                    other = path / "source.png"
                    text = "Source"
                    if a == 2 and j > 2:
                        sibling = next(
                            (
                                p
                                for p, d in self.history
                                if d["id"] == data.get("parent")
                            ),
                            self.history[j - 3][0],
                        )
                        other = sibling / "art.png"
                        text = "Prior take " + str(
                            next(
                                i
                                for i, (p, d) in enumerate(self.history, 1)
                                if p == sibling
                            )
                        )
                    if a == 3:
                        other = path / "raw.png"
                        text = "Raw FLUX"
                    left = read(other)
                    size = (min(1600, self.output.width), min(1800, self.output.height))
                    both = Image.new("RGB", (size[0] * 2 + 8, size[1]), "#10212a")
                    for idx, part in enumerate((left, self.output)):
                        part = ImageOps.contain(part, size)
                        both.paste(
                            part,
                            (
                                idx * (size[0] + 8) + (size[0] - part.width) // 2,
                                (size[1] - part.height) // 2,
                            ),
                        )
                    img = qt(both)
                    msg = text + "   /   Selected take     •     " + msg
            except OSError as exc:
                self.status.setText(f"Could not read take: {exc}")
                self.view.setCurrentIndex(0)
                return
        for control in (
            self.compare,
            self.refine,
            self.info,
            self.adjust_ink,
            self.raw_save,
        ):
            control.setEnabled(j >= 2)
        self.caption.setText(msg)
        self.save.setEnabled(j >= 2)
        self.apply.setEnabled(j >= 2)
        v = self.stage.viewport()
        width = max(
            1,
            int(
                [
                    min(v.width() - 4, (v.height() - 4) * img.width() / img.height()),
                    v.width() - 20,
                    v.width() * 1.5,
                    v.width() * 2,
                ][self.zoom.currentIndex()]
            ),
        )
        pic = QPixmap.fromImage(img).scaledToWidth(
            width, Qt.TransformationMode.SmoothTransformation
        )
        self.panel.setFixedSize(pic.size())
        self.panel.setPixmap(pic)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.redraw)

    def open_folder(self):
        self.archive.root.mkdir(exist_ok=True, parents=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.archive.root)))

    def download_raw(self):
        selected = self.view.currentIndex() - 2
        if selected < 0:
            return
        dest, _ = QFileDialog.getSaveFileName(
            self, "Save raw artwork", "Raw.png", "PNG (*.png)"
        )
        if dest:
            try:
                read(self.history[selected][0] / "raw.png").save(dest, "PNG")
            except OSError as e:
                QMessageBox.warning(self, "Save failed", str(e))

    def local_ink(self):
        from PySide6.QtWidgets import QSlider
        from .takes import finish

        if self.output is None:
            return
        path, data = self.history[self.view.currentIndex() - 2]
        try:
            raw = read(path / "raw.png")
            d = QDialog(self)
            d.setWindowTitle("Adjust ink • Local preview")
            col = QVBoxLayout(d)
            preview = QLabel()
            preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col.addWidget(preview)
            stats = QLabel()
            col.addWidget(stats)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(1, 254)
            slider.setValue(data["threshold"])
            col.addWidget(slider)
            confirm = QPushButton("Keep as a new stencil take")
            col.addWidget(confirm)
            confirm.clicked.connect(d.accept)

            def update_preview(value):
                mask = finish(raw, value)
                preview.setPixmap(
                    QPixmap.fromImage(qt(ImageOps.contain(mask, (710, 485))))
                )
                ink = mask.convert("L").histogram()[0] / (mask.width * mask.height)
                stats.setText(
                    f"Threshold {value}   •   Ink {ink:.1%}   •   Slide right for more ink"
                )
                confirm.setEnabled(0 < ink < 1)

            slider.valueChanged.connect(update_preview)
            update_preview(slider.value())
            if d.exec() != QDialog.DialogCode.Accepted:
                return
            meta = dict(
                data,
                parent=data["id"],
                mode="Stencil",
                threshold=slider.value(),
                operation="Local ink adjustment",
                generated_mode=data.get("generated_mode", data["mode"]),
            )
            guide = read(path / "guide.png") if (path / "guide.png").exists() else None
            self.history.append(
                self.archive.add(read(path / "source.png"), raw, guide, meta)
            )
            self.view.addItem(f"Take {len(self.history)} · Local ink")
            self.compare.setCurrentIndex(2)
            self.view.setCurrentIndex(len(self.history) + 1)
            self.status.setText(
                "Saved a new stencil from the original FLUX output. No GPU job used."
            )
        except OSError as exc:
            QMessageBox.warning(self, "Local ink unavailable", str(exc))

    def details(self):
        path, d = self.history[self.view.currentIndex() - 2]
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Take details")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(d["prompt"])
        dialog.setDetailedText(json.dumps(d, indent=2, ensure_ascii=False))
        dialog.exec()

    def choose_atlas(self, checked):
        if checked:
            self.ref = None
        self.update_guide()

    def update_guide(self):
        self.swatch.clear()
        if self.atlas.isChecked() and self.keys:
            base = self.db.items[self.keys[self.style.currentIndex()]].base
            self.guide.setText(
                "Style only • "
                + label(atlas_id(base))
                + (" (closest match)" if base < 0 else "")
            )
            self.swatch.setPixmap(
                QPixmap.fromImage(qt(atlas_image(base))).scaledToWidth(88)
            )
        else:
            self.guide.setText(
                Path(self.ref).name if self.ref else "Optional • style only"
            )

    def set_ref(self, path):
        self.atlas.setChecked(False)
        self.ref = path
        self.update_guide()

    def reference(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a style example", "", "Images (*.jpg *.jpeg *.png *.webp)"
        )
        if path:
            self.set_ref(path)

    def settings_for_take(self):
        return dict(
            base=self.db.items[self.keys[self.style.currentIndex()]].base,
            style=(
                "Custom direction"
                if self.custom.isChecked()
                else self.style.currentText()
            ),
            custom=self.custom.isChecked(),
            notes=self.prompt.toPlainText(),
            mode=self.mode.currentText(),
            identity=self.identity.currentText(),
            freedom=self.freedom.currentText(),
            threshold=self.ink.value(),
            guide_name=self.guide.text() if self.ref or self.atlas.isChecked() else "",
            background_removed=self.remove.isChecked(),
            fit=self.fit.isChecked(),
        )

    def brief(self):
        d = self.settings_for_take()
        return compose(
            d["base"],
            d["mode"],
            d["notes"],
            bool(d["guide_name"]),
            d["freedom"],
            d["identity"],
            d["custom"],
        )

    def inspect(self):
        if self.keys:
            QMessageBox.information(self, "Exact FLUX prompt", self.brief())

    def refine_take(self):
        if self.output is None:
            return
        correction, ok = QInputDialog.getMultiLineText(
            self,
            "Refine This Take",
            "Keep this take’s style and source. What should change?",
        )
        if not ok or not correction.strip():
            return
        path, prior = self.history[self.view.currentIndex() - 2]
        try:
            data = dict(
                prior,
                parent=prior["id"],
                guide_name="Prior take",
                correction=correction.strip(),
            )
            data["prompt"] = compose(
                data["base"],
                data["mode"],
                data["notes"],
                False,
                data["freedom"],
                data["identity"],
                data["custom"],
                data["correction"],
            )
            self.run_take(read(path / "source.png"), read(path / "raw.png"), data)
        except Exception as e:
            QMessageBox.warning(self, "Refinement unavailable", str(e))

    def generate(self):
        if not self.keys:
            return
        if self.custom.isChecked() and not self.prompt.toPlainText().strip():
            self.status.setText("Enter your art direction first.")
            return
        try:
            data = self.settings_for_take()
            data["seed"] = (
                int(self.seed.text())
                if self.seed.text().strip()
                else secrets.randbelow(2**31)
            )
            if not 0 <= data["seed"] < 2**63:
                raise ValueError("Seed must be a nonnegative 63-bit integer.")
            data["prompt"] = self.brief()
            guide = None
            if self.atlas.isChecked():
                guide = atlas_image(data["base"])
            elif self.ref:
                with Image.open(self.ref) as im:
                    guide = prepare_source(ImageOps.exif_transpose(im), False)
            record = self.run_take(self.input, guide, data)
            if record and self.second_pass.isChecked():
                path, prior = record
                correction = ("Repaint every part of the subject in the selected medium, especially faces and hands. "
                              "Make edge treatment and surface marks consistent; restore likeness and proportions from the source. "
                              "Remove pasted photographic regions and any template-like composition.")
                next_data = dict(prior, parent=prior["id"], seed=prior["seed"], guide_name="First draft", correction=correction)
                next_data["prompt"] = compose(next_data["base"],next_data["mode"],next_data["notes"],False,
                                               next_data["freedom"],next_data["identity"],next_data["custom"],correction)
                self.run_take(read(path / "source.png"), read(path / "raw.png"), next_data)
        except Exception as e:
            QMessageBox.warning(self, "AI generation unavailable", str(e))

    def run_take(self, source, guide, data):
        data.update(operation="FLUX edit", generated_mode=data["mode"])
        from ..backstage_bridge import GenerationDialog

        class Capture(GenerationDialog):
            def _on_finished(self, *args):
                try:
                    data["workflow"] = json.loads(
                        (self.workdir / "settings.json").read_text("utf8")
                    )
                except (OSError, ValueError):
                    data["workflow"] = {}
                super()._on_finished(*args)

        with tempfile.TemporaryDirectory() as tmp:
            refs = []
            if guide is not None:
                dest = Path(tmp) / "guide.png"
                guide.save(dest)
                refs.append(str(dest))
            options = dict(
                guided_text=data["prompt"],
                mode=data["mode"],
                style=data["style"],
                references=refs,
                fixed_seed=data["seed"],
            )
            dialog = Capture(self, source, options)
            dialog.script = Path(__file__).with_name("ai_worker.py")
            dialog.setWindowTitle("Costume Department • Local FLUX")
            try:
                dialog.exec()
                if dialog.result_image is None:
                    self.status.setText(dialog.failure or "Canceled. No new take.")
                    return
                image = dialog.result_image.copy()
            finally:
                dialog.deleteLater()
        try:
            record = self.archive.add(source, image, guide, data)
        except OSError as exc:
            raise RuntimeError(
                f"FLUX finished. Raw output is in backstage/output. History save failed: {exc}"
            ) from exc
        self.history.append(record)
        self.view.addItem(f"Take {len(self.history)} · {data['style']}")
        self.compare.setCurrentIndex(2 if data.get("parent") else 0)
        self.view.setCurrentIndex(len(self.history) + 1)
        msg = "Take saved locally. Select it again from the photo menu."
        if data["mode"] == "Stencil":
            ink = record[0] / "art.png"
            coverage = read(ink).convert("L").histogram()[0] / (
                image.width * image.height
            )
            msg = f"Black ink {coverage:.1%} · Raw + finished shows the conversion."
            if coverage < 0.01 or coverage > 0.65:
                msg += " Check for missing detail or heavy shadows."
        if data["mode"] == "Stencil":
            from ..opening_night.review import evaluate
            metrics = evaluate(read(record[0] / "art.png"), source)
            msg += " " + metrics["verdict"] + " (technical checks only)"
        self.status.setText(msg)
        return record

    def download(self):
        if self.output is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save AI artwork", "Costume.png", "PNG (*.png)"
        )
        if path:
            self.output.save(path, "PNG")

    def commit(self):
        if self.output is None:
            return
        s = self.studio
        s.project.change(self.output.copy())
        s.dirty = True
        s.reset_controls()
        s.sync()
        self.accept()

    def open_tools(self):
        self.tools = True
        self.reject()


# COSTUME_DEPARTMENT_4_ENTRY
_wardrobe3_legacy_designer = Designer
from .wardrobe4_ui import Designer
