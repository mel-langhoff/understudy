"""57 Babies 1.0 — the independent creative studio."""
import argparse
import sys
import json
from pathlib import Path
import tempfile
import traceback
import importlib
import shutil
from PIL import Image
from PySide6.QtCore import Qt,QUrl,QTimer,QSettings,QProcess
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,
    QSplitter,QListWidget,QListWidgetItem,QLineEdit,QComboBox,QPlainTextEdit,QFileDialog,QMessageBox,QInputDialog,
    QSpinBox,QCheckBox,QScrollArea,QFormLayout,QDialog)
from . import bridge
from .studio import Projects,Backend,make_request,revision_request,read_image
from .widgets import ImagePane,Progress
from .mascot import Mascot
from .fitting import designer_class
from .academy_ui import Academy
from . import trained

THEMES={
 "Trap Barbie":("#180e23","#2a1635","#ff94c7","#fce4f2","#74446c"),
 "Art Deco":("#121c1e","#213133","#e7c17b","#f9eddb","#826d48"),
 "Cottagecore":("#21291f","#333e2c","#efc8a0","#fff0dc","#79866b"),
 "Beach Day":("#102c39","#1d4553","#ffc899","#e7fbff","#528d9c"),
}
def sheet(name):
    bg,panel,accent,fg,border=THEMES[name]
    return f"""
    QWidget {{background:{bg};color:{fg};font:13px 'Segoe UI';}}
    QLabel {{background:transparent;}}
    QLabel#brand {{font-size:27px;font-weight:700;color:{accent};}}
    QLabel#section {{font-size:14px;font-weight:600;color:{accent};}}
    QLabel#preview {{background:{panel};border:1px solid {border};}}
    QPushButton,QComboBox,QLineEdit,QPlainTextEdit,QSpinBox {{background:{panel};border:1px solid {border};border-radius:5px;padding:7px;selection-background-color:{accent};selection-color:{bg};}}
    QPushButton:hover {{border-color:{accent};}}
    QPushButton:disabled {{color:#958c97;border-color:#55455b;}}
    QPushButton#go {{background:{accent};color:{bg};font-weight:700;padding:11px;}}
    QPushButton#go:disabled {{background:{panel};color:#958c97;}}
    QListWidget {{background:{panel};border:1px solid {border};border-radius:5px;}}
    QListWidget::item {{padding:7px;}}
    QListWidget::item:selected {{background:{accent};color:{bg};}}
    QScrollArea {{border:none;}}
    QSplitter::handle {{background:{border};width:2px;}}
    QProgressBar {{border:1px solid {border};text-align:center;}}
    QProgressBar::chunk {{background:{accent};}}
    """
def button(text,slot,layout,primary=False):
    b=QPushButton(text);b.clicked.connect(slot)
    if primary:b.setObjectName("go")
    layout.addWidget(b);return b
def combo(values):
    c=QComboBox();c.addItems(list(values));return c
def section(text):
    l=QLabel(text);l.setObjectName("section");return l

class Window(QMainWindow):
    def __init__(self,mod,home=bridge.HOME,restore=True,studio=None,legacy=None):
        super().__init__(studio, Qt.WindowType.Window)
        self.host=studio; self.legacy=legacy
        if studio is not None:
            self.setWindowModality(Qt.WindowModality.WindowModal)
            self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.mod=mod;self.home=Path(home);self.home.mkdir(parents=True,exist_ok=True)
        self.store=Projects(self.home);self.backend=Backend(mod,self.home)
        self.names=bridge.style_names(mod);self.direction=importlib.import_module("understudy2.costumes.direction")
        self.settings=QSettings(str(self.home/"settings.ini"),QSettings.Format.IniFormat)
        self.doc=None;self.project=None;self.records=[];self.region=None;self.proc=None;self.last_export=None
        self.setWindowTitle("57 Babies — The Costume Department · Understudy")
        self.resize(1450,890);self.setMinimumSize(1000,650)
        root=QWidget();self.setCentralWidget(root);outer=QVBoxLayout(root)
        outer.setContentsMargins(16,12,16,12);outer.setSpacing(9)
        top=QHBoxLayout();outer.addLayout(top)
        brand=QLabel("57 Babies");brand.setObjectName("brand");top.addWidget(brand)
        top.addWidget(QLabel("The Costume Department"));top.addStretch()
        self.theme=combo(THEMES);self.theme.setCurrentText(self.settings.value("theme","Trap Barbie"));top.addWidget(self.theme)
        self.motion=QCheckBox("Animations");self.motion.setChecked(self.settings.value("motion","true",type=bool));top.addWidget(self.motion)
        toolbar=QHBoxLayout();outer.addLayout(toolbar)
        button("New photograph",self.choose_photo,toolbar,True)
        self.project_menu=QComboBox();self.project_menu.setMinimumWidth(180);toolbar.addWidget(self.project_menu,1)
        button("Open project",self.open_selected_project,toolbar)
        button("Academy",self.academy,toolbar)
        button("Start ComfyUI",self.start_backend,toolbar)
        button("Check engines",self.check_engines,toolbar)
        if self.legacy is not None:button("Original Costume Department",self.open_legacy,toolbar)
        self.backend_label=QLabel("Local backend");toolbar.addWidget(self.backend_label)
        split=QSplitter(Qt.Orientation.Horizontal);outer.addWidget(split,1)
        left=QWidget();l=QVBoxLayout(left);l.setContentsMargins(0,0,8,0)
        l.addWidget(section("57 styles"))
        self.search=QLineEdit();self.search.setPlaceholderText("Search styles");l.addWidget(self.search)
        self.styles=QListWidget();l.addWidget(self.styles,1)
        for i,name in enumerate(self.names,1):
            item=QListWidgetItem(f"{i:02d}  {name}");item.setData(Qt.ItemDataRole.UserRole,i);self.styles.addItem(item)
        self.styles.setCurrentRow(0)
        self.swatch=ImagePane("Banjo preview");self.swatch.setMinimumSize(130,130);self.swatch.setMaximumHeight(156);l.addWidget(self.swatch)
        l.addWidget(QLabel("Banjo preview only"))
        split.addWidget(left)
        center=QWidget();c=QVBoxLayout(center);c.setContentsMargins(8,0,8,0)
        self.title=QLabel("Choose a photograph");self.title.setObjectName("section");c.addWidget(self.title)
        labels=QHBoxLayout();labels.addWidget(section("Original photograph"),1);labels.addWidget(section("Artwork"),1);c.addLayout(labels)
        imgs=QHBoxLayout();self.source=ImagePane("No photograph");self.art=ImagePane("No artwork yet",True)
        imgs.addWidget(self.source,1);imgs.addWidget(self.art,1);c.addLayout(imgs,1)
        h=QHBoxLayout();h.addWidget(QLabel("Take"));self.history=QComboBox();h.addWidget(self.history,1);self.show_raw=QCheckBox("Raw");h.addWidget(self.show_raw);c.addLayout(h)
        self.region_label=QLabel("Drag a rectangle on the finished artwork to protect everything else.");self.region_label.setWordWrap(True)
        rr=QHBoxLayout();rr.addWidget(self.region_label,1);self.clear_box=button("Clear selection",self.art.clear_region,rr);c.addLayout(rr)
        actions=QHBoxLayout();c.addLayout(actions)
        self.export_btn=button("Save PNG…",self.save_png,actions)
        self.send_btn=button("Use in Studio" if self.host is not None else "Export for Understudy",self.send,actions)
        self.rate_btn=button("Approve take",self.approve,actions)
        actions2=QHBoxLayout();c.addLayout(actions2)
        self.ink_btn=button("Adjust ink",self.ink_adjust,actions2)
        self.details_btn=button("Take details",self.details,actions2)
        self.advanced_btn=button("Fitting Room",self.open_fitting,actions2)
        button("Exports",self.open_exports,actions2)
        split.addWidget(center)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setMinimumWidth(285)
        panel=QWidget();r=QVBoxLayout(panel);r.setContentsMargins(9,1,8,3)
        mast=QHBoxLayout();self.mascot=Mascot();mast.addWidget(self.mascot,0,Qt.AlignmentFlag.AlignHCenter);r.addLayout(mast)
        r.addWidget(section("Art direction"))
        self.notes=QPlainTextEdit();self.notes.setPlaceholderText("Describe the artwork or tell Alphonse what to change…");self.notes.setMinimumHeight(105);r.addWidget(self.notes)
        self.custom=QCheckBox("Replace style prompt with my direction");r.addWidget(self.custom)
        form=QFormLayout();r.addLayout(form)
        self.mode=combo(["Artistic","Stencil"]);form.addRow("Output",self.mode)
        self.engine=combo([self.backend.run_module.AUTO,self.backend.run_module.MAGE,self.backend.run_module.KLEIN,trained.ENGINE]);form.addRow("Engine",self.engine)
        self.subject=combo(trained.SUBJECTS);form.addRow("Subject (trained)",self.subject)
        self.engine.setToolTip("Trained 57 Babies uses the final paired LoRA and FLUX.3 base. Mage and Klein remain unchanged.")
        self.edge=combo(["512","640","768","1024"]);form.addRow("Size",self.edge)
        self.freedom=combo(["Faithful","Illustrative","Experimental"]);form.addRow("Transformation",self.freedom)
        self.intensity=combo(["Balanced","Subtle","Dramatic"]);form.addRow("Intensity",self.intensity)
        self.palette=combo(["Style default","Original colors","Warm earth","Cool jewel","Pastel","Monochrome","Custom"]);form.addRow("Palette",self.palette)
        self.palette_text=QLineEdit();self.palette_text.setPlaceholderText("Custom colors");form.addRow("Colors",self.palette_text)
        self.threshold=QSpinBox();self.threshold.setRange(1,254);self.threshold.setValue(128);form.addRow("Stencil ink",self.threshold)
        self.seed=QLineEdit();self.seed.setPlaceholderText("Random");form.addRow("Seed",self.seed)
        self.cache=QCheckBox("Reuse exact cached result");r.addWidget(self.cache)
        self.generate_btn=button("Create artwork",lambda:self.generate(False),r,True)
        self.revise_btn=button("Revise selected take",lambda:self.generate(True),r)
        self.prompt_btn=button("View exact prompt",self.prompt_preview,r)
        r.addStretch()
        scroll.setWidget(panel);split.addWidget(scroll);split.setSizes([210,860,330])
        foot=QHBoxLayout();outer.addLayout(foot)
        self.status=QLabel("Select a photograph to begin.");self.status.setWordWrap(True);foot.addWidget(self.status,1)
        self.gpu_label=QLabel("GPU: not sampled");foot.addWidget(self.gpu_label)
        self.theme.currentTextChanged.connect(self.apply_theme);self.motion.toggled.connect(self.apply_theme)
        self.search.textChanged.connect(self.filter_styles);self.styles.currentItemChanged.connect(self.style_changed)
        self.history.currentIndexChanged.connect(self.take_changed);self.show_raw.toggled.connect(self.take_changed)
        self.art.selected.connect(self.region_changed)
        self.engine.currentTextChanged.connect(self.engine_changed)
        self.mode.currentTextChanged.connect(self.mode_changed);self.palette.currentTextChanged.connect(self.mode_changed)
        self.apply_theme();self.mode_changed();self.style_changed()
        self.refresh_projects();self.refresh_history();self.engine_changed();self.buttons()
        self.timer=QTimer(self);self.timer.timeout.connect(self.backend_status);self.timer.start(3000);self.backend_status()
        self.gpu_proc=QProcess(self);self.gpu_proc.finished.connect(self.gpu_done)
        self.gpu_timer=QTimer(self);self.gpu_timer.timeout.connect(self.sample_gpu);self.gpu_timer.start(5000);self.sample_gpu()
        if restore:
            last=self.settings.value("last_project","")
            if last:
                try:self.load_project(last)
                except Exception as exc:self.status.setText(f"Previous project not opened: {exc}")

    def apply_theme(self,*_):
        name=self.theme.currentText() or "Trap Barbie"
        self.settings.setValue("theme",name);self.settings.setValue("motion",self.motion.isChecked())
        if self.host is not None:
            self.setStyleSheet(sheet(name))
        else:
            app=QApplication.instance();app.setStyleSheet(sheet(name))
            app.setProperty("understudy_theme",{"Trap Barbie":"trap_barbie","Art Deco":"art_deco","Cottagecore":"cottage","Beach Day":"beach"}[name])
        self.mascot.configure(name,self.motion.isChecked())
    def engine_changed(self,*_):
        learned=self.engine.currentText()==trained.ENGINE
        self.subject.setEnabled(learned)
        for widget in (self.cache,self.mode,self.freedom,self.intensity,self.custom):widget.setEnabled(not learned)
        if learned:self.custom.setChecked(False)
        if learned:self.mode.setCurrentText("Stencil")
        self.mode_changed()
    def mode_changed(self,*_):
        art=self.mode.currentText()=="Artistic"
        self.palette.setEnabled(art);self.palette_text.setEnabled(art and self.palette.currentText()=="Custom");self.threshold.setEnabled(not art)
    def filter_styles(self,text):
        for i in range(self.styles.count()):
            item=self.styles.item(i);item.setHidden(text.casefold() not in item.text().casefold())
        current=self.styles.currentItem()
        if current is None or current.isHidden():
            self.styles.setCurrentRow(next((i for i in range(self.styles.count()) if not self.styles.item(i).isHidden()),-1))
        self.style_changed()
    def selected_style(self):
        item=self.styles.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item and not item.isHidden() else None
    def style_changed(self,*_):
        i=self.selected_style()
        try:self.swatch.set_image(self.direction.atlas_image(i) if i else None)
        except Exception:self.swatch.set_image(None)
        self.buttons()
    def refresh_projects(self):
        self.project_menu.clear()
        for d in self.store.list():self.project_menu.addItem(d["name"],d["id"])
        if self.doc:
            i=self.project_menu.findData(self.doc["id"]);self.project_menu.setCurrentIndex(i)
    def choose_photo(self):
        path,_=QFileDialog.getOpenFileName(self,"New photograph",str(Path.home()),"Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff);;All files (*)")
        if not path:return
        try:
            self.persist();doc=self.store.create(bridge.load_photo(path),Path(path).stem);self.load_project(doc["id"],save_old=False)
        except Exception as exc:self.warn("Could not open photograph",exc)
    def open_selected_project(self):
        if self.project_menu.currentData():
            try:self.load_project(self.project_menu.currentData())
            except Exception as exc:self.warn("Could not open project",exc)
    def load_project(self,identifier,save_old=True):
        if save_old:self.persist()
        doc,image=self.store.open(identifier);self.doc=doc;self.project=bridge.project_for(image)
        self.source.set_image(image);self.title.setText(doc["name"]);self.settings.setValue("last_project",identifier)
        s=doc.get("settings",{});self.search.clear()
        self.styles.setCurrentRow(max(0,min(56,int(s.get("style",1))-1)))
        self.notes.setPlainText(s.get("notes",""));self.seed.setText(s.get("seed",""))
        default_engine=trained.ENGINE if self.host is not None and trained.default_checkpoint().is_file() else self.backend.run_module.AUTO
        for widget,key,default in [(self.mode,"mode","Artistic"),(self.engine,"engine",default_engine),(self.edge,"edge","512"),
             (self.freedom,"freedom","Faithful"),(self.intensity,"intensity","Balanced"),(self.palette,"palette","Style default")]:
            widget.setCurrentText(str(s.get(key,default)))
        self.palette_text.setText(s.get("colors",""));self.threshold.setValue(s.get("threshold",128))
        self.custom.setChecked(s.get("custom",False));self.cache.setChecked(s.get("cache",False));self.subject.setCurrentText(s.get("subject","General"));self.engine_changed()
        self.show_raw.setChecked(False);self.refresh_projects();self.refresh_history(s.get("take"));self.status.setText("Project opened. Select a style or revise a take.");self.mascot.play("open")
    def persist(self):
        if self.doc is None:return
        row=self.current_take()
        self.doc["settings"]=dict(style=self.selected_style() or 1,notes=self.notes.toPlainText(),seed=self.seed.text(),
            mode=self.mode.currentText(),engine=self.engine.currentText(),edge=self.edge.currentText(),freedom=self.freedom.currentText(),
            intensity=self.intensity.currentText(),palette=self.palette.currentText(),colors=self.palette_text.text(),threshold=self.threshold.value(),
            custom=self.custom.isChecked(),cache=self.cache.isChecked(),subject=self.subject.currentText(),take=row[1]["id"] if row else None)
        self.store.save(self.doc)
    def refresh_history(self,select=None):
        self.records=self.backend.archive(self.project.photo).list() if self.project is not None else []
        self.history.blockSignals(True);self.history.clear();self.history.addItem("No selected take",None)
        for p,d in self.records:
            rating=" ★" if self.doc and self.doc.get("ratings",{}).get(d["id"])=="approved" else ""
            self.history.addItem(f"{d.get('style','Artwork')} · {d.get('engine','Local')} · {d['id'][:15]}{rating}",d["id"])
        idx=self.history.findData(select) if select else len(self.records)
        self.history.setCurrentIndex(max(0,idx));self.history.blockSignals(False);self.take_changed()
    def current_take(self):
        identifier=self.history.currentData()
        return next(((p,d) for p,d in self.records if d["id"]==identifier),None)
    def take_changed(self,*_):
        self.region=None;self.region_label.setText("Drag a rectangle on the finished artwork to protect everything else.")
        row=self.current_take()
        try:self.art.set_image(read_image(row[0]/("raw.png" if self.show_raw.isChecked() else "art.png")) if row else None)
        except Exception as exc:self.art.set_image(None);self.status.setText(str(exc))
        self.art.selectable=not self.show_raw.isChecked();self.buttons()
    def region_changed(self,box):
        self.region=box if not self.show_raw.isChecked() else None
        self.region_label.setText(f"Protected edit: only {box[2]} × {box[3]} px may change." if self.region else "Drag a rectangle on the finished artwork to protect everything else.")
    def buttons(self):
        if not hasattr(self,"generate_btn"):return
        photo=self.project is not None;take=self.current_take() is not None
        for b in [self.export_btn,self.send_btn,self.rate_btn,self.ink_btn,self.details_btn,self.revise_btn,self.clear_box]:b.setEnabled(take)
        self.generate_btn.setEnabled(photo and self.selected_style() is not None);self.prompt_btn.setEnabled(photo and self.selected_style() is not None)
        self.advanced_btn.setEnabled(photo)
    def request(self):
        i=self.selected_style()
        if not i:raise ValueError("Select a style.")
        data=make_request(i,self.names[i-1],self.mode.currentText(),self.engine.currentText(),self.notes.toPlainText(),self.seed.text(),
            int(self.edge.currentText()),self.threshold.value(),self.freedom.currentText(),self.intensity.currentText(),self.palette.currentText(),
            self.palette_text.text(),self.custom.isChecked(),self.cache.isChecked() and self.engine.currentText()!=trained.ENGINE)
        data["subject"]=self.subject.currentText()
        return data
    def prompt_preview(self):
        try:QMessageBox.information(self,"Fresh artwork prompt",self.backend.preview(self.request()))
        except Exception as exc:self.warn("Invalid direction",exc)
    def generate(self,revise):
        if self.project is None:return
        try:
            prior=self.current_take() if revise else None
            if revise and prior is None:raise ValueError("Select artwork first.")
            if revise:
                if self.engine.currentText()==trained.ENGINE:
                    self.engine.setCurrentText(self.backend.run_module.MAGE)
                    self.status.setText("Using Mage for instruction-based revision; trained adapter is photo-to-stencil.")
                data=revision_request(prior[1],self.notes.toPlainText(),self.engine.currentText(),int(self.edge.currentText()),self.cache.isChecked())
            else:data=self.request()
            self.backend.preview(data);self.persist()
            if not bridge.port_open():raise RuntimeError("Start ComfyUI and wait until its local port opens.")
            source=self.project.photo.copy()
            region=self.region if revise else None
            self.status.setText("Creating revision…" if revise else "Creating artwork…");self.mascot.play("working")
            progress=Progress(self,lambda emit,cancel:self.backend.execute(source,data,emit,cancel,prior[0] if prior else None,region))
            result,error=progress.execute()
            if error:self.status.setText("Job failed. Previous artwork preserved.");self.mascot.play("idle");self.warn("Generation failed",error);return
            records,report=result
            selected=records[-1][1]["id"] if records else (prior[1]["id"] if prior else (self.current_take()[1]["id"] if self.current_take() else None))
            self.refresh_history(selected)
            self.status.setText(f"{report.get('status','Unknown')} · {len(records)} saved take(s)"+(" · "+str(report["error"]) if report.get("error") else ""))
            self.mascot.play("done" if records else "idle");self.persist()
        except Exception as exc:self.mascot.play("idle");self.warn("Artwork unavailable",exc)
    def ink_adjust(self):
        row=self.current_take()
        if not row:return
        value,ok=QInputDialog.getInt(self,"Adjust stencil ink","Threshold (higher = more black)",row[1].get("threshold",128),1,254)
        if ok:
            try:
                rec=self.backend.local_ink(self.project.photo,*row,value);self.refresh_history(rec[1]["id"]);self.persist();self.status.setText("New binary proof saved without GPU inference.")
            except Exception as exc:self.warn("Ink adjustment unavailable",exc)
    def approve(self):
        row=self.current_take()
        if not row:return
        try:
            self.doc.setdefault("ratings",{})[row[1]["id"]]="approved";self.persist()
            try:self.backend.prefer(row[1]);msg="Artist approval and native engine/settings preference saved."
            except Exception:msg="Artist approval saved (not a native engine preference)."
            self.refresh_history(row[1]["id"]);self.status.setText(msg);self.mascot.play("done")
        except Exception as exc:self.warn("Approval failed",exc)
    def details(self):
        row=self.current_take()
        if row:
            box=QMessageBox(self);box.setWindowTitle("Take details");box.setTextFormat(Qt.TextFormat.PlainText)
            box.setText(str(row[1].get("prompt","")));box.setDetailedText(json.dumps(row[1],indent=2,ensure_ascii=False));box.exec()
    def selected_art(self):
        row=self.current_take()
        if row is None:raise ValueError("Select a take.")
        return read_image(row[0]/"art.png")
    def save_png(self):
        try:
            image=self.selected_art();path,_=QFileDialog.getSaveFileName(self,"Save artwork",str(Path.home()/"Artwork.png"),"PNG (*.png)")
            if path:
                if not path.lower().endswith(".png"):path+=".png"
                image.save(path,"PNG");self.mascot.play("save");self.status.setText(f"Saved {path}")
        except Exception as exc:self.warn("Export failed",exc)
    def import_host_photo(self):
        from .embedded import prepared_photo
        photo=prepared_photo(self.host)
        if photo is None:return
        photo=photo.convert("RGB")
        # Reopen the prior 57 Babies project if the prepared photo is identical.
        for d in self.store.list():
            try:
                doc,old=self.store.open(d["id"])
                if old.size==photo.size and old.tobytes()==photo.tobytes():
                    self.load_project(doc["id"],save_old=False);return
            except (OSError,ValueError,KeyError):continue
        doc=self.store.create(photo,"Understudy photograph")
        self.load_project(doc["id"],save_old=False)
    def open_legacy(self):
        legacy,host=self.legacy,self.host
        if self.close():QTimer.singleShot(0,lambda:legacy(host))
    def send(self):
        try:
            if self.host is not None:
                from .embedded import apply_to_studio,prepared_photo,same_photo
                source=self.project.photo
                msg="Apply this selected artwork to the current Understudy project?"
                if not same_photo(prepared_photo(self.host),source):
                    msg="Replace the current Studio source photograph with this 57 Babies photograph and apply the selected artwork?"
                if QMessageBox.question(self,"Use in Studio",msg)!=QMessageBox.StandardButton.Yes:return
                self.persist()
                apply_to_studio(self.host,self.selected_art(),source)
                self.mascot.play("save")
                self.close()
                return
            self.last_export=bridge.save_export(self.selected_art(),self.home);self.update_export();self.mascot.play("save")
            QMessageBox.information(self,"Export for Understudy",f"Open this PNG in Understudy:\n{self.last_export}")
        except Exception as exc:self.warn("Export failed",exc)
    def update_export(self):
        if self.last_export:self.status.setText(f"Exported {self.last_export}")
    def open_exports(self):
        p=self.home/"exports";p.mkdir(parents=True,exist_ok=True)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))):self.status.setText(str(p))
    def make_fitting(self):
        if self.project is None:raise ValueError("Choose a photograph.")
        i=self.selected_style() or 1
        d=designer_class(self.mod.Designer)(self,self.home)
        if str(i) in d.keys:d.style.setCurrentIndex(d.keys.index(str(i)))
        d.mode.setCurrentText(self.mode.currentText())
        return d
    def open_fitting(self):
        try:
            self.persist();d=self.make_fitting()
            try:d.exec()
            finally:d.deleteLater()
            self.refresh_history();self.mascot.play("idle")
        except Exception as exc:self.warn("Fitting Room unavailable",exc)
    def academy(self):Academy(self,self.home).exec()
    def backend_status(self):
        ready=bridge.port_open();starting=self.proc is not None and self.proc.poll() is None and not ready
        self.backend_label.setText("Local port open" if ready else ("Starting ComfyUI…" if starting else "ComfyUI offline"))
    def start_backend(self):
        try:
            if self.proc is not None and self.proc.poll() is None:return
            self.proc=bridge.start_comfy();self.backend_status()
        except Exception as exc:self.warn("Cannot start ComfyUI",exc)
    def check_engines(self):
        def task(emit,cancel):
            import importlib
            native=importlib.import_module("understudy2.director8.native").Native(bridge.COMFY/"ComfyUI")
            ready=[e for e in (self.backend.run_module.MAGE,self.backend.run_module.KLEIN) if native.available(e)]
            try:
                trained.prepare_adapter(bridge.COMFY/"ComfyUI",trained.default_checkpoint())
                trained.graph("doctor.png","test",42,512,512,"doctor",native.client.json("/object_info",timeout=45),trained.adapter_name(trained.default_checkpoint()))
                ready.append(trained.ENGINE)
            except Exception as exc:ready.append("Trained adapter: "+str(exc))
            return ready
        result,error=Progress(self,task,"Check installed engines").execute()
        if error:self.warn("Backend check failed",error)
        else:self.status.setText("ComfyUI graph compatibility: "+(", ".join(result) if result else "no compatible engine advertised")+". This is not a GPU inference test.")
    def sample_gpu(self):
        exe=shutil.which("nvidia-smi")
        if exe and self.gpu_proc.state()==QProcess.ProcessState.NotRunning:
            self.gpu_proc.start(exe,["--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu","--format=csv,noheader,nounits"])
        elif not exe:self.gpu_label.setText("GPU telemetry unavailable")
    def gpu_done(self,*_):
        try:
            a,b,c,d=bytes(self.gpu_proc.readAllStandardOutput()).decode().splitlines()[0].split(",")
            self.gpu_label.setText(f"GPU {a.strip()}/{b.strip()} MB · {c.strip()}% · {d.strip()}°C")
        except Exception:self.gpu_label.setText("GPU telemetry unavailable")
    def warn(self,title,error):
        self.status.setText(str(error).splitlines()[0] if str(error) else title)
        QMessageBox.warning(self,title,str(error))
    def closeEvent(self,event):
        try:self.persist()
        except Exception as exc:self.warn("Project not saved",exc);event.ignore();return
        if self.gpu_proc.state()!=QProcess.ProcessState.NotRunning:self.gpu_proc.kill();self.gpu_proc.waitForFinished(500)
        super().closeEvent(event)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--smoke-test",action="store_true")
    args=parser.parse_args()
    app=QApplication(sys.argv[:1])
    try:
        mod=bridge.load_costumes()
        if args.smoke_test:
            with tempfile.TemporaryDirectory() as home:
                win=Window(mod,home,restore=False)
                doc=win.store.create(Image.new("RGB",(96,128),"white"),"Smoke photo")
                win.load_project(doc["id"])
                assert len(win.names)==57 and win.request()["base"]==1
                d=win.make_fitting();assert "57" in d.keys and d.original.size==(96,128);d.deleteLater()
                win.close();print("PASS: actual 57-style UI, project persistence and Fitting Room. No inference.")
            return 0
        win=Window(mod);win.show();return app.exec()
    except Exception as exc:
        traceback.print_exc()
        if not args.smoke_test:QMessageBox.critical(None,"57 Babies startup error",str(exc))
        return 1
if __name__=="__main__":sys.exit(main())
