"""Modal, text-only vision director with candidate review and existing approval path."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QCheckBox,QPlainTextEdit,QMessageBox,QProgressBar)
from ..ui import Preview
from .direction30 import Session,MATERIALS
from .dialog import ROOT
from ...babies57.jobs import Work

def btn(layout,label,fn):
    b=QPushButton(label);b.clicked.connect(fn);layout.addWidget(b);return b

class Director(QDialog):
    def __init__(self,host):
        super().__init__(host);self.host=host;self.work=None;self.session=None;self.phase=None;self.cancelled=False
        self.setWindowTitle("Alphonse · Intelligent Art Direction 30.1");self.resize(1150,800)
        v=QVBoxLayout(self)
        intro=QLabel("Portraits · Alphonse reads your photograph, prepares actual FLUX directions, and critiques the finished stencil. Your current preview and Studio stay unchanged until you choose a candidate.")
        intro.setWordWrap(True);v.addWidget(intro)
        options=QHBoxLayout();v.addLayout(options);options.addWidget(QLabel("Engraving material"))
        self.material=QComboBox();self.material.addItems(MATERIALS);self.material.setCurrentText("glass");options.addWidget(self.material)
        self.qwen=QCheckBox("Use Qwen3:8b to refine Gemma's wording (slower)");options.addWidget(self.qwen)
        self.analyze_btn=btn(options,"Read photograph",self.analyze)
        self.resume_btn=btn(v,"Resume last matching candidate (no new render)",self.resume)
        row=QHBoxLayout();v.addLayout(row,1)
        self.views=[]
        for title in ("Source photograph","First candidate","Revision candidate"):
            col=QVBoxLayout();row.addLayout(col,1);col.addWidget(QLabel(title));view=Preview("Not generated");col.addWidget(view,1);self.views.append(view)
        self.views[0].set_image(host.source)
        display=QHBoxLayout();v.addLayout(display)
        display.addWidget(QLabel("Candidate view:"))
        self.view_mode=QComboBox();self.view_mode.addItems(["Print proof","Raw illustration"]);display.addWidget(self.view_mode);self.view_mode.currentIndexChanged.connect(self.refresh_candidates)
        display.addWidget(QLabel("Select:"))
        self.select=QComboBox();display.addWidget(self.select)
        self.transcript=QPlainTextEdit();self.transcript.setReadOnly(True);self.transcript.setMaximumHeight(150);v.addWidget(self.transcript)
        v.addWidget(QLabel("Alphonse's proposed drawing direction (edit before generating)"))
        self.direction=QPlainTextEdit();self.direction.setMaximumHeight(100);v.addWidget(self.direction)
        self.status=QLabel("CPU vision analysis may take several minutes; no model downloads. Optional extra Makeup GPU pass disabled in this mode to limit generation to two attempts.")
        self.status.setWordWrap(True);v.addWidget(self.status)
        self.progress=QProgressBar();self.progress.setRange(0,100);self.progress.setValue(0);v.addWidget(self.progress)
        controls=QHBoxLayout();v.addLayout(controls)
        self.generate_btn=btn(controls,"Generate directed stencil",self.generate)
        self.revise_btn=btn(controls,"Generate manual revision",self.revise)
        self.keep_btn=btn(controls,"Use selected candidate in Gold preview",self.keep)
        self.cancel_btn=btn(controls,"Cancel current work",self.cancel)
        self.close_btn=btn(controls,"Close",self.reject)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.sync()
    def sync(self):
        idle=self.work is None;s=self.session
        self.material.setEnabled(idle and s is None);self.qwen.setEnabled(idle and s is None)
        self.analyze_btn.setEnabled(idle and (s is None or not s.attempts))
        self.resume_btn.setEnabled(idle and s is None)
        self.generate_btn.setEnabled(idle and s is not None and s.plan is not None and s.attempts==0)
        self.revise_btn.setEnabled(idle and s is not None and s.attempts==1 and bool(s.candidates))
        self.keep_btn.setEnabled(idle and s is not None and bool(s.candidates))
        self.cancel_btn.setEnabled(not idle);self.close_btn.setEnabled(idle)
        self.direction.setEnabled(idle);self.select.setEnabled(idle);self.view_mode.setEnabled(idle)
    def begin(self,phase,fn):
        if self.work:return
        self.phase=phase;self.cancelled=False;self.progress.setRange(0,0)
        self.work=Work(fn);self.sync();self.work.start();self.timer.start(100)
    def error(self,exc):QMessageBox.warning(self,"Alphonse Art Direction",str(exc))
    def analyze(self):
        try:
            if self.host.work:raise ValueError("Wait for the existing Gold generation.")
            if self.session is None:
                h=self.host;s=h.current_settings24();s.validate()
                cache=getattr(h,"crop_cache24",None)
                if cache is not None:
                    from .crop24 import analysis_key
                    if cache.key!=analysis_key(h.source,s):cache=None
                self.session=Session(ROOT,h.source,s,material=self.material.currentText(),qwen=self.qwen.isChecked(),
                    face_lock=h.lock_faces.isChecked(),threshold=h.threshold.value(),face_detail=h.face_detail23.value(),
                    cache=cache,manual=getattr(h,"manual_mask25",None) if s.manual_mask_sha else None)
            self.begin("plan",self.session.analyze)
        except Exception as exc:self.error(exc)
    def resume(self):
        try:
            if self.host.work or self.session is not None:return
            h=self.host;s=h.current_settings24();s.validate()
            cache=getattr(h,"crop_cache24",None)
            if cache is not None:
                from .crop24 import analysis_key
                if cache.key!=analysis_key(h.source,s):cache=None
            self.session=Session.resume_latest(ROOT,h.source,s,face_lock=h.lock_faces.isChecked(),threshold=h.threshold.value(),face_detail=h.face_detail23.value(),cache=cache,manual=getattr(h,"manual_mask25",None) if s.manual_mask_sha else None)
            self.material.setCurrentText(self.session.material);self.qwen.setChecked(self.session.qwen)
            self.refresh_candidates()
            review=self.session.review;entry=self.session.data["attempts"][0]
            self.transcript.setPlainText("Prior candidate restored.\n"+("\n".join(review["issues"]) if review else "Critique unavailable: "+entry.get("review_error","No review.")))
            self.direction.setPlainText(review["revision"] if review else "")
            self.direction.setPlaceholderText("Type the corrections you want to make to the first candidate.")
            self.status.setText("Type your desired corrections, then Generate manual revision. First candidate is preserved.")
            self.sync()
        except Exception as exc:self.error(exc)
    def generate(self):
        self.render(False)
    def revise(self):
        self.render(True)
    def render(self,revision):
        if self.session is None:return
        direction=self.direction.toPlainText().strip()
        if not direction:return self.error("Enter a drawing direction first.")
        if revision:
            title="Generate one targeted revision?"
            text="This is a new full rendering with a focused corrective prompt, not a masked edit. It may alter other regions. The first candidate remains available. For precise protected regions use the existing Interactive Artist."
        else:
            title="Generate directed portrait?"
            text="Send the edited direction to your existing Gold generator? Original settings and adapter retained; extra Makeup GPU pass disabled."
        if QMessageBox.question(self,title,text)!=QMessageBox.StandardButton.Yes:return
        self.begin("revision" if revision else "generation",lambda emit,cancel:self.session.generate(direction,emit,cancel))
    def cancel(self):
        if self.work:
            self.cancelled=True;self.work.cancel();self.status.setText("Stopping after the current local operation. Ollama may finish its current request first.");self.cancel_btn.setEnabled(False)
    def refresh_candidates(self,*_):
        if not self.session:return
        mode="proof" if self.view_mode.currentIndex()==0 else "raw"
        for i,c in enumerate(self.session.candidates):self.views[i+1].set_image(c[mode])
        if self.select.count()!=len(self.session.candidates):
            last=self.select.currentIndex();self.select.clear()
            for i in range(len(self.session.candidates)):self.select.addItem("First candidate" if i==0 else "Revision candidate")
            if last>=0:self.select.setCurrentIndex(last)
    def poll(self):
        import queue
        if self.work is None:return
        while True:
            try:event=self.work.events.get_nowait()
            except queue.Empty:return
            if event[0]=="progress":
                args=event[1];self.status.setText(str(args[0]))
                if len(args)>=3:self.progress.setRange(0,int(args[2]));self.progress.setValue(int(args[1]))
                else:self.progress.setRange(0,0)
            elif event[0]=="terminal":
                _,result,error=event;self.timer.stop();self.work.join();self.work=None
                self.progress.setRange(0,100);self.progress.setValue(0 if error or self.cancelled else 100)
                self.refresh_candidates()
                if error:
                    self.status.setText(error.splitlines()[0]);self.transcript.appendPlainText(error.splitlines()[0])
                elif self.phase=="plan":
                    self.transcript.setPlainText("Observed: "+"\n• ".join([""]+result["observations"])+"\nUncertainty: "+result["uncertainty"]+
                        "\nAcademy: "+self.session.knowledge["status"]+" ("+str(len(self.session.knowledge["rules"]))+" rules)")
                    self.direction.setPlainText(result["direction"])
                    self.status.setText("Review or edit the actual generation direction. No stencil has been changed.")
                else:
                    review=self.session.review;entry=self.session.data["attempts"][-1]
                    if review:
                        self.transcript.appendPlainText("\nCandidate "+str(len(self.session.candidates))+" review ("+review["verdict"]+"):\n• "+"\n• ".join(review["issues"])+"\nUncertainty: "+review["uncertainty"])
                        self.direction.setPlainText(review["revision"])
                    else:
                        self.transcript.appendPlainText("\nCritique unavailable: "+entry.get("review_error","No review."))
                        self.direction.clear()
                    self.direction.setPlaceholderText("Type the corrections you want to make to the first candidate.")
                    self.status.setText("Candidate saved for manual comparison. No automatic approval. "+str(self.session.dest))
                if self.cancelled:self.status.setText("Cancelled. Existing artwork and any completed candidates are preserved.")
                self.sync();return
    def keep(self):
        try:
            if self.work or not self.session or self.select.currentIndex()<0:return
            if self.host.work:raise ValueError("Gold is busy.")
            if QMessageBox.question(self,"Change Gold preview?","Load the selected candidate into the existing Gold preview? This does not replace Studio artwork; Use in Studio remains a separate approval.")!=QMessageBox.StandardButton.Yes:return
            r,raw=self.session.choose(self.select.currentIndex())
            self.host.load_take(r,raw);self.accept()
        except Exception as exc:self.error(exc)
    def reject(self):
        if self.work:self.cancel();return
        super().reject()
    def closeEvent(self,e):
        if self.work:e.ignore();self.cancel()
        else:super().closeEvent(e)

def attach(host,prep,menu):
    def launch():
        if host.work:return
        if host.subject18.currentData()!="Portraits":
            QMessageBox.information(host,"Alphonse Art Direction","Select Portraits first. Other subject generation routes are unchanged.");return
        d=Director(host);d.exec();d.deleteLater()
    b=btn(prep,"Alphonse · Read photo and direct stencil…",launch)
    existing=next((a.menu() for a in menu.actions() if a.text()=="Alphonse art direction"),None)
    m=existing or menu.addMenu("Alphonse art direction")
    a=m.addAction("Read photo and direct stencil…");a.triggered.connect(b.click)
    # Use the host's established menu sync mechanism to reflect worker state.
    host._menus26.append((a,b))
    def sync(*_):
        b.setEnabled(host.work is None);a.setEnabled(b.isEnabled())
    m.aboutToShow.connect(sync)
    host.subject18.currentIndexChanged.connect(sync)
