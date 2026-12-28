"""Costume Department 4 UI, adapted from the recovered Costume 3 Designer."""

from pathlib import Path
import secrets, json, uuid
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
from .direction import prepare_source
from .wardrobe4 import ENGINES, MAGE, COMPARE, prompt_for, run
from .wardrobe4_job import Job
from .frame import frame, Region
from .fitting41 import INTENSITY, FOCUS, PALETTES, remember, preferred, detect_makeup, repair_makeup


class Designer(QDialog):
    def __init__(self, studio, home=None):
        super().__init__(studio)
        self.studio = studio
        self.original = studio.project.photo.copy()
        self.cutout = getattr(studio.project, "isolated_photo", None)
        self.source = self.original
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
        self.preferences = self.home / "costume-preferences-41.json"
        self.drafts = self.home / "art-direction.json"
        self.notes = (
            json.loads(self.drafts.read_text("utf8")) if self.drafts.exists() else {}
        )
        self.keys = [k for k in self.db.items if k not in self.db.hidden]
        self.setWindowTitle("Understudy · Costume Department 4.1 — The Fitting Room")
        screen = studio.screen().availableGeometry()
        self.resize(min(1260, screen.width() - 32), min(860, screen.height() - 60))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        # Inherit the application's current theme: do not override Art Deco or Trap Barbie.
        iced = "barbie" in str(QApplication.instance().property("understudy_theme")).lower() or QApplication.instance().property("understudy_theme") == "george_foreman"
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
        title(head, "The Fitting Room · 57 Babies", "brand")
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
            bar, ["Artwork", "Source + take", "Previous + take", "Raw + finished", "Other engine + take"]
        )
        self.compare.currentIndexChanged.connect(self.redraw)
        self.compare.currentIndexChanged.connect(lambda *_: self.react("compare"))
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
        fitting = row(view)
        self.region_btn = btn(fitting, "Refine selected area", self.refine_region)
        self.makeup_btn = btn(fitting, "Makeup face repair", self.makeup_face)
        self.prefer_btn = btn(fitting, "Prefer this take", self.prefer_take)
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
        self.fit.setChecked(False)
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
        pair = row(form)
        btn(pair, "Find style…", self.find_style)
        btn(pair, "See 57 Babies", lambda: self.view.setCurrentIndex(1))
        self.swatch = QLabel()
        self.swatch.setAlignment(Qt.AlignmentFlag.AlignCenter)
        form.addWidget(self.swatch)
        self.guide = QLabel("Banjo preview only · never sent to the model")
        self.guide.setWordWrap(True)
        form.addWidget(self.guide)
        self.visual_style = QCheckBox("Use visual style samples")
        self.visual_style.setChecked(True)
        self.visual_style.setToolTip("Fresh named styles only. Uses verified texture/mark crops, never the Banjo preview. Disable to use the previous text-only workflow.")
        form.addWidget(self.visual_style)
        self.mode = combo(form, ["Artistic", "Stencil"])

        title(form, "TRANSFORMATION")
        self.freedom = combo(form, list(FREEDOM))
        self.freedom.setCurrentText("Faithful")
        title(form, "STYLE INTENSITY")
        self.intensity=combo(form,list(INTENSITY))
        self.intensity.setCurrentText("Balanced")
        title(form,"STYLE FOCUS (model instruction)")
        self.focus=combo(form,list(FOCUS))
        title(form,"COLOR PALETTE")
        self.palette=combo(form,list(PALETTES))
        self.palette_text=QLineEdit()
        self.palette_text.setPlaceholderText("Custom colors, e.g. mint, peach, gold")
        form.addWidget(self.palette_text)
        self.palette_text.hide()
        self.palette.currentTextChanged.connect(lambda m:self.palette_text.setVisible(m=="Custom" and self.mode.currentText()=="Artistic"))
        self.mode.currentTextChanged.connect(lambda m:self.palette_text.setVisible(m=="Artistic" and self.palette.currentText()=="Custom"))
        self.face_fidelity=QCheckBox("Extra facial fidelity (no invented facial hair)")
        self.face_fidelity.setChecked(True);form.addWidget(self.face_fidelity)
        btn(form,"Use preferred settings",self.use_preferences)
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
            "Optional: preserve the subject’s expression, simplify the background, use lighter shadows…"
        )
        form.addWidget(self.prompt)
        self.prompt.textChanged.connect(lambda: self.react("typing"))
        pair = row(form)
        btn(pair, "Remember notes", self.remember)
        btn(pair, "View prompt", self.inspect)
        title(form, "03    /    GENERATE")
        self.engine = combo(form, ENGINES)
        self.engine.setCurrentText(MAGE)
        self.edge = combo(form, ["512", "640", "768", "1024"])
        self.seed = QLineEdit()
        self.seed.setPlaceholderText("Random seed each time")
        form.addWidget(self.seed)
        self.cache = QCheckBox("Reuse exact cached take")
        form.addWidget(self.cache)
        self.go = btn(form, "Create artwork", self.generate)
        self.go.setObjectName("go")
        self.status = QLabel("One selected photo per generation. Nothing queued.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        form.addWidget(self.status)
        form.addStretch()
        split.setSizes([740, 380])
        self.view.currentIndexChanged.connect(self.redraw)
        self.view.currentIndexChanged.connect(lambda *_: self.react("selected"))
        self.zoom.currentIndexChanged.connect(self.redraw)
        self.panel.picked.connect(self.tile)
        split.splitterMoved.connect(self.redraw)
        self.style.currentIndexChanged.connect(self.select)
        self.remove.toggled.connect(self.reset)
        self.fit.toggled.connect(self.refresh)
        self.select()
        self.refresh()


    def react(self, event):
        # Optional integration. Never makes the existing mascot a generation dependency.
        try:
            from ..themes.atelier_reactions import studio_react
            studio_react(self.studio, event)
        except Exception:
            pass

    def find_style(self):
        names=[self.style.itemText(i) for i in range(self.style.count())]
        if not names: return
        query, ok = QInputDialog.getText(self, "Find a style", "Style name or keyword")
        if not ok: return
        matches=[n for n in names if query.casefold() in n.casefold()]
        if not matches:
            self.status.setText("No matching style.")
            return
        name, ok = QInputDialog.getItem(self,"Select style","Matching styles",matches,0,False)
        if ok:self.style.setCurrentIndex(names.index(name))

    def select(self, *args):
        if not self.keys or self.style.currentIndex()<0:
            self.go.setEnabled(False)
            self.status.setText("Restore a style in Wardrobe first.")
            return
        k = self.keys[self.style.currentIndex()]
        self.mode.setCurrentText(self.db.items[k].mode)
        self.ink.setValue(self.db.items[k].ink)
        self.prompt.setPlainText(self.notes.get(k, ""))
        self.update_guide()
        self.react("selected")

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
            msg = "This is your current prepared photograph. Choose a style and create artwork."
        elif j == 1:
            img = self.poster
            msg = "Click a Banjo illustration to select its style. The poster is never sent to either generation model."
        else:
            path, data = self.history[j - 2]
            try:
                if self.loaded != path:
                    self.cached = read(path / "art.png")
                    self.loaded = path
                self.output = self.cached
                msg = f"{data.get('engine', 'Legacy')} · {data['style']} · {data['mode']} · seed {data['seed']} · {data['identity']} / {data['freedom']}"
                if data.get("ink_fraction") is not None:
                    msg += f" · {data['ink_fraction']:.1%} black ink"
                    if data.get("technical_warning"):msg += " · "+data["technical_warning"]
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
                    if a == 4:
                        peer=next((p for p,d in self.history if p!=path and d.get("run_folder") and d.get("run_folder")==data.get("run_folder") and d.get("engine")!=data.get("engine")),None)
                        if peer:
                            other=peer/"art.png"
                            text="Other engine"
                        else:
                            text="Source (no matched comparison)"
                    if a == 3:
                        other = path / "raw.png"
                        text = "Raw model output"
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
            self.raw_save, self.region_btn, self.makeup_btn, self.prefer_btn,
        ):
            control.setEnabled(j >= 2)
        if j>=2:
            artistic=self.history[j-2][1].get("mode")=="Artistic"
            self.region_btn.setEnabled(artistic)
            self.makeup_btn.setEnabled(artistic)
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
            slider.setValue(data.get("threshold",128))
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
            proof=finish(raw,slider.value())
            coverage=proof.convert("L").histogram()[0]/(proof.width*proof.height)
            meta["ink_fraction"]=coverage
            meta["technical_warning"]="Check missing detail or heavy shadows." if not .01<=coverage<=.65 else ""
            guide = read(path / "guide.png") if (path / "guide.png").exists() else None
            self.history.append(
                self.archive.add(read(path / "source.png"), raw, guide, meta)
            )
            self.view.addItem(f"Take {len(self.history)} · Local ink")
            self.compare.setCurrentIndex(2)
            self.view.setCurrentIndex(len(self.history) + 1)
            self.status.setText(
                "Saved a new stencil from the original model output. No GPU job used."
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

    def update_guide(self):
        self.swatch.clear()
        if self.keys and self.style.currentIndex() >= 0:
            base = self.db.items[self.keys[self.style.currentIndex()]].base
            self.panel.selected=atlas_id(base)
            self.swatch.setPixmap(QPixmap.fromImage(qt(atlas_image(base))).scaledToWidth(112))
            self.guide.setText("Banjo style preview only" + (" · nearest color example" if base<0 else "") + " · never sent to the model")

    def settings_for_take(self):
        return dict(
            base=self.db.items[self.keys[self.style.currentIndex()]].base,
            visual_style=self.visual_style.isChecked(),
            style="Custom direction" if self.custom.isChecked() else self.style.currentText(),
            custom=self.custom.isChecked(), notes=self.prompt.toPlainText(),
            mode=self.mode.currentText(), identity=self.identity.currentText(),
            freedom=self.freedom.currentText(), threshold=self.ink.value(),
            guide_name="", background_removed=self.remove.isChecked() and self.cutout is not None,
            fit=self.fit.isChecked(), engine=self.engine.currentText(),
            intensity=self.intensity.currentText(),focus=self.focus.currentText(),
            palette=self.palette.currentText(),palette_text=self.palette_text.text(),
            face_fidelity=self.face_fidelity.isChecked(),
            edge=int(self.edge.currentText()), cache=self.cache.isChecked(),
        )

    def brief(self):
        return prompt_for(self.settings_for_take())

    def inspect(self):
        if self.keys:
            try: QMessageBox.information(self, "Exact generation prompt", self.brief())
            except ValueError as exc: QMessageBox.warning(self,"Art direction",str(exc))

    def refine_take(self):
        if self.output is None: return
        correction, ok = QInputDialog.getMultiLineText(self, "Refine this take", "What should change in the selected artwork?")
        if not ok or not correction.strip(): return
        path, prior = self.history[self.view.currentIndex()-2]
        try:
            data = dict(prior, parent=prior["id"], correction=correction.strip(), region=None,
                        engine=self.engine.currentText(), edge=int(self.edge.currentText()), cache=self.cache.isChecked(),
                        intensity=self.intensity.currentText(),focus=self.focus.currentText(),palette=self.palette.currentText(),palette_text=self.palette_text.text(),face_fidelity=self.face_fidelity.isChecked())
            self.run_take(read(path/"source.png"),read(path/"art.png"),data)
        except Exception as exc: QMessageBox.warning(self,"Refinement unavailable",str(exc))

    def prefer_take(self):
        if self.output is None:return
        _,data=self.history[self.view.currentIndex()-2]
        try:
            remember(self.preferences,data)
            self.status.setText("Saved this engine and settings as your preference for this style and output mode.")
        except Exception as exc:QMessageBox.warning(self,"Preference unavailable",str(exc))

    def use_preferences(self):
        try:
            data=preferred(self.preferences,self.settings_for_take())
            if not data:
                self.status.setText("No preference saved for this style and mode.");return
            for key,widget in (("engine",self.engine),("edge",self.edge),("identity",self.identity),("freedom",self.freedom),("intensity",self.intensity),("focus",self.focus),("palette",self.palette)):
                if key in data:widget.setCurrentText(str(data[key]))
            self.palette_text.setText(data.get("palette_text",""))
            self.face_fidelity.setChecked(data.get("face_fidelity",True))
            if "threshold" in data:self.ink.setValue(data["threshold"])
            self.status.setText("Applied your saved settings. Generate when ready.")
        except Exception as exc:QMessageBox.warning(self,"Preference unavailable",str(exc))

    def refine_region(self):
        if self.output is None:return
        from PySide6.QtWidgets import QDialogButtonBox
        base=self.output.copy(); path,prior=self.history[self.view.currentIndex()-2]
        d=QDialog(self);d.setWindowTitle("Select exact editable area")
        col=QVBoxLayout(d);col.addWidget(QLabel("Drag a rectangle. All pixels outside it stay unchanged."))
        thumb=base.copy();thumb.thumbnail((760,500))
        r=Region(qt(thumb));col.addWidget(r,alignment=Qt.AlignmentFlag.AlignCenter)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        col.addWidget(buttons);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        rect=r.box.geometry();sx=base.width/thumb.width;sy=base.height/thumb.height
        x,y=round(rect.x()*sx),round(rect.y()*sy)
        X,Y=min(base.width,round((rect.right()+1)*sx)),min(base.height,round((rect.bottom()+1)*sy))
        correction,ok=QInputDialog.getMultiLineText(self,"Region direction","What should change inside the selected area?")
        if not ok or not correction.strip():return
        data=dict(prior,parent=prior["id"],correction=correction.strip(),region=[x,y,X-x,Y-y],
                  engine=self.engine.currentText(),edge=int(self.edge.currentText()),cache=self.cache.isChecked(),
                  intensity=self.intensity.currentText(),focus=self.focus.currentText(),palette=self.palette.currentText(),
                  palette_text=self.palette_text.text(),face_fidelity=self.face_fidelity.isChecked())
        try:self.run_take(read(path/"source.png"),base,data)
        except Exception as exc:QMessageBox.warning(self,"Region edit unavailable",str(exc))

    def makeup_face(self):
        if self.output is None:return
        root=QFileDialog.getExistingDirectory(self,"Select existing Makeup Department repository",str(Path.home()/"Documents/coding_projects/makeup_department"))
        if not root:return
        path,prior=self.history[self.view.currentIndex()-2]
        source=read(path/"source.png");base=self.output.copy()
        backstage=Path.home()/"Documents/coding_projects/backstage"
        folder=backstage/"output"/"costume4"/("makeup-"+uuid.uuid4().hex)
        job=Job(self,lambda emit,cancel:detect_makeup(root,source,base,folder,emit,cancel))
        mapping=job.execute()
        if not mapping:
            self.status.setText(job.error or "No Makeup mapping returned.");return
        pairs=mapping.get("pairs",[])
        if not pairs:
            self.status.setText("No safe face pair found. Use manual region refinement or another take.");return
        labels=[f"Face {i+1} · source {p['source_index']+1} → artwork {p['base_index']+1}" for i,p in enumerate(pairs)]
        name,ok=QInputDialog.getItem(self,"Makeup face pair","Select a proposed pair",labels,0,False)
        if not ok:return
        pair=pairs[labels.index(name)]
        confirm=QDialog(self);confirm.setWindowTitle("Confirm face pairing")
        col=QVBoxLayout(confirm);col.addWidget(QLabel("Confirm the same person in the source and artwork."))
        row=QHBoxLayout();col.addLayout(row)
        for im,b in ((source,pair["source"]),(base,pair["target"])):
            x,y,w,h=b;crop=im.crop((x,y,x+w,y+h));crop.thumbnail((240,240))
            label=QLabel();label.setPixmap(QPixmap.fromImage(qt(crop)));row.addWidget(label)
        from PySide6.QtWidgets import QDialogButtonBox
        b=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        col.addWidget(b);b.accepted.connect(confirm.accept);b.rejected.connect(confirm.reject)
        if confirm.exec()!=QDialog.DialogCode.Accepted:return
        engine,ok=QInputDialog.getItem(self,"Face donor engine","Use one existing model",[MAGE,"Klein 4B FP8"],0,False)
        if not ok:return
        data=dict(prior,parent=prior["id"],engine=engine,edge=int(self.edge.currentText()),region=None)
        self.react("started")
        job=Job(self,lambda emit,cancel:repair_makeup(root,folder,source,base,pair,data,self.archive,backstage,emit,cancel))
        result=job.execute()
        if not result:
            self.status.setText(job.error or "No repair returned.");self.react("failed");return
        records,report=result
        for record in records:
            self.history.append(record);self.view.addItem(f"Take {len(self.history)} · Makeup face")
        if records:
            self.compare.setCurrentIndex(2);self.view.setCurrentIndex(len(self.history)+1)
        self.status.setText("Makeup take saved. Review the face before applying.")
        self.react("finished")

    def generate(self):
        if not self.keys: return
        try:
            data=self.settings_for_take()
            data["seed"]=int(self.seed.text()) if self.seed.text().strip() else secrets.randbelow(2**31)
            try:data["preferred_engine"]=preferred(self.preferences,data).get("engine")
            except (ValueError,OSError):data["preferred_engine"]=None
            self.run_take(self.input,self.input,data)
        except Exception as exc: QMessageBox.warning(self,"Artwork unavailable",str(exc))

    def run_take(self,source,reference,data):
        # Snapshot PIL pixels on the GUI thread. No style preview enters the job.
        source=source.copy();reference=reference.copy()
        prompt_for(data,bool(data.get("parent")))
        root=Path.home()/"Documents/coding_projects/backstage"
        self.react("started")
        job=Job(self,lambda emit,cancel: run(source,reference,data,self.archive,root,emit,cancel))
        result=job.execute()
        if result is None:
            self.status.setText(job.error or "No take was returned.")
            self.react("failed");return
        records,report=result
        for record in records:
            self.history.append(record)
            self.view.addItem(f"Take {len(self.history)} · {record[1]['engine']} · {record[1]['style']}")
        if records:
            self.compare.setCurrentIndex(1)
            if len(records)>1: self.compare.setCurrentIndex(4)
            self.view.setCurrentIndex(len(self.history)+1)
        msg=report["status"].capitalize()
        if records: msg+=f" · {len(records)} take(s) saved. Choose a take to compare or use in Studio."
        if report.get("error"): msg+=" · "+report["error"]
        self.status.setText(msg)
        self.react("finished" if report["status"]=="complete" else ("cancelled" if report["status"]=="cancelled" else "failed"))
        return records

    def download(self):
        if self.output is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save AI artwork", "Costume.png", "PNG (*.png)"
        )
        if path:
            self.output.save(path, "PNG")
            self.react("export_png")

    def commit(self):
        if self.output is None:
            return
        s = self.studio
        s.project.change(self.output.copy())
        s.dirty = True
        s.reset_controls()
        s.sync()
        self.react("approved")
        self.accept()

    def open_tools(self):
        self.react("opening_tools")
        self.tools = True
        self.reject()
