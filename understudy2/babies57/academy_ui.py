"""Review, approve, and export the actual Volume 3 pairs."""
from pathlib import Path
import json
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,QFileDialog,QMessageBox)
from .academy import Volume
from .studio import atomic_json
from .widgets import ImagePane

class Academy(QDialog):
    def __init__(self,parent,home):
        super().__init__(parent);self.home=Path(home);self.volume=None;self.approved=set();self.row=None
        self.setWindowTitle("Alphonse Academy — Pair review");self.resize(1050,690)
        outer=QVBoxLayout(self)
        line=QHBoxLayout();outer.addLayout(line)
        pick=QPushButton("Open Volume 3 core ZIP");pick.clicked.connect(self.choose);line.addWidget(pick)
        self.styles=QComboBox();self.cats=QComboBox();line.addWidget(self.styles,1);line.addWidget(self.cats,1)
        self.styles.currentTextChanged.connect(self.select_style);self.cats.currentTextChanged.connect(self.select_pair)
        self.info=QLabel("Review exact likeness, anatomy and framing before approving. Model training is a separate step.");self.info.setWordWrap(True);outer.addWidget(self.info)
        images=QHBoxLayout();outer.addLayout(images,1)
        self.source=ImagePane("Source photograph");self.target=ImagePane("Stencil");images.addWidget(self.source,1);images.addWidget(self.target,1)
        row=QHBoxLayout();outer.addLayout(row)
        self.approve=QPushButton("Approve this pair");self.reject_pair=QPushButton("Remove approval");self.export=QPushButton("Export approved style ZIP")
        for btn,action in ((self.approve,lambda:self.decide(True)),(self.reject_pair,lambda:self.decide(False)),(self.export,self.export_style)):
            btn.clicked.connect(action);row.addWidget(btn);btn.setEnabled(False)
    def choose(self):
        path,_=QFileDialog.getOpenFileName(self,"Open Volume 3 core ZIP",str(Path.home()/"Downloads"),"ZIP (*.zip)")
        if path:
            try:
                v=Volume(path);self.volume=v
                self.approved=set()
                ap=self.approval_path()
                if ap.exists():self.approved=set(json.loads(ap.read_text("utf8"))) & set(v.by_id)
                self.styles.blockSignals(True);self.styles.clear()
                self.styles.addItems(list(dict.fromkeys(r["style"] for r in v.rows)));self.styles.blockSignals(False)
                self.select_style()
            except Exception as exc:QMessageBox.warning(self,"Library unavailable",str(exc))
    def approval_path(self):return self.home/"academy"/(self.volume.identity+".json")
    def select_style(self,*_):
        if not self.volume:return
        self.cats.blockSignals(True);self.cats.clear()
        self.cats.addItems([r["category"] for r in self.volume.rows if r["style"]==self.styles.currentText()])
        self.cats.blockSignals(False);self.select_pair()
    def select_pair(self,*_):
        self.row=None
        self.approve.setEnabled(False);self.reject_pair.setEnabled(False);self.export.setEnabled(False)
        if not self.volume:return
        row=next((r for r in self.volume.rows if r["style"]==self.styles.currentText() and r["category"]==self.cats.currentText()),None)
        if not row:return
        try:
            _,_,a,b=self.volume.raw_pair(row);self.source.set_image(a);self.target.set_image(b);self.row=row;self.refresh()
        except Exception as exc:
            self.source.set_image(None);self.target.set_image(None);self.info.setText(str(exc))
    def refresh(self):
        if not self.row:return
        yes=self.row["id"] in self.approved
        self.approve.setEnabled(not yes);self.reject_pair.setEnabled(yes)
        n=sum(r["id"] in self.approved for r in self.volume.rows if r["style"]==self.styles.currentText())
        self.export.setEnabled(n>0)
        self.info.setText(f"{self.styles.currentText()} · {self.cats.currentText()} · {'Approved' if yes else 'Not approved'} · {n} approved in this style / {len(self.approved)} overall. The six source photos repeat across styles.")
    def decide(self,yes):
        if self.row is None:return
        new=set(self.approved)
        if yes:new.add(self.row["id"])
        else:new.discard(self.row["id"])
        try:atomic_json(self.approval_path(),sorted(new));self.approved=new;self.refresh()
        except Exception as exc:QMessageBox.warning(self,"Approval failed",str(exc))
    def export_style(self):
        if not self.volume:return
        style=self.styles.currentText()
        path,_=QFileDialog.getSaveFileName(self,"Export approved Night School pairs",str(Path.home()/f"57Babies-{style.replace(' ','-')}-approved.zip"),"ZIP (*.zip)")
        if not path:return
        if not path.lower().endswith(".zip"):path+=".zip"
        try:
            n=self.volume.export_style(style,self.approved,path)
            QMessageBox.information(self,"Exported",f"{n} approved pairs saved. Night School still performs its own validation and source-group split. These are not trained weights.")
        except Exception as exc:QMessageBox.warning(self,"Export failed",str(exc))
