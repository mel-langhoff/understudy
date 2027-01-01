"""Explicit one-render workflow with separate raw and proof previews."""
from PySide6.QtCore import QTimer,Qt,Signal,QRect,QPoint
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QCheckBox,QComboBox,QPlainTextEdit,QProgressBar,QSlider,QMessageBox,QInputDialog,QSpinBox,QRubberBand)
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from ..ui import Preview
from ...babies57.jobs import Work
from .dialog import ROOT
from .unchained34 import BASE_PROMPT
from . import director341,director342,director343
from .proofs341 import metrics
VERSIONS={"34.1":director341.Session,"34.2":director342.Session,"34.3":director343.Session}
TITLES={"34.1":"Art Direction","34.2":"Director's Cut","34.3":"Rehearsal"}

class RegionPreview(Preview):
    selected=Signal(object)
    def __init__(self,text):
        super().__init__(text);self.can_select=False;self.anchor=None
        self.band=QRubberBand(QRubberBand.Shape.Rectangle,self)
    def mousePressEvent(self,event):
        if self.can_select and self.canvas is not None and event.button()==Qt.MouseButton.LeftButton:
            self.anchor=event.position().toPoint();self.band.setGeometry(QRect(self.anchor,self.anchor));self.band.show()
        else:super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self.anchor is not None:self.band.setGeometry(QRect(self.anchor,event.position().toPoint()).normalized())
    def mouseReleaseEvent(self,event):
        if self.anchor is None:return super().mouseReleaseEvent(event)
        rect=QRect(self.anchor,event.position().toPoint()).normalized();self.anchor=None;self.band.hide()
        pix=self.pixmap()
        if pix is None or pix.isNull():return
        w,h=pix.width()/pix.devicePixelRatio(),pix.height()/pix.devicePixelRatio()
        x,y=(self.width()-w)/2,(self.height()-h)/2
        conv=lambda a,b,c:max(0,min(1000,round(1000*(a-b)/c)))
        box=[conv(rect.left(),x,w),conv(rect.top(),y,h),conv(rect.right()+1,x,w),conv(rect.bottom()+1,y,h)]
        if box[2]-box[0]>=10 and box[3]-box[1]>=10:self.selected.emit(box)


def button(layout,text,fn):
    w=QPushButton(text);layout.addWidget(w);w.clicked.connect(fn);return w

class Unchained(QDialog):
    def __init__(self,host,version):
        super().__init__(host);self.host=host;self.version=version;self.work=None;self.phase=None;self.cancelled=False
        # Read the existing sampler widgets directly, independent of stale style/crop settings.
        from .engine import Settings
        s=Settings(edge=768,seed=42,strength=1.0,cfg=1.5,denoise=.90,steps=20)
        if QMessageBox.question(self,"Sampler","Use tested baseline (768 / 0.90 / 1.0 / seed 42 / 20 steps / CFG 1.5)? Choose No to use current Gold settings.")!=QMessageBox.StandardButton.Yes:
            s=Settings(edge=int(host.edge.currentText()),seed=host.seed.value(),strength=host.strength.value(),cfg=host.cfg.value(),denoise=host.denoise.value(),steps=host.steps.value())
        self.session=VERSIONS[version](ROOT,host.source,s,threshold=host.threshold.value(),face_detail=host.face_detail23.value())
        self.setWindowTitle("Icon "+version+" · "+TITLES[version]);self.resize(1150,800)
        v=QVBoxLayout(self)
        intro=QLabel("One photo. One Icon checkpoint. Optional Alphonse and Makeup. The original drawing remains untouched.")
        intro.setWordWrap(True);v.addWidget(intro)
        sam=QLabel(f"Sampler: {s.edge}px · seed {s.seed} · strength {s.strength:g} · denoise {s.denoise:g} · CFG {s.cfg:g} · {s.steps} steps")
        sam.setWordWrap(True);v.addWidget(sam);self.sampler_label=sam
        options=QHBoxLayout();v.addLayout(options)
        self.directed=QCheckBox("Use approved source direction");options.addWidget(self.directed)
        # Icon Gemma 27B pipeline v1
        brainrow=QHBoxLayout();v.addLayout(brainrow)
        brainrow.addWidget(QLabel("Alphonse vision"))
        self.vision_brain=QComboBox()
        self.vision_brain.addItems(["Local Gemma 4B (CPU)","Gemma 27B (RunPod)"])
        self.vision_brain.setToolTip("Remote vision sends reduced source/artwork previews and lesson context over the existing SSH tunnel. RunPod bills while running. No Pod starts automatically.")
        brainrow.addWidget(self.vision_brain,1)
        self.vision_brain.currentIndexChanged.connect(lambda i:setattr(self.session,"remote_vision",i==1))
        self.session.remote_vision=False
        # Connected Edition 1.0
        import os
        if os.environ.get("UNDERSTUDY_EMPIRE_AUTO")=="1":
            self.vision_brain.setCurrentIndex(1)
        self.examiner=QCheckBox("Examiner · two-pass")
        from ...examiner import enabled as _examiner_enabled
        self.examiner.setChecked(_examiner_enabled(self.session.backstage))
        self.examiner.setToolTip("Re-examine original photo with targeted textbook lessons; adds one local CPU vision pass.")
        v.addWidget(self.examiner)
        self.material=QComboBox();self.material.addItems(list(director341.MATERIALS));options.addWidget(self.material)
        self.material.currentTextChanged.connect(self.change_material)
        self.inspect_btn=button(options,"Read source",self.inspect)
        self.approve_btn=button(options,"Approve inventory",self.approve_inventory)
        self.scholar=QCheckBox("Use approved Scholar lessons");v.addWidget(self.scholar)
        self.study_btn=button(v,"Study a training example…",self.study_example)
        self.inventory=QPlainTextEdit();self.inventory.setPlaceholderText("region | visible fact | complete drawing instruction (one per row)");self.inventory.setMaximumHeight(112)
        v.addWidget(self.inventory)
        self.inventory.textChanged.connect(self.inventory_changed)
        self.generate_btn=button(options,"Draw Icon",self.generate)
        self.reuse_btn=button(options,"Reuse saved 34 raw",self.reuse)
        images=QHBoxLayout();v.addLayout(images,1)
        self.views=[]
        for name in ("Source photograph","Raw illustration","Binary print proof"):
            col=QVBoxLayout();images.addLayout(col,1);col.addWidget(QLabel(name));p=RegionPreview("Not generated") if name=="Raw illustration" else Preview("Not generated")
            col.addWidget(p,1);self.views.append(p)
        self.views[0].set_image(self.session.photo);self.views[1].selected.connect(self.select_region)
        options2=QHBoxLayout();v.addLayout(options2);options2.addWidget(QLabel("Artwork"))
        self.variant=QComboBox();self.variant.addItem("Original AI","original");options2.addWidget(self.variant)
        self.variant.currentIndexChanged.connect(self.refresh)
        options2.addWidget(QLabel("Proof threshold"))
        self.threshold=QSlider(Qt.Orientation.Horizontal);self.threshold.setRange(1,254);self.threshold.setValue(self.session.threshold);options2.addWidget(self.threshold,1)
        self.level=QLabel(str(self.threshold.value()));options2.addWidget(self.level);self.threshold.valueChanged.connect(self.refresh)
        options3=QHBoxLayout();v.addLayout(options3)
        self.recipe=QComboBox();self.recipe.addItem("Original","Original")
        for mode in (("Detailed",) if version=="34.1" else ("Bold","Balanced","Detailed")):self.recipe.addItem(mode,mode)
        options3.addWidget(QLabel("Proof recipe"));options3.addWidget(self.recipe);self.recipe.currentIndexChanged.connect(self.refresh)
        self.region_btn=button(options3,"Whole image",self.clear_region);self.region_btn.setVisible(version!="34.1")
        self.region_label=QLabel("Whole image" if version=="34.1" else "Drag on raw to limit proof changes");options3.addWidget(self.region_label)
        extras=QHBoxLayout();v.addLayout(extras)
        self.width_spin=QSpinBox();self.width_spin.setRange(5,1000);self.width_spin.setValue(80);self.width_spin.setSuffix(" mm");extras.addWidget(QLabel("Print width"));extras.addWidget(self.width_spin)
        self.compare_btn=button(extras,"Save three proofs + metrics",self.compare);self.compare_btn.setVisible(version!="34.1")
        self.route_btn=button(extras,"Review suggested correction",self.suggested);self.route_btn.setVisible(version!="34.1")
        self.like_btn=button(extras,"Like proof",lambda:self.rate(1));self.reject_btn=button(extras,"Reject proof",lambda:self.rate(-1))
        self.pref_btn=button(extras,"My recipe preferences",self.preferences)
        for widget in (self.like_btn,self.reject_btn,self.pref_btn):widget.setVisible(version=="34.3")
        
        self.makeup_btn=button(options3,"Try Makeup (optional)",self.makeup)
        self.review_btn=button(options3,"Audit with Alphonse",self.critique)
        self.veto_btn=button(options3,"Artist correction",self.artist_correction)
        self.folder_btn=button(options3,"Open saved files",self.open_folder)
        from ...stagehand import PROFILES,DEFAULT
        stagebar=QHBoxLayout();v.addLayout(stagebar);stagebar.addWidget(QLabel("FLUX control"))
        self.stage_profile=QComboBox()
        for key,label in PROFILES.items():self.stage_profile.addItem(label,key)
        self.stage_profile.setCurrentIndex(self.stage_profile.findData(DEFAULT))
        self.stage_profile.setToolTip("Obedience changes the prompt only; Likeness tests lower denoise only. Unchecked direction retains the exact baseline.")
        stagebar.addWidget(self.stage_profile,1)
        self.stage_audit_btn=button(stagebar,"Audit rendered take",self.audit_stagehand)
        self.performance_btn=button(stagebar,"Performance memory",self.performance_memory)
        self._stagehand_plan=None
        self.notes=QPlainTextEdit();self.notes.setReadOnly(True);self.notes.setMaximumHeight(130)
        self.notes.setPlainText("Baseline prompt: "+BASE_PROMPT+"\nRead source, verify and edit inventory, then approve it. Unchecked direction = unchanged baseline.");v.addWidget(self.notes)
        self.status=QLabel("Ready · no automatic repair, no automatic GPU retry");self.status.setWordWrap(True);v.addWidget(self.status)
        self.progress=QProgressBar();self.progress.setRange(0,100);v.addWidget(self.progress)
        actions=QHBoxLayout();v.addLayout(actions)
        self.keep_btn=button(actions,"Use viewed proof in Gold",self.keep)
        self.cancel_btn=button(actions,"Cancel work",self.cancel)
        self.close_btn=button(actions,"Close",self.reject)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.stage_profile.currentIndexChanged.connect(self.refresh_stagehand);self.directed.toggled.connect(self.refresh_stagehand);self.sync()
    def sync(self):
        idle=self.work is None;s=self.session;ready=s.raw is not None
        self.vision_brain.setEnabled(idle)
        self.stage_profile.setEnabled(idle and not s.started);self.stage_audit_btn.setEnabled(idle and ready and s.folder is not None);self.performance_btn.setEnabled(idle)
        self.directed.setEnabled(idle and not s.started);self.generate_btn.setEnabled(idle and not s.started);self.examiner.setEnabled(idle and not s.started)
        self.reuse_btn.setEnabled(idle and not s.started);self.inspect_btn.setEnabled(idle and not s.started);self.approve_btn.setEnabled(idle and not s.started)
        self.scholar.setEnabled(idle and not s.started);self.study_btn.setEnabled(idle and not s.started);self.inventory.setReadOnly(not idle or s.started);self.material.setEnabled(idle and not s.started)
        self.recipe.setEnabled(idle and ready);self.region_btn.setEnabled(idle and ready);self.views[1].can_select=idle and ready and self.version!="34.1"
        self.compare_btn.setEnabled(idle and ready);self.route_btn.setEnabled(idle and ready and bool(s.review));self.width_spin.setEnabled(idle)
        self.like_btn.setEnabled(idle and ready);self.reject_btn.setEnabled(idle and ready);self.pref_btn.setEnabled(idle)
        
        self.makeup_btn.setEnabled(idle and ready and not s.makeup_tried)
        self.review_btn.setEnabled(idle and ready and bool(s.approved_items));self.keep_btn.setEnabled(idle and ready)
        self.veto_btn.setEnabled(idle and ready and bool(s.review))
        self.variant.setEnabled(idle and ready);self.threshold.setEnabled(idle and ready);self.folder_btn.setEnabled(idle and s.folder is not None)
        self.cancel_btn.setEnabled(not idle and not self.cancelled);self.close_btn.setEnabled(idle)
    def begin(self,phase,fn):
        if self.work or self.host.work:return
        self.phase=phase;self.cancelled=False;self.progress.setRange(0,0)
        self.work=Work(fn);self.sync();self.work.start();self.timer.start(100)
    def change_material(self,value):
        self.session.material=value
    def inventory_changed(self):
        self.session.approved_items=[];self.session.data.pop("approved_inventory",None)
        self._stagehand_plan=None
        if hasattr(self,"timer"):self.sync()
    def inspect(self):
        if self.session.remote_vision and QMessageBox.question(self,"Gemma 27B source analysis","Send reduced source image and relevant lesson context to your running RunPod Gemma 27B through SSH? GPU billing continues until stopped.")!=QMessageBox.StandardButton.Yes:return
        self.session.scholar_enabled=self.scholar.isChecked()
        self.session.examiner_enabled=self.examiner.isChecked()
        self.begin("inventory",self.session.inspect)
    def study_example(self):
        from ...visual_scholar import core,study
        try:
            query,ok=QInputDialog.getText(self,"Visual Scholar","Optional caption search (e.g. moustache, eyes)")
            if not ok:return
            with core.connect(core.data_path(self.session.root)) as db:
                rows=core.search(db,"Icon","portrait",query,12)
            if not rows:
                QMessageBox.information(self,"Visual Scholar","No matching examples. Index the existing training dataset using the provided Git Bash instructions.");return
            labels=[r["id"][:12]+" · "+r["subject"]+" · "+(r["caption"][:75] or r["kind"]) for r in rows]
            picked,ok=QInputDialog.getItem(self,"Visual Scholar","Choose an existing example to study",labels,0,False)
            if not ok:return
            id=rows[labels.index(picked)]["id"]
            # Display the donor pair in a separate review dialog. Never attach it to FLUX.
            with core.connect(core.data_path(self.session.root)) as db:
                ims=core.load(core.example(db,id))
            dia=QDialog(self);dia.setWindowTitle("Training example — review before study");dia.resize(850,520)
            lay=QVBoxLayout(dia);pics=QHBoxLayout();lay.addLayout(pics,1)
            for name,im in zip(("Training photo","Training stencil") if len(ims)==2 else ("Training artwork",),ims):
                col=QVBoxLayout();pics.addLayout(col,1);col.addWidget(QLabel(name));preview=Preview(name);col.addWidget(preview,1);preview.set_image(im)
            buttons=QHBoxLayout();lay.addLayout(buttons);button(buttons,"Study with Alphonse",dia.accept);button(buttons,"Cancel",dia.reject)
            if dia.exec()!=QDialog.DialogCode.Accepted:return
            def work(emit,cancel):
                with core.connect(core.data_path(self.session.root)) as db:
                    return study.study(db,id,self.session.backstage,emit,cancel,self.session.call)
            self.begin("scholar",work)
        except Exception as exc:QMessageBox.warning(self,"Visual Scholar",str(exc))
    def approve_inventory(self):
        try:
            self.session.approve_inventory(self.inventory.toPlainText())
            self.directed.setChecked(True)
            self.refresh_stagehand()
            self.status.setText("Source facts approved. Review the Interpreter preview, then draw.");self.sync()
        except Exception as exc:QMessageBox.warning(self,"Inventory",str(exc))
    def select_region(self,box):
        self.session.set_region(box);self.region_label.setText("Region selected · "+str(box))
        if self.recipe.currentData()=="Original":self.recipe.setCurrentIndex(self.recipe.findData("Detailed"))
        self.refresh()
    def clear_region(self):
        self.session.set_region(None);self.region_label.setText("Whole image");self.refresh()
    def compare(self):
        variant=self.variant.currentData();threshold=self.threshold.value();width=self.width_spin.value()
        self.begin("compare",lambda emit,cancel:self.session.compare(variant,threshold,width))
    def suggested(self):
        issues=(self.session.review or {}).get("issues",[])
        if not issues:return
        # The review is bound to the exact raw/proof at critique time.
        from .direction30 import hashes
        r=self.session.review;variant=self.variant.currentData();threshold=self.threshold.value()
        if r["raw_sha256"]!=self.session.hashes[variant] or r["proof_sha256"]!=hashes(self.session.proof(variant,threshold)):
            QMessageBox.information(self,"Stale critique","View the critiqued proof or run a new critique.");return
        labels=[f"{i+1}. {x['region']} — {x['action']}" for i,x in enumerate(issues)]
        label,ok=QInputDialog.getItem(self,"Review correction","Choose an issue",labels,0,False)
        if not ok:return
        item=issues[labels.index(label)];action=item["action"]
        if action=="Try CPU proof refinement":
            if QMessageBox.question(self,"Try Detailed proof?","Compare raw-supported detail recovery. No GPU or raw changes.")==QMessageBox.StandardButton.Yes:
                self.recipe.setCurrentIndex(self.recipe.findData("Detailed"))
        elif action=="Review Makeup":
            if self.session.makeup_tried:QMessageBox.information(self,"Makeup","Already attempted; compare the original and Makeup candidate.")
            elif QMessageBox.question(self,"Try Makeup?","Run one existing CPU facial correction on the original raw?") == QMessageBox.StandardButton.Yes:self.makeup()
        else:QMessageBox.information(self,"Manual review",item["evidence"]+"\nNo automatic redraw or new objects. Inspect source and decide.")
    def artist_correction(self):
        try:
            from ...auditor.artist import CAUSES,session_override
            from ...auditor import summary as audit_summary
            from ...professor import summary as professor_summary
            rows=[r for r in (self.session.review or {}).get("auditor",{}).get("rows",[]) if r.get("scope")=="directed"]
            if not rows:raise ValueError("Run an audit on an approved directed take first.")
            labels=[f"{r['item']}. {r['region']} — {r['fact']}" for r in rows]
            label,ok=QInputDialog.getItem(self,"Artist correction","Which feature needs correction?",labels,0,False)
            if not ok:return
            item=rows[labels.index(label)]["item"]
            causes=list(CAUSES.values())
            choice,ok=QInputDialog.getItem(self,"Correction cause","Where is the failure?",causes,0,False)
            if not ok:return
            cause=list(CAUSES)[causes.index(choice)]
            severity,ok=QInputDialog.getItem(self,"Severity","Is the feature compromised or failed?",["partial","fail"],1,False)
            if not ok:return
            evidence,ok=QInputDialog.getText(self,"Artist observation","Describe what you actually see (5–500 characters)")
            if not ok:return
            r=session_override(self.session,self.variant.currentData(),self.threshold.value(),item,cause,evidence,severity)
            self.notes.appendPlainText("\n"+audit_summary(r.get("auditor"))+"\n"+professor_summary(r.get("professor")))
            self.status.setText("Artist correction recorded. No automatic redraw.");self.sync()
        except Exception as exc:QMessageBox.warning(self,"Artist correction",str(exc))
    def performance_memory(self):
        from ...auditor.memory import format_memory
        try:
            model=self.session.report.get("model") if isinstance(getattr(self.session,"report",None),dict) else director341.d.expected()
            self.notes.appendPlainText("\n"+format_memory(self.session.backstage,self.session.material,model))
        except Exception as exc:QMessageBox.warning(self,"Performance memory",str(exc))
    def preferences(self):
        r=director343.recommendations(self.session.backstage,self.session.material)
        self.notes.appendPlainText("\nLocal preferences (recommendations only):\n"+("\n".join(f"{x['mode']}: {x['liked']} liked / {x['rejected']} rejected across {x['photos']} photos" for x in r) or "No whole-image ratings yet."))
    def rate(self,rating):
        comment,ok=QInputDialog.getText(self,"Rate selected proof","Optional note (≤500 characters)")
        if not ok:return
        try:
            self.session.rate(self.variant.currentData(),self.threshold.value(),rating,comment)
            self.status.setText("Rating saved locally. No model weights changed.");self.preferences();self.performance_memory()
            if self.session.data.get("auditor_warning"):self.notes.appendPlainText(self.session.data["auditor_warning"])
        except Exception as exc:QMessageBox.warning(self,"Rating",str(exc))
    def refresh_stagehand(self,*_):
        self._stagehand_plan=None
        if self.session.started or (self.directed.isChecked() and not self.session.approved_items):return
        try:
            from ...stagehand import summary
            from ...interpreter import summary as interpreter_summary
            planned=self.session.stagehand_preview(self.stage_profile.currentData(),self.directed.isChecked())
            self._stagehand_plan=planned
            self.sampler_label.setText(summary(planned).splitlines()[1])
            report=self.session.data.get("interpreter_preview",{}) if self.directed.isChecked() else {}
            extra=("\n\nKnowledge receipts:\n"+interpreter_summary(report)+"\n"+"\n".join(report.get("warnings",[]))) if report else ""
            self.notes.setPlainText("Actual proposed FLUX prompt:\n"+planned.prompt+"\n\n"+summary(planned)+extra)
        except Exception as exc:self.notes.setPlainText("FLUX preview unavailable: "+str(exc))
    def audit_stagehand(self):
        if not self.session.folder:return
        try:
            from ...stagehand.audit import audit
            import json
            self.notes.appendPlainText("\nFLUX audit (descriptive CPU metrics, not a quality score):\n"+json.dumps(audit(self.session.folder),indent=2))
        except Exception as exc:QMessageBox.warning(self,"FLUX audit",str(exc))
    def generate(self):
        directed=self.directed.isChecked()
        if directed and not self.session.approved_items:
            QMessageBox.warning(self,"Source inventory","Read or enter facts, then approve the inventory before drawing.");return
        if self._stagehand_plan is None:self.refresh_stagehand()
        planned=self._stagehand_plan
        if planned is None:
            QMessageBox.warning(self,"FLUX control","Review the FLUX preview before drawing.");return
        self.begin("generate",lambda emit,cancel:self.session.generate(directed,emit,cancel,stagehand_plan=planned))
    def reuse(self):
        rows=self.session.reusable_takes()
        if not rows:QMessageBox.information(self,"Saved takes","No matching Icon 34.0 raw found for this photo.");return
        labels=[label for _,label in rows]
        label,ok=QInputDialog.getItem(self,"Saved Icon 34 drawings","Select a take (no new GPU generation)",labels,0,False)
        if ok:
            run=rows[labels.index(label)][0]
            self.begin("reuse",lambda emit,cancel:self.session.reuse(emit,cancel,run))

    def makeup(self):
        self.begin("makeup",self.session.makeup)
    def critique(self):
        if self.session.remote_vision and QMessageBox.question(self,"Gemma 27B critique","Send reduced source, raw and proof previews plus approved inventory and lesson context to your running RunPod through SSH?")!=QMessageBox.StandardButton.Yes:return
        variant=self.variant.currentData();threshold=self.threshold.value()
        self.begin("critique",lambda emit,cancel:self.session.critique(variant,threshold,emit,cancel))
    def refresh(self,*_):
        self.level.setText(str(self.threshold.value()))
        if self.session.raw is None:return
        variant=self.variant.currentData()
        self.session.proof_mode=self.recipe.currentData()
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
                if self.phase=="inventory" and not error:
                    self.inventory.setPlainText(director341.lines(result["items"]))
                    self.notes.appendPlainText("\nUncertainty: "+result["uncertainty"]+"\nLow-confidence proposals omitted. Check every fact before approving.")
                    from ...examiner import summary as _examiner_summary
                    report=self.session.data.get("examiner",{})
                    if report:self.notes.appendPlainText("\n"+_examiner_summary(report))
                    self.status.setText("Review and edit the source inventory; click Approve inventory.")
                elif self.phase=="scholar" and not error and not self.cancelled:
                    from ...visual_scholar import core
                    r=result["result"]
                    self.notes.appendPlainText("\nScholar draft #"+str(result["lesson_id"])+" · "+r["quality"]+" / "+r["confidence"]+"\n"+ "\n".join(r["techniques"]+r["limitations"])+"\nProposed principle: "+r["principle"])
                    principle,ok=QInputDialog.getText(self,"Approve technique only","Edit/review generic lesson (no donor identity or objects); Cancel keeps draft.",text=r["principle"])
                    if ok and principle.strip():
                        try:
                            with core.connect(core.data_path(self.session.root)) as db:core.approve(db,result["lesson_id"],principle)
                            self.scholar.setChecked(True)
                            self.status.setText("Lesson approved. Read source to use it as advice; approve inventory separately.")
                        except Exception as exc:QMessageBox.warning(self,"Visual Scholar",str(exc))
                    else:self.status.setText("Study draft saved. No lesson activated.")
                elif self.phase=="compare" and not error:
                    self.notes.appendPlainText("\nCPU proof comparison saved:\n"+"\n".join(f"{x['mode']}: {x['ink_fraction']:.1%} ink; {x['added']} pixels added; {x['pixel_pitch_mm']:.3f} mm/pixel; {x['isolated_black_pixels']} isolated pixels" for x in result))
                    self.status.setText("Three proofs saved. Select a recipe to compare on screen.")
                elif self.phase in ("generate","reuse") and self.session.raw is not None:
                    self.notes.setPlainText("Actual FLUX prompt:\n"+self.session.settings.prompt_text)
                    s=self.session.settings;self.sampler_label.setText(f"Actual sampler: {s.edge}px · seed {s.seed} · strength {s.strength:g} · denoise {s.denoise:g} · CFG {s.cfg:g} · {s.steps} steps")
                    self.status.setText(("Reused verified Icon 34 raw; no GPU job. " if self.phase=="reuse" else "")+"Raw and binary proof ready. Compare before requesting Makeup.")
                elif self.phase=="makeup" and not error:
                    r=self.session.data.get("makeup",{})
                    self.notes.appendPlainText("\nMakeup: "+str(r.get("status"))+" "+str(r.get("reason","")))
                    if self.session.corrected is not None and self.variant.findData("makeup")<0:
                        self.variant.addItem("Makeup candidate","makeup")
                        self.variant.setCurrentIndex(self.variant.findData("makeup"))
                    self.status.setText("Makeup attempt finished. Original AI preserved.")
                elif self.phase=="critique" and not error:
                    from ...auditor import summary as _auditor_summary
                    self.notes.appendPlainText("\n"+_auditor_summary(result.get("auditor")))
                    self.notes.appendPlainText("\nAlphonse · source-bound critique\n"+"\n".join(f"{x['region']} · {x['stage']} ({x['confidence']}): {x['evidence']} → {x['action']}" for x in result["issues"])+"\nUncertainty: "+result["uncertainty"])
                    from ...stagehand import correction_advice
                    advice=correction_advice(result,self.session.data.get("stagehand",{}).get("profile","original"))
                    self.notes.appendPlainText("\nStagehand next experiment (advisory):\n"+"\n".join(advice))
                    if result.get("professor"):
                        from ...professor import summary as _professor_summary
                        self.notes.appendPlainText("\n"+_professor_summary(result["professor"]))
                    self.status.setText("Critique is advisory. No automatic redraw or approval.")
                if self.session.data.get("auditor_warning"):self.notes.appendPlainText(self.session.data["auditor_warning"])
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
    def launch(version):
        if host.work:return
        if host.subject18.currentData()!="Portraits":
            QMessageBox.information(host,"Icon Director","Select Portraits first.");return
        try:
            modal=Unchained(host,version)
            from .layout26 import scroll_dialog
            scroll_dialog(modal);modal.exec();modal.deleteLater()
        except Exception as exc:QMessageBox.warning(host,"Icon Director",str(exc))
    b=button(prep,"Icon 34.3 · Rehearsal…",lambda:launch("34.3"))
    m=menu.addMenu("Icon Director 34.1–34.3")
    actions=[]
    for version in VERSIONS:
        a=m.addAction(version+" · "+TITLES[version]);a.triggered.connect(lambda checked=False,v=version:launch(v));actions.append(a)
    host._menus26.append((actions[-1],b))
    def sync(*_):
        enabled=host.work is None and host.subject18.currentData()=="Portraits"
        b.setEnabled(enabled)
        for a in actions:a.setEnabled(enabled)
    m.aboutToShow.connect(sync);host.subject18.currentIndexChanged.connect(sync);sync()

# Reading Room: separate local window, no blocking the editor.
_reading_room_original_attach = attach
def attach(host,prep,menu):
    _reading_room_original_attach(host,prep,menu)
    def launch_reading_room():
        import subprocess,sys
        try:
            proc=getattr(host,"_reading_room_process",None)
            if proc is not None and proc.poll() is None:
                QMessageBox.information(host,"Reading Room","The Reading Room is already open.")
                return
            host._reading_room_process=subprocess.Popen([sys.executable,"-m","understudy2.librarian","--root",str(ROOT),"gui"],cwd=str(ROOT))
        except Exception as exc:
            QMessageBox.warning(host,"Reading Room",str(exc))
    action=menu.addAction("Alphonse · Reading Room…")
    action.triggered.connect(lambda checked=False:launch_reading_room())

# Green Room Lounge: dedicated top menu, separate process and no artwork context.
_greenroom_lounge_original_attach = attach
def attach(host,prep,menu):
    _greenroom_lounge_original_attach(host,prep,menu)
    def launch_greenroom():
        import subprocess,sys
        from pathlib import Path
        try:
            proc=getattr(host,"_greenroom_lounge_process",None)
            if proc is not None and proc.poll() is None:
                QMessageBox.information(host,"Green Room","Alphonse is already in the Green Room.")
                return
            repo=Path(__file__).resolve().parents[3]
            flags=getattr(subprocess,"CREATE_NO_WINDOW",0) if sys.platform=="win32" else 0
            host._greenroom_lounge_process=subprocess.Popen(
                [sys.executable,"-m","understudy2.greenroom.lounge","--root",str(ROOT)],
                cwd=str(repo),creationflags=flags)
        except Exception as exc:QMessageBox.warning(host,"Green Room",str(exc))
    lounge=menu.addMenu("Green Room")
    action=lounge.addAction("Chat with Alphonse…")
    action.triggered.connect(lambda checked=False:launch_greenroom())
