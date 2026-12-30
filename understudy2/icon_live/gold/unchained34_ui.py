"""Explicit one-render workflow with separate raw and proof previews."""
from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QCheckBox,QComboBox,QPlainTextEdit,QProgressBar,QSlider,QMessageBox)
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from ..ui import Preview
from ...babies57.jobs import Work
from .dialog import ROOT
from .unchained34 import Session,BASE_PROMPT,stats

def button(layout,text,fn):
    w=QPushButton(text);layout.addWidget(w);w.clicked.connect(fn);return w

class Unchained(QDialog):
    def __init__(self,host):
        super().__init__(host);self.host=host;self.work=None;self.phase=None;self.cancelled=False
        # Read the existing sampler widgets directly, independent of stale style/crop settings.
        from .engine import Settings
        s=Settings(edge=int(host.edge.currentText()),seed=host.seed.value(),strength=host.strength.value(),
                   cfg=host.cfg.value(),denoise=host.denoise.value(),steps=host.steps.value())
        self.session=Session(ROOT,host.source,s,threshold=host.threshold.value(),face_detail=host.face_detail23.value())
        self.setWindowTitle("Icon 34 · Unchained");self.resize(1150,800)
        v=QVBoxLayout(self)
        intro=QLabel("One photo. One Icon checkpoint. Optional Alphonse and Makeup. The original drawing remains untouched.")
        intro.setWordWrap(True);v.addWidget(intro)
        sam=QLabel(f"Sampler: {s.edge}px · seed {s.seed} · strength {s.strength:g} · denoise {s.denoise:g} · CFG {s.cfg:g} · {s.steps} steps")
        sam.setWordWrap(True);v.addWidget(sam)
        options=QHBoxLayout();v.addLayout(options)
        self.directed=QCheckBox("Alphonse direction before draw (CPU, slower)");options.addWidget(self.directed)
        self.generate_btn=button(options,"Draw Icon",self.generate)
        images=QHBoxLayout();v.addLayout(images,1)
        self.views=[]
        for name in ("Source photograph","Raw illustration","Binary print proof"):
            col=QVBoxLayout();images.addLayout(col,1);col.addWidget(QLabel(name));p=Preview("Not generated")
            col.addWidget(p,1);self.views.append(p)
        self.views[0].set_image(self.session.photo)
        options2=QHBoxLayout();v.addLayout(options2);options2.addWidget(QLabel("Artwork"))
        self.variant=QComboBox();self.variant.addItem("Original AI","original");options2.addWidget(self.variant)
        self.variant.currentIndexChanged.connect(self.refresh)
        options2.addWidget(QLabel("Proof threshold"))
        self.threshold=QSlider(Qt.Orientation.Horizontal);self.threshold.setRange(1,254);self.threshold.setValue(self.session.threshold);options2.addWidget(self.threshold,1)
        self.level=QLabel(str(self.threshold.value()));options2.addWidget(self.level);self.threshold.valueChanged.connect(self.refresh)
        options3=QHBoxLayout();v.addLayout(options3)
        self.makeup_btn=button(options3,"Try Makeup (optional)",self.makeup)
        self.review_btn=button(options3,"Ask Alphonse to critique",self.critique)
        self.folder_btn=button(options3,"Open saved files",self.open_folder)
        self.notes=QPlainTextEdit();self.notes.setReadOnly(True);self.notes.setMaximumHeight(130)
        self.notes.setPlainText("Baseline prompt: "+BASE_PROMPT);v.addWidget(self.notes)
        self.status=QLabel("Ready · no automatic repair, no automatic GPU retry");self.status.setWordWrap(True);v.addWidget(self.status)
        self.progress=QProgressBar();self.progress.setRange(0,100);v.addWidget(self.progress)
        actions=QHBoxLayout();v.addLayout(actions)
        self.keep_btn=button(actions,"Use viewed proof in Gold",self.keep)
        self.cancel_btn=button(actions,"Cancel work",self.cancel)
        self.close_btn=button(actions,"Close",self.reject)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.sync()
    def sync(self):
        idle=self.work is None;s=self.session;ready=s.raw is not None
        self.directed.setEnabled(idle and not s.started);self.generate_btn.setEnabled(idle and not s.started)
        self.makeup_btn.setEnabled(idle and ready and not s.makeup_tried)
        self.review_btn.setEnabled(idle and ready);self.keep_btn.setEnabled(idle and ready)
        self.variant.setEnabled(idle and ready);self.threshold.setEnabled(idle and ready);self.folder_btn.setEnabled(idle and s.folder is not None)
        self.cancel_btn.setEnabled(not idle and not self.cancelled);self.close_btn.setEnabled(idle)
    def begin(self,phase,fn):
        if self.work or self.host.work:return
        self.phase=phase;self.cancelled=False;self.progress.setRange(0,0)
        self.work=Work(fn);self.sync();self.work.start();self.timer.start(100)
    def generate(self):
        directed=self.directed.isChecked()
        self.begin("generate",lambda emit,cancel:self.session.generate(directed,emit,cancel))
    def makeup(self):
        self.begin("makeup",self.session.makeup)
    def critique(self):
        variant=self.variant.currentData();threshold=self.threshold.value()
        self.begin("critique",lambda emit,cancel:self.session.critique(variant,threshold,emit,cancel))
    def refresh(self,*_):
        self.level.setText(str(self.threshold.value()))
        if self.session.raw is None:return
        variant=self.variant.currentData()
        raw=self.session.get(variant);proof=self.session.proof(variant,self.threshold.value())
        self.views[1].set_image(raw);self.views[2].set_image(proof)
    def poll(self):
        import queue
        if not self.work:return
        while True:
            try:event=self.work.events.get_nowait()
            except queue.Empty:return
            if event[0]=="progress":
                a=event[1];self.status.setText(str(a[0]))
                if len(a)>=3 and int(a[2])>0:self.progress.setRange(0,int(a[2]));self.progress.setValue(int(a[1]))
                elif hasattr(a[0],"percent"):self.progress.setRange(0,100);self.progress.setValue(a[0].percent)
                else:self.progress.setRange(0,0)
            elif event[0]=="terminal":
                _,result,error=event;self.timer.stop();self.work.join();self.work=None
                self.progress.setRange(0,100);self.progress.setValue(0 if error or self.cancelled else 100)
                if self.phase=="generate" and self.session.raw is not None:
                    self.notes.setPlainText("Actual FLUX prompt:\n"+self.session.settings.prompt_text)
                    self.status.setText("Raw and binary proof ready. Compare before requesting Makeup.")
                elif self.phase=="makeup" and not error:
                    r=self.session.data.get("makeup",{})
                    self.notes.appendPlainText("\nMakeup: "+str(r.get("status"))+" "+str(r.get("reason","")))
                    if self.session.corrected is not None and self.variant.findData("makeup")<0:
                        self.variant.addItem("Makeup candidate","makeup")
                        self.variant.setCurrentIndex(self.variant.findData("makeup"))
                    self.status.setText("Makeup attempt finished. Original AI preserved.")
                elif self.phase=="critique" and not error:
                    self.notes.appendPlainText("\nAlphonse · "+str(result["verdict"])+"\n"+"\n".join(result["issues"])+"\n"+result["uncertainty"]+"\nSuggested revision: "+result["revision"])
                    self.status.setText("Critique is advisory. No automatic redraw or approval.")
                if error:self.notes.appendPlainText("\n"+str(error).splitlines()[0]);self.status.setText("Stopped. "+str(error).splitlines()[0])
                if self.cancelled:self.status.setText("Cancelled. Existing images preserved; check ComfyUI if rendering was interrupted.")
                self.refresh();self.sync();return
    def open_folder(self):
        if self.session.folder:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.session.folder)))
    def keep(self):
        try:
            if self.work or self.host.work:return
            if QMessageBox.question(self,"Use proof?","Load the selected artwork and Original ink finish in Gold? Studio approval remains separate.")!=QMessageBox.StandardButton.Yes:return
            r,im=self.session.choose(self.variant.currentData(),self.threshold.value())
            h=self.host;h.ink_mode.setCurrentText("Original");h.threshold.setValue(self.threshold.value());h.binary.setChecked(True)
            h.load_take(r,im);self.accept()
        except Exception as exc:QMessageBox.warning(self,"Icon 34",str(exc))
    def cancel(self):
        if self.work:
            self.cancelled=True;self.work.cancel();self.status.setText("Stopping after current local operation…");self.sync()
    def reject(self):
        if self.work:self.cancel()
        else:super().reject()
    def closeEvent(self,event):
        if self.work:event.ignore();self.cancel()
        else:super().closeEvent(event)

def attach(host,prep,menu):
    def launch():
        if host.work:return
        if host.subject18.currentData()!="Portraits":
            QMessageBox.information(host,"Icon 34","Select Portraits first.");return
        try:
            modal=Unchained(host)
            from .layout26 import scroll_dialog
            scroll_dialog(modal);modal.exec();modal.deleteLater()
        except Exception as exc:QMessageBox.warning(host,"Icon 34",str(exc))
    b=button(prep,"Icon 34 · Unchained…",launch)
    m=next((x.menu() for x in menu.actions() if x.text()=="Alphonse art direction"),None)
    if m is None:m=menu.addMenu("Alphonse art direction")
    a=m.addAction("Icon 34 · Unchained…");a.triggered.connect(b.click);host._menus26.append((a,b))
    def sync(*_):
        b.setEnabled(host.work is None and host.subject18.currentData()=="Portraits");a.setEnabled(b.isEnabled())
    m.aboutToShow.connect(sync);host.subject18.currentIndexChanged.connect(sync);sync()
