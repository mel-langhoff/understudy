"""Separate opt-in Gold production modal, using the existing worker and preview."""
from PySide6.QtWidgets import QMessageBox
from .direction30_ui import Director,btn
from .direction33 import Session,ICON
from .dialog import ROOT

class Production(Director):
    def __init__(self,host):
        super().__init__(host)
        self.setWindowTitle("Alphonse · Icon 33 Production")
        self.resume_btn.hide()
        self.analyze_btn.setText("Act I · Read photograph")
        self.generate_btn.setText("Direct production")
        self.revise_btn.setText("One optional redraw")
        self.keep_btn.setText("Use viewed proof in Gold")
        self.view_mode.blockSignals(True)
        self.view_mode.clear()
        self.view_mode.addItems(["Regional proof","Original proof","Makeup illustration","Initial AI"])
        self.view_mode.blockSignals(False)
        self.status.setText("Icon 33 · dedicated Icon checkpoint 4c93a5c3. Three local vision calls per first production; no downloads or automatic approval.")
        self.transcript.setMaximumHeight(230)
        # Replace the original modal's explanatory label without changing its layout.
        for i in range(self.layout().count()):
            w=self.layout().itemAt(i).widget()
            if w and hasattr(w,"text") and w.text().startswith("Portraits · Alphonse reads"):
                w.setText("Icon 33 · Alphonse plans from the prepared photo, supervises Makeup, directs bounded regional ink recovery and reviews the final proof. Original routes and takes stay intact.")
    def analyze(self):
        try:
            if self.host.work:raise ValueError("Wait for the current Gold job.")
            if self.session is None:
                h=self.host;s=h.current_settings24();s.validate()
                self.session=Session(ROOT,h.source,s,material=self.material.currentText(),qwen=self.qwen.isChecked(),
                    face_lock=h.lock_faces.isChecked(),threshold=h.threshold.value(),face_detail=h.face_detail23.value(),
                    cache=getattr(h,"crop_cache24",None),manual=getattr(h,"manual_mask25",None) if s.manual_mask_sha else None)
            self.begin("plan",self.session.analyze)
        except Exception as e:self.error(e)
    def render(self,revision):
        if not self.session:return
        direction=self.direction.toPlainText().strip()
        if not direction:return self.error("Enter a drawing direction first.")
        title="One bounded redraw?" if revision else "Start directed production?"
        msg=("This is a whole-image redraw, not a masked GPU edit. The first proof stays available. " if revision else
             "Alphonse will direct the existing Gold generator using the verified Icon checkpoint, then supervise Makeup and review the proof. ")
        msg+="Regional CPU recovery is bounded. Nothing is automatically approved."
        if QMessageBox.question(self,title,msg)!=QMessageBox.StandardButton.Yes:return
        self.begin("revision" if revision else "generation",lambda emit,cancel:self.session.generate(direction,emit,cancel))
    def refresh_candidates(self,*args):
        if not self.session:return
        mode=("proof","original","raw","initial")[self.view_mode.currentIndex()] if self.view_mode.currentIndex()>=0 else "proof"
        for i,c in enumerate(self.session.candidates):self.views[i+1].set_image(c[mode])
        if self.select.count()!=len(self.session.candidates):
            last=self.select.currentIndex();self.select.clear()
            for i in range(len(self.session.candidates)):self.select.addItem("First production" if not i else "Redraw")
            if last>=0:self.select.setCurrentIndex(last)
    def poll(self):
        was=self.work;phase=self.phase
        super().poll()
        if was and self.work is None and self.session and phase=="plan" and self.session.plan:
            self.views[0].set_image(self.session.prepared)
        if was and self.work is None and self.session and phase!="plan" and self.session.candidates:
            entry=self.session.data["attempts"][-1]
            if entry.get("status")!="complete":return
            review=entry.get("review")
            sup=entry.get("supervision")
            metrics=entry.get("critic",{})
            regional=entry.get("regional",{})
            lines=["\nAct II · Supervision"]
            if sup:
                lines.extend(sup["issues"])
                for r in sup["regions"]:lines.append(r["region"]+" · "+r["action"]+" · "+r["reason"])
            else:lines.append(entry.get("supervision_error","Not completed."))
            lines.extend(["\nMakeup: "+str(metrics.get("makeup_status","unknown")),"Regional pixels recovered: "+str(regional.get("added_pixels",0)),
                          "Critic · identity not verified; review visually."])
            if metrics.get("makeup_reason"):lines.append(metrics["makeup_reason"])
            self.transcript.appendPlainText("\n".join(lines))
            if not review and sup and sup.get("revision"):self.direction.setPlainText(sup["revision"])
            self.direction.setPlaceholderText("Optional focused whole-image revision, or select a proof.")
            if not self.cancelled:self.status.setText("Review the original and regional proofs. Select one; no automatic approval.")
    def keep(self):
        try:
            if self.work or not self.session or self.select.currentIndex()<0:return
            if self.host.work:raise ValueError("Gold is busy.")
            if self.view_mode.currentIndex()>1:raise ValueError("Select Regional proof or Original proof before adopting.")
            regional=self.view_mode.currentIndex()==0
            if QMessageBox.question(self,"Load reviewed proof?","Load this proof into Gold preview? Use in Studio remains a separate approval.")!=QMessageBox.StandardButton.Yes:return
            r,raw=self.session.choose(self.select.currentIndex(),regional)
            h=self.host
            h.binary.setChecked(True)
            h.load_take(r,raw)
            # Preview recomputes normally if the user changes controls or edits raw.
            self.accept()
        except Exception as e:self.error(e)
def attach(host,prep,menu):
    def launch():
        if host.work:return
        if host.subject18.currentData()!="Portraits":
            QMessageBox.information(host,"Icon 33","Select Portraits first.");return
        modal=Production(host)
        from .layout26 import scroll_dialog
        scroll_dialog(modal);modal.exec();modal.deleteLater()
    b=btn(prep,"Alphonse · Icon 33 Production…",launch)
    m=next((x.menu() for x in menu.actions() if x.text()=="Alphonse art direction"),None)
    if m is None:m=menu.addMenu("Alphonse art direction")
    a=m.addAction("Icon 33 Production…");a.triggered.connect(b.click)
    host._menus26.append((a,b))
    def sync(*_):
        b.setEnabled(host.work is None and host.subject18.currentData()=="Portraits");a.setEnabled(b.isEnabled())
    m.aboutToShow.connect(sync);host.subject18.currentIndexChanged.connect(sync);sync()
