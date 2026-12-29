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
        self.edge.clear();self.edge.addItems(["768","640","512"])
        self.strength.setValue(1.0)
        self.isolate.setChecked(True)
        self.guidance.setText("Visual Icon guide");self.guidance.setChecked(True)
        self.lock_faces.setText("Makeup Department · guarded facial refinement");self.lock_faces.setChecked(True)
        self.repair.hide()
        # Insert controls into the original form without changing project UI/theme.
        form=next((self.layout().itemAt(i).layout() for i in range(self.layout().count()) if isinstance(self.layout().itemAt(i).layout(),QFormLayout)),None)
        if form is None:raise RuntimeError("Existing Icon dialog form not found")
        self.cfg=QDoubleSpinBox();self.cfg.setRange(1,3);self.cfg.setDecimals(2);self.cfg.setSingleStep(.1);self.cfg.setValue(1.5);form.insertRow(2,"CFG",self.cfg)
        self.denoise=QDoubleSpinBox();self.denoise.setRange(.50,.95);self.denoise.setSingleStep(.01);self.denoise.setValue(.88);form.insertRow(3,"Denoise",self.denoise)
        self.steps=QSpinBox();self.steps.setRange(16,32);self.steps.setValue(24);form.insertRow(4,"Steps",self.steps)
        self.frame=QCheckBox("Frame subject");self.frame.setChecked(True);form.insertRow(6,self.frame)
        self.isolate.toggled.connect(self.frame.setEnabled)
        stored=Path(__file__).with_name("user_prompt.txt")
        prompt=stored.read_text("utf8") if stored.is_file() else previous_prompt(Path.home()/"Downloads/Icon-Gold-Studio-Framed/engine.py")
        self.notes.setPlainText(prompt or PROMPT)
        self.notes.setMaximumHeight(110)
        self.status.setText("Ready · Icon Gold baseline. Visual guide and Makeup are optional; review before applying.")
        old_layout = self.layout()

        content = QWidget()
        content.setLayout(old_layout)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)

        outer_layout = QVBoxLayout(self)
        outer_layout.addWidget(scroll)

        self.resize(1150, 800)
    def busy(self,v):
        super().busy(v)
        for x in (self.cfg,self.denoise,self.steps):x.setEnabled(not v)
        self.frame.setEnabled(not v and self.isolate.isChecked())
    def generate(self):
        if self.work:return
        from ...babies57.jobs import Work
        try:
            s=Settings(edge=int(self.edge.currentText()),seed=self.seed.value(),strength=self.strength.value(),cfg=self.cfg.value(),denoise=self.denoise.value(),steps=self.steps.value(),remove_background=self.isolate.isChecked(),auto_frame=self.frame.isChecked(),visual_style=self.guidance.isChecked(),prompt_text=self.notes.toPlainText())
            s.validate()
        except Exception as e:return QMessageBox.warning(self,"Icon settings",str(e))
        source=self.source.copy();faces=self.lock_faces.isChecked()
        self.work=Work(lambda emit,cancel:run(source,ROOT,s,emit,cancel,faces))
        self.busy(True);self.progress.setRange(0,0);self.status.setText("Preparing Icon Gold…")
        self.work.start();self.timer.start(100)
    def candidate(self):
        if self.raw is None:raise ValueError("Generate a stencil first.")
        im=self.original_take if self.bypass.isChecked() and self.original_take is not None else self.raw
        return proof(im,self.threshold.value()) if self.binary.isChecked() else im.copy()
