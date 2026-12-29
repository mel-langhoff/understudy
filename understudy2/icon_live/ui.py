"""Single-take generation and explicit approval. Uses the host's current Qt theme."""
from pathlib import Path
import os
from PIL import Image
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QPixmap,QImage
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,QComboBox,QSpinBox,
    QCheckBox,QDoubleSpinBox,QPlainTextEdit,QProgressBar,QMessageBox,QFileDialog,QSlider,QSizePolicy)
from .core import run,proof,commit,fingerprint,save_approval

def pix(im):
    a=im.convert("RGB");return QPixmap.fromImage(QImage(a.tobytes(),a.width,a.height,a.width*3,QImage.Format.Format_RGB888).copy())
class Preview(QLabel):
    def __init__(self,text):
        super().__init__(text);self.canvas=None;self.setMinimumSize(180,200);self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored);self.setAlignment(Qt.AlignmentFlag.AlignCenter)
    def set_image(self,im):
        self.canvas=pix(im) if im is not None else None
        if im is None:self.clear();self.setText("Generate a stencil")
        else:self.fit()
    def fit(self):
        if self.canvas is not None:self.setPixmap(self.canvas.scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    def resizeEvent(self,e):
        super().resizeEvent(e);self.fit()
class IconDialog(QDialog):
    def __init__(self,studio,source):
        super().__init__(studio);self.studio=studio;self.source=source.copy();self.source_hash=fingerprint(source);self.stencil_hash=fingerprint(getattr(studio.project,"stencil",None))
        self.raw=None;self.original_take=None;self.record=None;self.work=None;self.closing=False
        self.setWindowTitle("Alphonse · Icon 3.0 — Photography First");self.resize(1150,850)
        layout=QVBoxLayout(self);row=QHBoxLayout();layout.addLayout(row,1)
        for name,attr in (("Prepared photograph","left"),("Candidate stencil","right")):
            box=QVBoxLayout();box.addWidget(QLabel(name));view=Preview("Generate a stencil");box.addWidget(view,1);setattr(self,attr,view);row.addLayout(box,1)
        self.left.set_image(self.source)
        f=QFormLayout();layout.addLayout(f)
        self.edge=QComboBox();self.edge.addItems(["640","512","768","384"]);f.addRow("Resolution (long edge)",self.edge)
        self.strength=QDoubleSpinBox();self.strength.setRange(.5,1.);self.strength.setSingleStep(.05);self.strength.setValue(.7);f.addRow("Icon strength",self.strength)
        self.isolate=QCheckBox("Remove background with local model");f.addRow(self.isolate)
        self.guidance=QCheckBox("Photography First · source-derived facial guide");self.guidance.setChecked(True);f.addRow(self.guidance)
        self.lock_faces=QCheckBox("Likeness Lock · preserve detected facial geometry (CPU)");self.lock_faces.setChecked(True);f.addRow(self.lock_faces)
        self.repair=QCheckBox("Try one guarded Mage face correction (single human face)");f.addRow(self.repair)
        self.seed=QSpinBox();self.seed.setRange(0,2147483647);self.seed.setValue(42);f.addRow("Seed",self.seed)
        self.notes=QPlainTextEdit();self.notes.setPlaceholderText("Optional: remove the background, lighten the bandana…");self.notes.setMaximumHeight(66);f.addRow("Artistic direction",self.notes)
        self.binary=QCheckBox("Pure black & white proof");self.binary.setChecked(True);self.binary.toggled.connect(self.refresh)
        self.threshold=QSlider(Qt.Orientation.Horizontal);self.threshold.setRange(1,254);self.threshold.setValue(128);self.threshold.valueChanged.connect(self.refresh)
        self.level=QLabel("128");tr=QHBoxLayout();tr.addWidget(self.binary);tr.addWidget(self.threshold,1);tr.addWidget(self.level);layout.addLayout(tr)
        self.bypass=QCheckBox("Use uncorrected generation instead");self.bypass.setEnabled(False);self.bypass.toggled.connect(self.refresh);layout.addWidget(self.bypass)
        self.progress=QProgressBar();self.progress.setRange(0,100);self.progress.setValue(0);layout.addWidget(self.progress)
        self.status=QLabel("Ready. One take with your approved Icon Specialist.");self.status.setWordWrap(True);layout.addWidget(self.status)
        actions=QHBoxLayout();layout.addLayout(actions)
        def btn(name,fn):
            b=QPushButton(name);b.clicked.connect(fn);actions.addWidget(b);return b
        self.generate_btn=btn("Generate stencil",self.generate);self.generate_btn.setObjectName("primary")
        self.cancel_btn=btn("Cancel",self.cancel);self.cancel_btn.setEnabled(False)
        self.apply_btn=btn("Use in Studio",self.apply);self.apply_btn.setEnabled(False)
        self.save_btn=btn("Save PNG",self.save);self.save_btn.setEnabled(False)
        self.folder_btn=btn("Open run folder",self.open_folder);self.folder_btn.setEnabled(False)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll)
    def busy(self,v):
        for x in (self.edge,self.strength,self.isolate,self.guidance,self.lock_faces,self.repair,self.seed,self.notes,self.generate_btn,self.binary,self.threshold):x.setEnabled(not v)
        self.bypass.setEnabled(not v and self.original_take is not None)
        self.cancel_btn.setEnabled(v);self.apply_btn.setEnabled(not v and self.raw is not None);self.save_btn.setEnabled(not v and self.raw is not None)
    def generate(self):
        if self.work:return
        if len(self.notes.toPlainText())>1000:return QMessageBox.warning(self,"Artistic direction","Use at most 1000 characters.")
        from ..babies57.jobs import Work
        source=self.source.copy();edge=int(self.edge.currentText());seed=self.seed.value();notes=self.notes.toPlainText()
        strength=self.strength.value();remove=self.isolate.isChecked();repair=self.repair.isChecked();lock_faces=self.lock_faces.isChecked();photo_first=self.guidance.isChecked()
        self.work=Work(lambda emit,cancel:run(source,edge,seed,notes,emit,cancel,strength=strength,remove_background=remove,face_repair=repair,lock_faces=lock_faces,photo_first=photo_first))
        self.busy(True);self.progress.setRange(0,0);self.status.setText("Preparing generation…")
        self.work.start();self.timer.start(100)
    def cancel(self):
        if self.work:self.work.cancel();self.cancel_btn.setEnabled(False);self.status.setText("Cancelling current job…")
    def poll(self):
        import queue
        if not self.work:return
        while True:
            try:event=self.work.events.get_nowait()
            except queue.Empty:return
            if event[0]=="progress":
                msg,n,total=event[1];self.status.setText(msg)
                self.progress.setRange(0,total if total else 0)
                if total:self.progress.setValue(n)
            elif event[0]=="terminal":
                _,record,error=event
                self.timer.stop();self.work.join();self.work=None
                self.progress.setRange(0,100)
                if record and record.get("status")=="complete":
                    try:
                        with Image.open(record["raw"]) as im:self.raw=im.convert("RGB")
                        self.original_take=None
                        if record["raw"]!=record["initial_raw"]:
                            with Image.open(record["initial_raw"]) as im:self.original_take=im.convert("RGB")
                        self.bypass.setChecked(False)
                        self.record=record;self.refresh();self.progress.setValue(100)
                        with Image.open(Path(record["folder"])/"prepared.png") as im:self.left.set_image(im)
                        parts=[f"{'REVIEW REQUIRED' if record.get('likeness_review_required') else 'Ready for artist review'} · {record['proof_ink']:.1%} black ink"]
                        for key in ("preparation","source_guidance","likeness","correction"):
                            item=record.get(key,{})
                            if item.get("status") not in (None,"disabled"):
                                name="Likeness Lock" if key=="likeness" else key
                                parts.append(name+": "+item["status"]+(f" ({item['corrected_faces']} faces)" if "corrected_faces" in item else "")+(" — "+item["reason"] if "reason" in item else ""))
                        crit=record.get("critic",{});errors=crit.get("proof",{}).get("errors",[])
                        if errors:parts.append("Critic: "+", ".join(errors))
                        if "unavailable" in crit:parts.append("Critic unavailable; see report")
                        self.status.setText(" | ".join(parts))
                    except Exception as e:self.status.setText(str(e))
                else:
                    self.progress.setValue(0);self.status.setText("Previous artwork unchanged. "+str(error or (record or {}).get("error","Cancelled")))
                if record:self.last_folder=Path(record["folder"]);self.folder_btn.setEnabled(True)
                self.busy(False)
                if self.closing:super().reject()
                return
    def candidate(self):
        if self.raw is None:raise ValueError("Generate a stencil first.")
        im=self.original_take if self.bypass.isChecked() and self.original_take is not None else self.raw
        return proof(im,self.threshold.value()) if self.binary.isChecked() else im.copy()
    def refresh(self,*_):
        self.level.setText(str(self.threshold.value()))
        if self.raw is not None:self.right.set_image(self.candidate())
    def apply(self):
        try:
            im=self.candidate()
            if QMessageBox.question(self,"Apply stencil?","Replace Studio's working stencil with this candidate?")==QMessageBox.StandardButton.Yes:
                commit(self.studio,im,self.source_hash,self.stencil_hash)
                # A report-write failure must not claim Studio artwork was unchanged.
                try:
                    self.record["approved_variant"]="original" if self.bypass.isChecked() else "selected"
                    if hasattr(self,"ink_mode"):self.record["approved_ink_finish"]=self.ink_mode.currentText()
                    if hasattr(self,"face_detail23"):self.record["approved_face_preservation"]=self.face_detail23.value()
                    save_approval(self.record,im,self.threshold.value(),"binary" if self.binary.isChecked() else "raw")
                except Exception as e:QMessageBox.warning(self,"Artwork applied",f"Studio updated; approval log could not be written: {e}")
                self.accept()
        except Exception as e:QMessageBox.warning(self,"Icon Specialist",str(e))
    def save(self):
        try:
            f,_=QFileDialog.getSaveFileName(self,"Save candidate",str(Path.home()/"Icon-Stencil.png"),"PNG (*.png)")
            if f:self.candidate().save(f if f.lower().endswith(".png") else f+".png","PNG")
        except Exception as e:QMessageBox.warning(self,"Save failed",str(e))
    def open_folder(self):
        if hasattr(self,"last_folder"):os.startfile(str(self.last_folder))
    def reject(self):
        if self.work:
            if QMessageBox.question(self,"Cancel generation?","Cancel the current generation and close after it stops?")==QMessageBox.StandardButton.Yes:self.closing=True;self.cancel()
        else:super().reject()
    def closeEvent(self,e):
        if self.work:e.ignore();self.reject()
        else:super().closeEvent(e)
