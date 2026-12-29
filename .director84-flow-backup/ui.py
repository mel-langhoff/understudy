"""Additive Qt dialog using installed Studio project and Cabaret sidebar."""
import io,json,sys,time,uuid,subprocess
from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt,QProcess,QTimer,QRect,QPoint,QProcessEnvironment
from PySide6.QtGui import QPixmap,QPainter,QPen,QColor
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QComboBox,QPlainTextEdit,QSpinBox,QCheckBox,QProgressBar,QMessageBox,QFileDialog,QInputDialog,QWidget,QScrollArea)
from .ensemble import ENGINES,AUTO,FLUX,COMPARE,MAGE,KLEIN,SPECIALISTS,PROFILES,academy_path,rate,write,load_image,hash_bytes,png
from .legacy.academy import Academy,MATERIALS,STYLES
from .legacy.bridge import Bridge
from .refinement import edit,constrain
ROOT=Path.home()/"Documents/coding_projects/backstage"

class Canvas(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent);self.setMinimumSize(350,260);self.original=None;self.pix=None;self.drag=None;self.end=None;self.box=None
    def set_art(self,im):
        self.original=im.copy();b=io.BytesIO();im.convert("RGB").save(b,format="PNG");pix=QPixmap()
        if not pix.loadFromData(b.getvalue()) or pix.isNull():raise ValueError("Qt could not decode the candidate image")
        self.pix=pix;self.box=None;self.drag=None;self.end=None;self.update()
    def area(self):
        if self.pix is None or self.pix.isNull():return QRect()
        s=self.pix.size();s.scale(self.size(),Qt.AspectRatioMode.KeepAspectRatio);return QRect((self.width()-s.width())//2,(self.height()-s.height())//2,s.width(),s.height())
    def paintEvent(self,event):
        p=QPainter(self);p.fillRect(self.rect(),QColor("#1a1420"));a=self.area()
        if self.pix is not None and not self.pix.isNull():p.drawPixmap(a,self.pix)
        if self.drag and self.end:
            p.setPen(QPen(QColor("#ff77c8"),2));p.drawRect(QRect(self.drag,self.end).normalized())
        p.end()
    def mousePressEvent(self,e):
        if self.area().contains(e.position().toPoint()):self.drag=e.position().toPoint();self.end=self.drag;self.box=None;self.update()
    def mouseMoveEvent(self,e):
        if self.drag is not None and e.buttons()&Qt.MouseButton.LeftButton:self.end=e.position().toPoint();self.update()
    def mouseReleaseEvent(self,e):
        if self.drag is None or self.original is None:return
        self.end=e.position().toPoint();a=self.area();r=QRect(self.drag,self.end).normalized().intersected(a)
        if r.width()>3 and r.height()>3 and a.width() and a.height():
            w,h=self.original.size;x=max(0,int((r.left()-a.left())*w/a.width()));y=max(0,int((r.top()-a.top())*h/a.height()))
            x2=min(w,round((r.right()+1-a.left())*w/a.width()));y2=min(h,round((r.bottom()+1-a.top())*h/a.height()))
            if x2>x and y2>y:self.box=[x,y,x2-x,y2-y]
        self.update()

def button(row,text,fn):
    b=QPushButton(text);b.clicked.connect(fn);row.addWidget(b);return b

class FaceCanvas(Canvas):
    """Numbered selections in image coordinates, independent of display scale."""
    def __init__(self):
        super().__init__();self.marked=[]
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.original is None:return
        a=self.area();w,h=self.original.size
        p=QPainter(self);p.setPen(QPen(QColor("#f6c85f"),2))
        for i,(x,y,bw,bh) in enumerate(self.marked,1):
            r=QRect(a.x()+round(x*a.width()/w),a.y()+round(y*a.height()/h),
                    round(bw*a.width()/w),round(bh*a.height()/h))
            p.drawRect(r);p.drawText(r.topLeft()+QPoint(4,16),str(i))
        p.end()

class PortraitDialog(QDialog):
    def __init__(self,parent,photo,base,engine):
        super().__init__(parent);self.photo=photo;self.base=base;self.pairs=[]
        self.setWindowTitle("Alphonse · Portrait Department — match faces");self.resize(1220,820)
        outer=QVBoxLayout(self)
        intro=QLabel("Draw a matching rectangle around ONE face in each image (hairline to just below chin, with a small margin around cheeks). Match the same person and the desired face proportions on both sides. Add the pair, then repeat for each face needing repair. Do not include another person's face.")
        intro.setWordWrap(True);outer.addWidget(intro)
        row=QHBoxLayout();outer.addLayout(row,1)
        self.source=FaceCanvas();self.target=FaceCanvas()
        for label,canvas,im in (("Original photograph",self.source,photo),("Applied stencil",self.target,base)):
            side=QVBoxLayout();row.addLayout(side,1);side.addWidget(QLabel(label));side.addWidget(canvas,1);canvas.set_art(im)
        actions=QHBoxLayout();outer.addLayout(actions)
        button(actions,"Add matched face",self.add_pair);button(actions,"Remove last",self.remove_last);button(actions,"Clear current selection",self.update_pairs)
        self.listing=QLabel("No faces selected.");self.listing.setWordWrap(True);outer.addWidget(self.listing)
        opts=QGridLayout();outer.addLayout(opts)
        self.engine=QComboBox();self.engine.addItems([MAGE,KLEIN]);self.engine.setCurrentText(engine if engine in (MAGE,KLEIN) else MAGE)
        self.edge=QComboBox();self.edge.addItems(["512","640","768","1024"]);self.edge.setCurrentText("768")
        self.feather=QSpinBox();self.feather.setRange(0,25);self.feather.setValue(8);self.feather.setSuffix("%")
        self.binary=QCheckBox("Strict black/white within repaired face");self.binary.setChecked(False)
        self.threshold=QSpinBox();self.threshold.setRange(0,255);self.threshold.setValue(128)
        for col,(label,widget) in enumerate((("Engine",self.engine),("Face crop edge",self.edge),("Edge feather",self.feather),("Binary threshold",self.threshold))):
            opts.addWidget(QLabel(label),0,col);opts.addWidget(widget,1,col)
        opts.addWidget(self.binary,2,0,1,4)
        self.note=QPlainTextEdit();self.note.setPlaceholderText("Optional direction for all selected faces (e.g. preserve her natural smile, less shading).");self.note.setMaximumHeight(75);outer.addWidget(self.note)
        self.hint=QLabel("Repairs use the original photo, not the distorted stencil face. Matching is manual; review the result for likeness and seams. Non-selected pixels stay unchanged.");self.hint.setWordWrap(True);outer.addWidget(self.hint)
        row=QHBoxLayout();outer.addLayout(row);self.runbtn=button(row,"Repair selected faces",self.accept_checked);self.runbtn.setEnabled(False);button(row,"Back",self.reject)
    def update_pairs(self):
        self.source.marked=[p["source"] for p in self.pairs];self.target.marked=[p["target"] for p in self.pairs]
        for canvas in (self.source,self.target):
            canvas.box=canvas.drag=canvas.end=None;canvas.update()
        self.listing.setText(f"{len(self.pairs)} face(s) queued · one four-step generation per face." if self.pairs else "No faces selected.")
        self.runbtn.setEnabled(bool(self.pairs))
    def add_pair(self):
        from .portrait import validate_pairs
        try:
            p={"source":self.source.box,"target":self.target.box}
            validate_pairs(self.pairs+[p],self.photo.size,self.base.size)
            self.pairs.append(p);self.update_pairs()
            self.hint.setText("Pair added. Select the next face, or start repairs.")
        except ValueError as exc:self.hint.setText(str(exc))
    def remove_last(self):
        if self.pairs:self.pairs.pop()
        self.update_pairs()
    def accept_checked(self):
        if not self.pairs:return
        if len(self.note.toPlainText())>1500:self.hint.setText("Use at most 1500 characters of direction.");return
        if self.source.box or self.target.box:
            self.hint.setText("Add the current matched pair or use Clear current selection.");return
        self.accept()
    def settings(self):
        return {"portrait_pairs":self.pairs,"engine":self.engine.currentText(),"face_edge":int(self.edge.currentText()),
                "feather":self.feather.value(),"binary":self.binary.isChecked(),"threshold":self.threshold.value(),
                "direction":self.note.toPlainText().strip()}

class MakeupChairDialog(PortraitDialog):
    """Existing portrait options, with CPU landmark pairing instead of dragging boxes."""
    def __init__(self,parent,photo,base,engine,out):
        super().__init__(parent,photo,base,engine)
        self.out=out;self.root=None;self.mapping=None;self.proposals=[]
        self.setWindowTitle("Alphonse · Makeup Chair — confirm facial matches")
        self.layout().itemAt(0).widget().setText("Detect faces in the original and applied stencil, inspect the numbered matches, then choose only the faces to correct. Matches use position, not identity.")
        # Remove manual selection controls in this specialized dialog, preserve separate manual repair action.
        actions=self.layout().itemAt(2).layout()
        while actions.count():
            item=actions.takeAt(0)
            if item.widget():item.widget().hide();item.widget().deleteLater()
        self.detectbtn=button(actions,"Detect & propose face matches",self.detect)
        self.choosebtn=button(actions,"Choose face numbers",self.choose);self.choosebtn.setEnabled(False)
        self.overlay=QCheckBox("Landmark overlay");actions.addWidget(self.overlay);self.overlay.setEnabled(False);self.overlay.toggled.connect(self.show_overlay)
        self.cancelmap=button(actions,"Cancel detection",self.cancel_detection);self.cancelmap.setEnabled(False)
        self.source.setEnabled(False);self.target.setEnabled(False)
        self.hint.setText("Requires your existing Makeup Department repository and local face_landmarker.task. No downloads or new environment.")
    def detecting(self):
        return self.mapping is not None and self.mapping.state()!=QProcess.ProcessState.NotRunning
    def detect(self):
        if self.detecting():return
        root=QFileDialog.getExistingDirectory(self,"Select installed Makeup Department",str(ROOT.parent/"makeup_department"))
        if not root:return
        from .makeup_link import command
        try:
            maps=self.out/"makeup-maps"
            if maps.exists():
                # Never replace existing evidence; use a new attempt and move only the final successful folder.
                maps=self.out/("makeup-attempt-"+uuid.uuid4().hex[:8])
            args=command(root,"map",source=self.out/"input.png",base=self.out/"base.png",out=maps)
        except Exception as exc:self.hint.setText(str(exc));return
        self.overlay.setChecked(False);self.overlay.setEnabled(False)
        self.root=root;self.map_attempt=maps;self.proposals=[];self.pairs=[];self.update_pairs()
        self.choosebtn.setEnabled(False);self.detectbtn.setEnabled(False);self.cancelmap.setEnabled(True)
        self.mapping=QProcess(self);self.mapping.setWorkingDirectory(root);self.mapping.setProcessEnvironment(QProcessEnvironment.systemEnvironment())
        self.mapping.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.mapping.finished.connect(self.detect_finished)
        self.mapping.errorOccurred.connect(self.detect_error)
        self.hint.setText("Detecting original and stencil landmarks on CPU…")
        self.mapping.start(args[0],args[1:])
    def detect_error(self,*args):
        if self.mapping.state()==QProcess.ProcessState.NotRunning:
            self.detectbtn.setEnabled(True);self.cancelmap.setEnabled(False);self.hint.setText("Could not start Makeup: "+self.mapping.errorString())
    def detect_finished(self,code,*args):
        self.detectbtn.setEnabled(True);self.cancelmap.setEnabled(False)
        logs=bytes(self.mapping.readAllStandardOutput()).decode("utf8",errors="replace")
        (self.out/"makeup-detection.log").write_text(logs,encoding="utf8")
        if code!=0:
            self.hint.setText("Detection stopped or failed. "+logs[-400:]+" Use manual Repair group faces if needed.");return
        try:
            from .makeup_link import proposed_pairs
            final=self.out/"makeup-maps"
            if self.map_attempt!=final:
                if final.exists():final.rename(self.out/("makeup-previous-"+uuid.uuid4().hex[:8]))
                self.map_attempt.rename(final)
            data=proposed_pairs(final);self.proposals=data["pairs"]
            # Show overlays of every proposal even if some overlap; validation when artist chooses.
            self.source.marked=[p["source"] for p in self.proposals];self.target.marked=[p["target"] for p in self.proposals]
            self.source.update();self.target.update()
            self.choosebtn.setEnabled(bool(self.proposals));self.overlay.setEnabled(True)
            self.listing.setText(f"Detected {data['source_count']} source / {data['base_count']} stencil faces · {len(self.proposals)} proposed matches.")
            self.hint.setText("Inspect numbered matching boxes. Unmatched original faces: "+str(data["unmatched_source"])+". Choose only correct matches; use manual repair for missing faces.")

        except Exception as exc:self.hint.setText("Could not read Makeup proposals: "+str(exc))
    def show_overlay(self,checked):
        try:
            maps=self.out/"makeup-maps"
            self.source.set_art(load_image(maps/"source/contours.png") if checked else self.photo)
            self.target.set_art(load_image(maps/"base/contours.png") if checked else self.base)
        except Exception as exc:self.hint.setText(str(exc))
    def choose(self):
        if self.detecting() or not self.proposals:return
        # Numbers refer to the proposal overlay, not face IDs or names.
        self.pairs=[];self.update_pairs()
        self.source.marked=[p["source"] for p in self.proposals];self.target.marked=[p["target"] for p in self.proposals]
        self.source.update();self.target.update()
        text,ok=QInputDialog.getText(self,"Confirm matched faces","Enter the numbered matches to repair (comma-separated). Inspect both images first.")
        if not ok:return
        try:
            ids=[int(v.strip()) for v in text.split(",") if v.strip()]
            if not ids or len(set(ids))!=len(ids) or any(not 1<=i<=len(self.proposals) for i in ids):raise ValueError("Enter unique visible match numbers.")
            selected=[self.proposals[i-1] for i in ids]
            from .portrait import validate_pairs
            validate_pairs(selected,self.photo.size,self.base.size)
            self.pairs=selected;self.update_pairs()
            self.hint.setText("Confirmed selected pairs. Repair fits generated face landmarks to original geometry. If alignment fails, no unsafe patch is published.")
        except ValueError as exc:self.hint.setText(str(exc))
    def settings(self):
        return {**super().settings(),"landmark_root":self.root}
    def cancel_detection(self):
        if self.detecting():self.mapping.kill()
    def reject(self):
        if self.detecting():
            self.cancel_detection();self.hint.setText("Cancelling detection. Close again when stopped.");return
        super().reject()
    def closeEvent(self,event):
        if self.detecting():
            self.cancel_detection();event.ignore();return
        super().closeEvent(event)

class Workshop(QDialog):
    def __init__(self,panel,studio,draft,fresh=False):
        super().__init__(panel);self.panel=panel;self.studio=studio;self.setWindowTitle("Alphonse · The Director 8.3 — Makeup Chair");self.resize(1120,780)
        self.setModal(True);self.root=ROOT;self.process=None;self.folder=None;self.report=None;self.buffer="";self.started=None;self.protected=None;self.editbox=None;self.current=None;self.snapshot=None
        photo=studio.project.generation_photo();stencil=studio.project.stencil
        self.photo=photo.copy() if photo is not None else None;self.stencil=stencil.copy() if stencil is not None else None
        if self.photo is None and self.stencil is None:raise ValueError("Import a photo or stencil in Studio first.")
        outer=QVBoxLayout(self);row=QHBoxLayout();outer.addLayout(row,1)
        left=QVBoxLayout();right=QVBoxLayout();row.addLayout(left,1);row.addLayout(right,1)
        left.addWidget(QLabel("Existing artwork / select a rectangle"))
        self.canvas=Canvas();left.addWidget(self.canvas,1)
        self.revision=QCheckBox("Revise existing stencil");self.revision.setChecked(self.stencil is not None and (not fresh or self.photo is None));self.revision.setEnabled(self.stencil is not None and self.photo is not None);left.addWidget(self.revision);self.revision.toggled.connect(self.reset_view)
        masks=QHBoxLayout();left.addLayout(masks);button(masks,"Edit only selection",self.set_edit);button(masks,"Protect selection",self.set_protect);button(masks,"Clear regions",self.clear_regions)
        self.regions=QLabel("Full image revision (no regions locked)");self.regions.setWordWrap(True);left.addWidget(self.regions)
        self.result=Canvas();right.addWidget(QLabel("Candidate — apply explicitly to Studio"));right.addWidget(self.result,1)
        self.candidates=QComboBox();self.candidates.currentIndexChanged.connect(self.show_candidate);right.addWidget(self.candidates)
        self.metrics=QLabel("");self.metrics.setWordWrap(True);right.addWidget(self.metrics)
        acts=QHBoxLayout();right.addLayout(acts);self.applybtn=button(acts,"Apply to Studio",self.apply);self.applybtn.setEnabled(False);self.ratebtn=button(acts,"Rate take",self.rate);self.ratebtn.setEnabled(False);button(acts,"Open run folder",self.open_folder);button(acts,"Load saved take",self.load_saved);button(acts,"Makeup face donor",self.makeup)
        self.direction=QPlainTextEdit();self.direction.setPlaceholderText("Tell Alphonse what to draw or change. Keep unrequested regions unchanged.");self.direction.setPlainText(draft or "Convert the supplied photograph into professional pure black and white engraving stencil art. Preserve exact subject, expression, pose, proportions and accessories. Remove the background. Use elegant varied contours, selective solid black shadows, intentional white negative space. No gray washes, gradients, invented objects, borders or added lettering. Preserve existing readable lettering.");self.direction.setMaximumHeight(100);outer.addWidget(self.direction)
        portrait_actions=QHBoxLayout();outer.addLayout(portrait_actions);button(portrait_actions,"Group portrait preset",self.group_preset);button(portrait_actions,"Repair group faces",self.portrait_repair);button(portrait_actions,"Makeup Chair · match faces",lambda:self.portrait_repair(True))
        opts=QGridLayout();outer.addLayout(opts)
        def combo(label,items,i,j,default=None):
            opts.addWidget(QLabel(label),i,j);c=QComboBox();c.addItems(items)
            if default:c.setCurrentText(default)
            opts.addWidget(c,i,j+1);return c
        self.engine=combo("Engine",ENGINES,0,0,MAGE);self.profile=combo("Subject",PROFILES,0,2,"general");self.material=combo("Material",MATERIALS,0,4,"glass")
        self.style=combo("Style",STYLES,1,0,"general");self.edge=combo("Edge",["512","640","768","1024","1280"],1,2,"512")
        self.seed=QSpinBox();self.seed.setRange(0,2147483647);self.seed.setValue(42);opts.addWidget(QLabel("Seed"),2,0);opts.addWidget(self.seed,2,1)
        self.plan=QCheckBox("Academy + Gemma guidance (optional)");self.vision=QCheckBox("Visual critique");self.cache=QCheckBox("Reuse exact cached native take");opts.addWidget(self.plan,2,2);opts.addWidget(self.vision,2,3);opts.addWidget(self.cache,2,4)
        self.confirm=QCheckBox("Confirm subject / tone conflict if detected");opts.addWidget(self.confirm,3,0,1,3)
        self.diagnostics=QCheckBox("Department diagnostics");opts.addWidget(self.diagnostics,3,3,1,2)
        controls=QHBoxLayout();outer.addLayout(controls);self.go=button(controls,"Generate / revise",self.generate);self.stop=button(controls,"Cancel",self.cancel);self.stop.setEnabled(False);button(controls,"Refine pixels",self.refine);button(controls,"Repair exact lettering",self.letter);button(controls,"Teach Alphonse",self.teach);button(controls,"Start ComfyUI",self.start_backend)
        self.progress=QProgressBar();self.progress.setRange(0,4);outer.addWidget(self.progress)
        self.status=QLabel("Ready. Gemma is optional; region protection uses exact pixel compositing.");self.status.setWordWrap(True);outer.addWidget(self.status)
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(250);self.reset_view()
    def reset_view(self):
        self.editbox=self.protected=None
        self.canvas.set_art(self.stencil if self.revision.isChecked() else self.photo or self.stencil);self.update_regions()
    def update_regions(self):self.regions.setText(f"Edit only: {self.editbox or 'whole image'} · Protect: {self.protected or 'none'}")
    def set_edit(self):
        if self.canvas.box:self.editbox=list(self.canvas.box);self.update_regions()
    def set_protect(self):
        if self.canvas.box:self.protected=list(self.canvas.box);self.update_regions()
    def clear_regions(self):
        self.editbox=self.protected=None;self.canvas.box=self.canvas.drag=self.canvas.end=None;self.canvas.update();self.update_regions()
    def tick(self):
        if self.started is not None:
            self.progress.setFormat(f"%v/%m · {time.monotonic()-self.started:.1f} s")
            self.check_report()
        # A final report and a process-exit notification are independent.
        if self.report is not None and not self.busy():
            self.go.setEnabled(True);self.stop.setEnabled(False)
    def busy(self):return self.process is not None and self.process.state()!=QProcess.ProcessState.NotRunning
    def generate(self):
        if self.busy():return
        revision=self.revision.isChecked();base=self.stencil if revision else self.photo or self.stencil
        if base is None:return
        if (self.editbox or self.protected) and not revision:
            self.status.setText("Select Revise existing stencil to use exact region protection.");return
        if revision and not self.editbox and not self.protected:
            if QMessageBox.question(self,"Whole-image revision","No region is locked. The entire stencil may change. Continue?")!=QMessageBox.StandardButton.Yes:return
        out=self.root/"output/director8"/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
        (self.photo or self.stencil).save(out/"input.png");base.save(out/"base.png")
        r={"backstage":str(self.root),"source":str(out/"input.png"),"base":str(out/"base.png"),"engine":self.engine.currentText(),"direction":self.direction.toPlainText().strip(),"profile":self.profile.currentText(),"material":self.material.currentText(),"style":self.style.currentText(),"seed":self.seed.value(),"edge":int(self.edge.currentText()),"adapter":"","revision":revision,"edit_box":self.editbox,"protect_box":self.protected,"planning":self.plan.isChecked(),"vision":self.vision.isChecked(),"cache":self.cache.isChecked(),"confirm_conflict":self.confirm.isChecked(),"specialists":[]}
        if self.diagnostics.isChecked():
            r["stage_status"]=True
            r["casting_registry"]=str(self.root.parent/"understudy/casting-office-data/registry.json")
        write(out/"request.json",r);self.folder=out;self.report=None;self.candidates.clear();self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        self.process=QProcess(self);self.process.setWorkingDirectory(str(Path(__file__).resolve().parents[2]));env=QProcessEnvironment.systemEnvironment();env.insert("PYTHONUTF8","1");env.insert("PYTHONUNBUFFERED","1");self.process.setProcessEnvironment(env)
        self.process.readyReadStandardOutput.connect(self.on_output);self.process.readyReadStandardError.connect(self.on_error);self.process.finished.connect(self.worker_finished);self.process.errorOccurred.connect(self.proc_error)
        self.buffer="";self.started=time.monotonic();self.go.setEnabled(False);self.stop.setEnabled(True);self.progress.setRange(0,0);self.status.setText("Starting orchestration…")
        self.process.start(sys.executable,["-B","-m","understudy2.director8.worker",str(out/"request.json")])
    def group_preset(self):
        if self.busy():return
        from .portrait import GROUP_PROMPT
        if QMessageBox.question(self,"Group portrait preset","Replace the current artistic direction with a group portrait prompt and select 1024 edge?")==QMessageBox.StandardButton.Yes:
            count,ok=QInputDialog.getInt(self,"Foreground group","How many people should remain in the stencil?",4,1,100)
            if not ok:return
            self.direction.setPlainText(f"Retain exactly the {count} intended foreground people. "+GROUP_PROMPT);self.edge.setCurrentText("1024");self.profile.setCurrentText("scene");self.plan.setChecked(False);self.vision.setChecked(False)
            if self.photo is not None:self.revision.setChecked(False)
            self.status.setText("Group preset ready. Edit the direction for the exact people you want included, then Generate.")
    def portrait_repair(self,auto=False):
        if self.busy():return
        if self.photo is None or self.stencil is None:
            self.status.setText("Generate and Apply to Studio first. Face repair needs the original photo and the applied stencil.");return
        if self.editbox or self.protected:
            self.status.setText("Clear existing edit/protect rectangles first. Portrait repair uses its own exact face masks.");return
        out=self.root/"output/director8"/("portraits-"+time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
        self.photo.save(out/"input.png");self.stencil.save(out/"base.png")
        d=MakeupChairDialog(self,self.photo,self.stencil,self.engine.currentText(),out) if auto else PortraitDialog(self,self.photo,self.stencil,self.engine.currentText())
        if d.exec()!=QDialog.DialogCode.Accepted:return
        r={"backstage":str(self.root),"source":str(out/"input.png"),"base":str(out/"base.png"),
           "seed":self.seed.value(),"cache":self.cache.isChecked(),**d.settings()}
        write(out/"request.json",r);self.folder=out;self.report=None;self.candidates.clear();self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        self.process=QProcess(self);self.process.setWorkingDirectory(str(Path(__file__).resolve().parents[2]));env=QProcessEnvironment.systemEnvironment();env.insert("PYTHONUTF8","1");env.insert("PYTHONUNBUFFERED","1");self.process.setProcessEnvironment(env)
        self.process.readyReadStandardOutput.connect(self.on_output);self.process.readyReadStandardError.connect(self.on_error);self.process.finished.connect(self.worker_finished);self.process.errorOccurred.connect(self.proc_error)
        self.buffer="";self.started=time.monotonic();self.go.setEnabled(False);self.stop.setEnabled(True);self.progress.setRange(0,0);self.status.setText("Starting sequential portrait repair…")
        self.process.start(sys.executable,["-B","-m","understudy2.director8.worker",str(out/"request.json")])
    def on_output(self):
        self.buffer+=bytes(self.process.readAllStandardOutput()).decode("utf8",errors="replace")
        while "\n" in self.buffer:
            line,self.buffer=self.buffer.split("\n",1)
            try:
                e=json.loads(line);self.status.setText(e["message"]);v,t=e["value"],e["total"]
                self.progress.setRange(0,t if t>0 else 0);self.progress.setValue(v)
                if e.get("stage") in ("done","error","cancelled"):self.check_report()
            except (ValueError,KeyError,TypeError):pass
    def on_error(self):
        if self.folder:
            with (self.folder/"worker.log").open("ab") as f:f.write(bytes(self.process.readAllStandardError()))
    def proc_error(self,error):
        if self.process.state()==QProcess.ProcessState.NotRunning and not self.report and not self.check_report():
            self.status.setText("Worker could not start: "+self.process.errorString());self.go.setEnabled(True);self.stop.setEnabled(False);self.started=None;self.progress.setRange(0,1)
    def check_report(self):
        """A completed report is the preview handoff, not QDialog or QProcess exit."""
        if self.folder is None or self.report is not None:return False
        try:rec=json.loads((self.folder/"report.json").read_text("utf8"))
        except (OSError,ValueError):return False
        if rec.get("status") not in ("complete_manual_review","failed_or_partial","cancelled"):return False
        self.render_report(rec)
        return True
    def render_report(self,rec):
        self.report=rec;self.started=None
        self.stop.setEnabled(False);self.go.setEnabled(not self.busy())
        self.progress.setRange(0,1);self.progress.setValue(1);self.progress.setFormat(f"Finished · {rec.get('elapsed_seconds',0):.1f} s")
        self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        self.candidates.blockSignals(True)
        try:
            self.candidates.clear()
            for row in rec.get("candidates",[]):
                path=(self.folder/row["path"]).resolve()
                if path.is_relative_to(self.folder.resolve()) and path.is_file():
                    flags=row.get("quality",{}).get("errors",[])
                    self.candidates.addItem(row["kind"]+" · "+("technical flags" if flags else "ready to review"),row["path"])
            self.candidates.setCurrentIndex(0 if self.candidates.count() else -1)
        finally:self.candidates.blockSignals(False)
        self.status.setText(rec["status"]+f" · {rec.get('elapsed_seconds',0):.1f}s · "+str(rec.get("error","Artist review required.")))
        # Do not depend on a combobox signal when the first item already has index zero.
        for i in range(self.candidates.count()):
            self.candidates.blockSignals(True)
            try:self.candidates.setCurrentIndex(i)
            finally:self.candidates.blockSignals(False)
            if self.show_candidate():break
        if not self.candidates.count():self.status.setText(self.status.text()+" · No saved candidate listed; inspect Open run folder.")
        decision=rec.get("selection",{}).get("reason","")
        self.panel.history.appendPlainText("Alphonse · "+self.status.text()+(" · "+decision if decision else "")+"\n")
    def worker_finished(self,*args):
        # Different name from QDialog.finished, which is itself a Qt signal.
        self.on_output();self.started=None;self.go.setEnabled(True);self.stop.setEnabled(False)
        if self.report is None and not self.check_report():
            self.progress.setRange(0,1);self.progress.setValue(0)
            self.status.setText("Worker exited without a terminal report; see Open run folder / worker.log.")
    def show_candidate(self,*args):
        self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        if not self.report or self.candidates.currentIndex()<0:return False
        rel=self.candidates.currentData();row=next((x for x in self.report.get("candidates",[]) if x["path"]==rel),None)
        if not row:return False
        p=(self.folder/rel).resolve()
        if not p.is_relative_to(self.folder.resolve()):return False
        try:
            im=load_image(p);self.result.set_art(im);self.current=im
        except Exception as exc:
            self.status.setText("Saved image could not be previewed: "+str(exc));return False
        q=row.get("quality",{});flags=q.get("errors",[])
        self.metrics.setText(f"{row.get('seconds',0):.2f}s · "+("; ".join(flags) or "Technical checks passed; likeness needs artist review.")+(" · "+row["visual_review"]["reason"] if "visual_review" in row else ""))
        self.applybtn.setEnabled(True);self.ratebtn.setEnabled(True)
        return True
    def load_saved(self):
        if self.busy():self.status.setText("Wait for current worker cleanup before opening a different saved run.");return
        root=self.root/"output/director8"
        latest=sorted(root.glob("*/report.json"),key=lambda p:p.stat().st_mtime,reverse=True) if root.is_dir() else []
        start=str(latest[0] if latest else root)
        path,_=QFileDialog.getOpenFileName(self,"Open saved Director report.json",start,"Run report (report.json);;JSON (*.json)")
        if not path:return
        try:
            p=Path(path).resolve();rec=json.loads(p.read_text("utf8"))
            if p.name!="report.json" or rec.get("status") not in ("complete_manual_review","failed_or_partial","cancelled"):
                raise ValueError("Select a terminal Director report.json")
            im=self.photo if self.photo is not None else self.stencil
            source_matches=im is not None and rec.get("source_sha256")==hash_bytes(png(im))
            if not source_matches and QMessageBox.question(self,"Confirm source","This saved run may belong to a different source. Open it for review anyway?")==QMessageBox.StandardButton.No:return
            self.folder=p.parent;self.report=None;self.render_report(rec)
        except Exception as exc:self.status.setText("Cannot load saved take: "+str(exc))
    def cancel(self):
        if self.folder:(self.folder/"cancel.flag").touch();self.stop.setEnabled(False);self.status.setText("Cancellation requested. Native jobs interrupt when safe; legacy stages finish first.")
    def apply(self):
        if self.current is None:return
        if self.busy() and not (self.report and self.report.get("status")=="complete_manual_review"):return
        s=self.studio;s.project.change(self.current.copy());s.dirty=True;s.reset_controls();s.sync()
        self.stencil=self.current.copy();self.revision.setEnabled(True);self.revision.setChecked(True);self.reset_view()
        self.panel.history.appendPlainText("Alphonse · Take applied to Studio. Undo is available.\n");self.panel.status.setText("Director 8.3 · artist-approved take applied");self.status.setText("Applied to Studio. You may revise again or close.")
    def rate(self):
        if not self.report or self.candidates.currentIndex()<0:return
        score,ok=QInputDialog.getInt(self,"Artist rating","Suitability (1–5)",4,1,5)
        if ok:
            note,_=QInputDialog.getText(self,"Feedback","What worked or should change?")
            try:rate(self.root,self.report,self.candidates.currentData(),score,note);self.status.setText("Rating saved to existing Academy.")
            except Exception as e:self.status.setText(str(e))
    def open_folder(self):
        if self.folder:
            import os
            if os.name=="nt":os.startfile(str(self.folder))
    def refine(self):
        if self.busy() or self.stencil is None:return
        self.pixel_dialog(False)
    def letter(self):
        if self.busy() or self.stencil is None:return
        if not self.editbox:self.status.setText("Draw and set an edit rectangle around the sign first.");return
        self.pixel_dialog(True)
    def pixel_dialog(self,letter):
        try:
            if letter:
                word,ok=QInputDialog.getText(self,"Exact lettering","Enter the exact text"); 
                if not ok:return
                im=edit(self.stencil,edit_box=self.editbox,protect_box=self.protected,word=word)
            else:
                t,ok=QInputDialog.getInt(self,"Threshold","Higher = more black",128,0,255); 
                if not ok:return
                th,ok=QInputDialog.getInt(self,"Line thickness","Negative thinner, positive thicker",0,-3,3)
                if not ok:return
                sm,ok=QInputDialog.getInt(self,"Smoothing","Median filter radius",0,0,3)
                if not ok:return
                im=edit(self.stencil,t,th,sm,self.editbox,self.protected)
            self.current=im;self.result.set_art(im);self.applybtn.setEnabled(True);self.ratebtn.setEnabled(False);self.metrics.setText("Deterministic preview. Apply to Studio only when satisfied.")
        except Exception as e:self.status.setText(str(e))
    def teach(self):
        if self.busy():return
        a=Academy(academy_path(self.root));items=["Add artistic rule","Import PDF / text","Search curriculum","Open full Academy editor"]
        action,ok=QInputDialog.getItem(self,"Alphonse's Academy","Action",items,0,False)
        if not ok:return
        try:
            if action==items[0]:
                rule,ok=QInputDialog.getMultiLineText(self,"Teach","Artist-approved rule")
                if ok:a.rule(rule,self.material.currentText(),self.profile.currentText(),self.style.currentText());self.status.setText("Rule saved.")
            elif action==items[1]:
                path,_=QFileDialog.getOpenFileName(self,"Add knowledge","","Documents (*.pdf *.txt *.md)")
                if path:a.ingest(path);self.status.setText("Document indexed. Reviewed rules enter prompts; raw passages remain evidence.")
            elif action==items[2]:
                q,ok=QInputDialog.getText(self,"Search","Query")
                if ok:QMessageBox.information(self,"Retrieved passages", "\n\n".join(x["body"][:500] for x in a.retrieve(q)) or "No matches.")
            else:
                subprocess.Popen([sys.executable,"-B","-m","understudy2.director8.academy_window",str(a.path)],cwd=Path(__file__).resolve().parents[2])
        except Exception as e:self.status.setText(str(e))
    def makeup(self):
        if self.busy() or self.stencil is None or self.photo is None:
            self.status.setText("Makeup requires an original photograph and an applied base stencil.");return
        root=QFileDialog.getExistingDirectory(self,"Select existing Makeup Department repository")
        if not root:return
        donor,_=QFileDialog.getOpenFileName(self,"Select donor artwork","","Images (*.png *.jpg *.webp)")
        if not donor:return
        faces=[]
        for name in ("Source","Base","Donor"):
            n,ok=QInputDialog.getInt(self,name+" face","Face index (1-based; verify detected face order)",1,1,100)
            if not ok:return
            faces.append(n)
        out=self.root/"output/director8"/("makeup-"+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
        self.photo.save(out/"input.png");self.stencil.save(out/"base.png")
        request={"makeup_root":root,"source":str(out/"input.png"),"base":str(out/"base.png"),"donor":donor,"faces":faces,"backstage":str(self.root),"edit_box":self.editbox,"protect_box":self.protected}
        write(out/"request.json",request)
        self.folder=out;self.report=None;self.candidates.clear();self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        self.process=QProcess(self);self.process.setWorkingDirectory(str(Path(__file__).resolve().parents[2]));env=QProcessEnvironment.systemEnvironment();env.insert("PYTHONUTF8","1");self.process.setProcessEnvironment(env)
        self.process.readyReadStandardOutput.connect(self.on_output);self.process.readyReadStandardError.connect(self.on_error);self.process.finished.connect(self.worker_finished);self.process.errorOccurred.connect(self.proc_error)
        self.buffer="";self.started=time.monotonic();self.go.setEnabled(False);self.stop.setEnabled(True);self.progress.setRange(0,0);self.status.setText("Running existing Makeup Department; cancellation at safe boundary.")
        self.process.start(sys.executable,["-B","-m","understudy2.director8.worker",str(out/"request.json")])
    def start_backend(self):
        if self.busy():return
        from .klein_core import Client
        try:Client().json("/system_stats",timeout=2);self.status.setText("ComfyUI already running.");return
        except Exception:pass
        portable=self.root.parent/"ComfyUI_windows_portable";py=portable/"python_embeded/python.exe";main=portable/"ComfyUI/main.py"
        if not py.is_file() or not main.is_file():self.status.setText("Portable ComfyUI not found.");return
        try:
            logs=self.root/"output/director8";logs.mkdir(parents=True,exist_ok=True)
            with (logs/"comfy-start.log").open("ab") as f:subprocess.Popen([str(py),"-s",str(main),"--windows-standalone-build","--lowvram"],cwd=portable,stdout=f,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.status.setText("ComfyUI starting. Wait for server startup in comfy-start.log before generating.")
        except Exception as e:self.status.setText(str(e))
    def reject(self):
        if self.busy():self.status.setText("Cancel and wait for the worker to finish before closing.");return
        super().reject()
    def closeEvent(self,event):
        if self.busy():event.ignore();self.status.setText("Cancel and wait for worker completion.")
        else:super().closeEvent(event)

def project_key(s):
    if s is None:return None
    im=s.project.photo if s.project.photo is not None else s.project.stencil
    return (id(s),hash_bytes(png(im)) if im is not None else None)

def launch_for_studio(studio,fresh=True):
    """Every normal generation button must enter the winner workflow, not old Lab."""
    panel=getattr(studio.window(),"alphonse",None)
    if panel is None:
        studio.message("Director sidebar unavailable. Check Director installation; no legacy fallback.")
        return
    if studio.project.photo is None and studio.project.stencil is None:
        studio.message("Import a photo or stencil in Studio first.")
        return
    try:
        key,note=getattr(panel,"_ensemble_draft",(None,""))
        Workshop(panel,studio,note if key==project_key(studio) else "",fresh=fresh).exec()
    except Exception as e:QMessageBox.warning(panel,"Director 8.1",str(e))

def attach(panel):
    """Retain chat and animations; only current-project instructions are used."""
    if getattr(panel,"_ensemble_attached",False):return
    panel._ensemble_attached=True
    b=QPushButton("Direct / revise stencil");b.setObjectName("primary")
    panel.layout().addWidget(b)
    def draft(message):
        panel._ensemble_draft=(project_key(panel.window.current()),message)
        panel.status.setText("Direction ready · Create stencil or Direct / revise.")
    panel.message_submitted.connect(draft)
    def launch():
        s=panel.window.current()
        if s is None or panel.window.stack.currentIndex()!=0:panel.status.setText("Open a Studio project first.");return
        launch_for_studio(s,fresh=False)
    b.clicked.connect(launch);panel.status.setText("Director 8.3 · Mage / Klein · Makeup Chair.")
