"""Reuse Understudy's existing approval dialog and project commit guards."""
from pathlib import Path
from PySide6.QtWidgets import QCheckBox,QDoubleSpinBox,QSpinBox,QFormLayout,QMessageBox
from ..ui import IconDialog as PreviousDialog
from .engine import Settings,PROMPT,previous_prompt,proof
from .integration import run
from PySide6.QtWidgets import QScrollArea, QWidget, QVBoxLayout
ROOT=Path(__file__).resolve().parents[4]

class IconDialog(PreviousDialog):
    def __init__(self,studio,source):
        super().__init__(studio,source)
        self.setWindowTitle("Alphonse · Icon Gold")
        self.edge.clear();self.edge.addItems(["640","768","512"])
        self.strength.setValue(1.0)
        self.isolate.setChecked(True)
        self.guidance.setText("Visual Icon guide");self.guidance.setChecked(True)
        self.lock_faces.setText("Makeup Department · guarded facial refinement");self.lock_faces.setChecked(True)
        self.repair.hide()
        # Insert controls into the original form without changing project UI/theme.
        form=next((self.layout().itemAt(i).layout() for i in range(self.layout().count()) if isinstance(self.layout().itemAt(i).layout(),QFormLayout)),None)
        if form is None:raise RuntimeError("Existing Icon dialog form not found")
        self.cfg=QDoubleSpinBox();self.cfg.setRange(1,3);self.cfg.setDecimals(2);self.cfg.setSingleStep(.1);self.cfg.setValue(1.5);form.insertRow(2,"CFG",self.cfg)
        self.denoise=QDoubleSpinBox();self.denoise.setRange(.50,.95);self.denoise.setSingleStep(.01);self.denoise.setValue(.82);form.insertRow(3,"Denoise",self.denoise)
        self.steps=QSpinBox();self.steps.setRange(16,32);self.steps.setValue(20);form.insertRow(4,"Steps",self.steps)
        from PySide6.QtWidgets import QPushButton,QHBoxLayout
        self.portrait=QCheckBox("Engraved portrait")
        self.portrait.setChecked(True)
        self.style_file=""
        self.style_button=QPushButton("Choose stencil…")
        self.style_button.clicked.connect(self.choose_guide)
        self.reset_style=QPushButton("Original portrait")
        self.reset_style.clicked.connect(self.reset_guide)
        line=QHBoxLayout()
        for control in (self.portrait,self.style_button,self.reset_style):line.addWidget(control)
        from . import guide_library
        self.gallery=QPushButton("Style guides…")
        self.gallery.clicked.connect(lambda:guide_library.browse(self))
        line.insertWidget(1,self.gallery)
        form.insertRow(0,line)
        self.six=QCheckBox("All six personal guides · uses more GPU memory")
        self.six.setChecked(True)
        form.insertRow(1,self.six)
        self.six.toggled.connect(self.six_changed)
        self.saved_notes=self.notes.toPlainText()
        from PySide6.QtWidgets import QComboBox
        self.ink_mode=QComboBox()
        self.ink_mode.addItems(["Clear ink","Fine detail","Open shadows","Clean contours","Recover faint lines","Delicate contours","Polished ink","Cut ink","Sculpted ink","Engraving","Balanced","Fine","Bold","Original"])
        self.ink_mode.setToolTip("Engraving recovers faint local lines and lightens broad gray shading. Compare Balanced for pure ink drawings.")
        self.auto_detail=QCheckBox("Auto-refine eyes and smile · up to 1 extra GPU pass")
        self.auto_detail.setToolTip("Requires Makeup pairing. Skips small errors and keeps the original when checks fail.")
        form.insertRow(2,self.auto_detail)
        self.ink_mode.setToolTip("Cut ink smooths contours and protects small white openings. Sculpted ink uses the 12.0 finish. Fine keeps small marks. Bold adds weight. Original uses the prior finish.")
        form.insertRow(1,"Ink finish",self.ink_mode)
        self.ink_mode.currentIndexChanged.connect(self.refresh)
        self.frame=QCheckBox("Frame subject");self.frame.setChecked(True);form.insertRow(6,self.frame)
        self.isolate.toggled.connect(self.frame_enabled)
        self.portrait.toggled.connect(self.change_mode)
        self.guidance.toggled.connect(self.frame_enabled)
        stored=Path(__file__).with_name("user_prompt.txt")
        prompt=stored.read_text("utf8") if stored.is_file() else previous_prompt(Path.home()/"Downloads/Icon-Gold-Studio-Framed/engine.py")
        self.notes.setPlainText(prompt or PROMPT)
        self.notes.setMaximumHeight(78)
        self.saved_notes=self.notes.toPlainText()
        self.portrait_notes=""
        self.notes.clear()
        self.notes.setPlaceholderText("Optional portrait directions. Leave blank for the engraved portrait preset.")
        self.frame_enabled()
        self.setWindowTitle("Icon Gold · Engraved portrait")
        self.status.setText("Portrait uses a full stencil reference. Check the subjects and crop before applying.")
        old_layout = self.layout()

        content = QWidget()
        content.setLayout(old_layout)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)

        outer_layout = QVBoxLayout(self)
        outer_layout.addWidget(scroll)

        self.resize(1150, 800)
    def six_changed(self,active):
        if active:self.guidance.setChecked(True)
        self.frame_enabled()
    def choose_guide(self):
        from PySide6.QtWidgets import QFileDialog
        from .portrait import guide
        file,_=QFileDialog.getOpenFileName(self,"Choose an engraving example","","Stencil (*.png *.webp *.jpg *.jpeg)")
        if file:
            try:guide(file)
            except Exception as exc:return QMessageBox.warning(self,"Stencil example",str(exc))
            from .guide_library import restore
            restore(self)
            self.gallery.setText("Style guides · Custom")
            self.six.setChecked(False)
            self.style_file=file
            self.style_button.setText(Path(file).name[:22])
            self.guidance.setChecked(True)
            self.frame_enabled()
    def reset_guide(self):
        self.six.setChecked(False)
        from .guide_library import restore
        restore(self)
        self.gallery.setText("Style guides…")
        self.portrait.setChecked(True)
        self.guidance.setChecked(True)
        self.style_file=""
        self.style_button.setText("Choose stencil…")
    def change_mode(self,active):
        from .guide_library import key_for,restore
        if key_for(self.style_file):
            self.style_file=""
            self.gallery.setText("Style guides…")
            restore(self)
        if active:
            self.saved_notes=self.notes.toPlainText()
            self.notes.setPlainText(self.portrait_notes)
        else:
            self.portrait_notes=self.notes.toPlainText()
            self.notes.setPlainText(self.saved_notes)
        self.notes.setPlaceholderText("Optional extra directions" if active else "Artistic direction")
        self.frame_enabled()
    def frame_enabled(self,*args):
        active=self.portrait.isChecked()
        self.frame.setText("Close portrait crop" if active else "Frame subject")
        self.guidance.setText("Full stencil guide" if active else "Visual Icon guide")
        self.frame.setEnabled(not self.work and (active or self.isolate.isChecked()))
        for c in (self.gallery,self.style_button,self.reset_style):c.setEnabled(not self.work)
        if self.style_file:self.guidance.setText("Use selected style guide")
        self.six.setEnabled(not self.work)
        if not self.guidance.isChecked():self.six.setChecked(False)
        if self.six.isChecked():self.guidance.setText("Use all six style guides")
    def busy(self,v):
        self.ink_mode.setEnabled(not v)
        self.auto_detail.setEnabled(not v)
        super().busy(v)
        for x in (self.cfg,self.denoise,self.steps):x.setEnabled(not v)
        self.portrait.setEnabled(not v)
        self.frame_enabled()
    def generate(self):
        if self.work:return
        from ...babies57.jobs import Work
        try:
            s=Settings(art17=self.ink_mode.currentText(),edge=int(self.edge.currentText()),seed=self.seed.value(),strength=self.strength.value(),cfg=self.cfg.value(),denoise=self.denoise.value(),steps=self.steps.value(),remove_background=self.isolate.isChecked(),auto_frame=self.frame.isChecked(),visual_style=self.guidance.isChecked(),prompt_text=self.notes.toPlainText(),portrait=self.portrait.isChecked(),portrait_guide="" if self.six.isChecked() else self.style_file,all_six=self.six.isChecked(),auto_detail=self.auto_detail.isChecked() and self.lock_faces.isChecked())
            if self.landscape.isChecked():
                from .landscape171 import settings_for
                s=settings_for(self,s)
            s.validate()
        except Exception as e:return QMessageBox.warning(self,"Icon settings",str(e))
        source=self.source.copy();faces=self.lock_faces.isChecked() and not s.landscape
        mode=self.ink_mode.currentText()
        self.work=Work(lambda emit,cancel:run(source,ROOT,s,emit,cancel,faces,ink_mode=mode))
        self.busy(True);self.progress.setRange(0,100);self.progress.setValue(0);self.status.setText("Preparing full landscape · no style examples" if s.landscape else "Preparing Icon Gold…")
        self.work.start();self.timer.start(100)
    def candidate(self):
        if self.raw is None:raise ValueError("Generate a stencil first.")
        im=self.original_take if self.bypass.isChecked() and self.original_take is not None else self.raw
        if self.binary.isChecked() and self.ink_mode.currentText()!="Original":
            if self.ink_mode.currentText() in ("Clear ink","Fine detail","Open shadows"):
                from .quality17 import finish
                return finish(im,self.threshold.value(),self.ink_mode.currentText())
            if self.ink_mode.currentText()=="Recover faint lines":
                from .recovery16 import finish
                return finish(im,self.threshold.value())
            if self.ink_mode.currentText() in ("Clean contours","Delicate contours"):
                from .quality15 import finish
                return finish(im,self.threshold.value(),self.ink_mode.currentText()=="Delicate contours")
            if self.ink_mode.currentText()=="Polished ink":
                from .quality14 import finish
                return finish(im,self.threshold.value())
            if self.ink_mode.currentText()=="Cut ink":
                from .quality13 import finish
                return finish(im,self.threshold.value())
            if self.ink_mode.currentText()=="Sculpted ink":
                from .quality12 import finish
                return finish(im,self.threshold.value())
            if self.ink_mode.currentText()=="Engraving":
                from .quality11 import finish
                return finish(im,self.threshold.value())
            from .ink_finish import render
            return render(im,self.threshold.value(),self.ink_mode.currentText())
        if self.binary.isChecked() and (self.record or {}).get("settings",{}).get("portrait"):
            from .portrait import finish
            return finish(im,self.threshold.value())
        return proof(im,self.threshold.value()) if self.binary.isChecked() else im.copy()
