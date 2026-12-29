"""Compare three CPU proofs from the same take and threshold."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,
                               QLabel,QMessageBox)
from PIL import ImageOps
from .quality17 import finish,MODES
from ..ui import pix

class Compare(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.host=parent
        self.source=parent.original_take if parent.bypass.isChecked() and parent.original_take is not None else parent.raw
        self.level=parent.threshold.value()
        self.setWindowTitle('Compare finishes · Icon Gold 19.0')
        screen=self.screen().availableGeometry()
        width=min(425,(screen.width()-104)//3)
        height=min(620,screen.height()-225)
        self.size=(max(140,width),max(180,height))
        layout=QVBoxLayout(self)
        self.note=QLabel(f'Ink threshold {self.level} · Choose a proof to preview in Studio.')
        layout.addWidget(self.note)
        row=QHBoxLayout();layout.addLayout(row)
        self.cells=[]
        for name in MODES:
            col=QVBoxLayout();row.addLayout(col)
            view=QLabel('Waiting…');view.setFixedSize(*self.size)
            view.setAlignment(Qt.AlignmentFlag.AlignCenter);col.addWidget(view)
            btn=QPushButton('Use '+name);btn.setEnabled(False)
            from .help15 import INK
            btn.setToolTip(INK[name])
            btn.clicked.connect(lambda checked=False,m=name:self.choose(m))
            col.addWidget(btn);self.cells.append((view,btn))
        cancel=QPushButton('Keep current finish');cancel.clicked.connect(self.reject)
        layout.addWidget(cancel)
        self.index=0
        self.timer=QTimer(self);self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render_next);self.timer.start(40)
        self.finished.connect(lambda *_:self.timer.stop())
    def render_next(self):
        i=self.index
        view,btn=self.cells[i]
        try:
            proof=finish(self.source,self.level,MODES[i])
            if not self.host.bypass.isChecked() and self.host.record and self.host.record.get('face19_layers'):
                from .face19 import print_layers
                proof=print_layers(proof,self.source,self.host.record,self.level)
            view.setPixmap(pix(ImageOps.pad(proof,self.size,color='white')))
            btn.setEnabled(True)
        except Exception as exc:
            view.setWordWrap(True);view.setText(str(exc))
        self.index+=1
        if self.index<len(self.cells):self.timer.start(20)
    def choose(self,name):
        self.host.ink_mode.setCurrentText(name)
        self.host.binary.setChecked(True)
        self.accept()
