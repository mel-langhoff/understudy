"""Private Tutor, local review and experiment workspace."""
import sys
from pathlib import Path
from collections import Counter
from PySide6.QtWidgets import (QDialog,QLabel,QVBoxLayout,QHBoxLayout,QPushButton,
    QComboBox,QPlainTextEdit,QListWidget,QTabWidget,QWidget,QMessageBox,QProgressBar)
from PySide6.QtCore import Qt,QProcess,QUrl
from PySide6.QtGui import QDesktopServices
from . import tutor_engine as engine
from .portrait_lab import pix


def button(row,text,fn):
    b=QPushButton(text)
    b.clicked.connect(lambda checked=False:fn())
    row.addWidget(b)
    return b


def line(parent):
    row=QHBoxLayout()
    parent.addLayout(row)
    return row


class Tutor(QDialog):
    def __init__(self,window,root=None):
        super().__init__(window)
        self.root=root or engine.HOME
        self.studio=window.current()
        self.resize(1020,680)
        self.setWindowTitle("Understudy · The Private Tutor")
        main=QVBoxLayout(self)
        self.counts=QLabel()
        main.addWidget(self.counts)
        self.tabs=QTabWidget()
        main.addWidget(self.tabs)
        self.worker=QProcess(self)
        self.worker.setWorkingDirectory(str(Path(__file__).resolve().parents[1]))
        self.worker.finished.connect(self.worker_finished)
        self.worker.errorOccurred.connect(self.problem)
        self.busy=False
        archive=self.page("Lessons")
        row=line(archive)
        button(row,"Scan existing pairs",self.scan)
        self.capture=button(row,"Add current Studio pair",self.add)
        button(row,"Open archive",self.open_folder)
        content=line(archive)
        self.list=QListWidget()
        self.list.setMaximumWidth(290)
        content.addWidget(self.list)
        right=QVBoxLayout()
        content.addLayout(right,1)
        self.location=QLabel()
        self.location.setWordWrap(True)
        right.addWidget(self.location)
        self.views=[]
        images=line(right)
        for title in ("Source","AI attempt","Stencil"):
            v=QVBoxLayout()
            images.addLayout(v,1)
            heading=QLabel(title)
            v.addWidget(heading)
            view=QLabel()
            view.setAlignment(Qt.AlignmentFlag.AlignCenter)
            view.setMinimumHeight(185)
            v.addWidget(view,1)
            self.views.append((heading,view))
        row=line(right)
        self.tag=QComboBox()
        self.tag.addItems(["Linework","Facial likeness","Eyes","Jaw and chin","Shadows","Anatomy","Texture","Background","Composition","Other"])
        row.addWidget(self.tag)
        self.state=QComboBox()
        self.state.addItems(["Review","Approved","Rejected","Benchmark"])
        row.addWidget(self.state)
        self.reverse=button(row,"Swap images",self.swap)
        self.notes=QPlainTextEdit()
        self.notes.setPlaceholderText("What worked? What needs correcting?")
        self.notes.setMaximumHeight(100)
        right.addWidget(self.notes)
        self.save=button(right,"Save review",self.save_review)
        self.list.currentRowChanged.connect(self.show_pair)
        jobs=self.page("Rehearsal")
        info=QLabel("CPU training learns the fraction of dark ink from approved examples. Hold out benchmark photos to test it. FLUX weights stay unchanged.")
        info.setWordWrap(True)
        jobs.addWidget(info)
        export_row=line(jobs)
        self.export_size=QComboBox()
        self.export_size.addItems(["512","768","1024"])
        export_row.addWidget(self.export_size)
        button(export_row,"Export training set",lambda:self.start("export",self.export_size.currentText()))
        button(export_row,"Open exports",self.open_exports)
        self.jobs=QListWidget()
        jobs.addWidget(self.jobs)
        row=line(jobs)
        button(row,"Queue reviewed set",self.queue)
        button(row,"Run selected job",self.run_job)
        button(row,"Cancel queued job",self.cancel)
        versions=self.page("Versions & benchmarks")
        self.versions=QListWidget()
        versions.addWidget(self.versions)
        self.report=QPlainTextEdit()
        self.report.setReadOnly(True)
        versions.addWidget(self.report)
        self.versions.currentRowChanged.connect(self.show_report)
        button(versions,"Preview suggested threshold in Studio",self.preview)
        self.bar=QProgressBar()
        self.bar.setRange(0,0)
        self.bar.hide()
        main.addWidget(self.bar)
        self.status=QLabel("Start with Scan existing pairs, or add a photo and stencil from Studio.")
        self.status.setWordWrap(True)
        main.addWidget(self.status)
        self.refresh()

    def page(self,title):
        page=QWidget()
        self.tabs.addTab(page,title)
        return QVBoxLayout(page)

    def open_exports(self):
        folder=self.root/"exports"
        folder.mkdir(parents=True,exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def open_folder(self):
        self.root.mkdir(parents=True,exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.root)))

    def refresh(self,focus=None):
        self.capture.setEnabled(self.studio is not None and self.studio.project.photo is not None and self.studio.preview is not None)
        self.list.clear()
        self.rows=[(f,r) for f,r in engine.records(self.root) if r["state"]!="Reversed"]
        counts=Counter(r["state"] for f,r in self.rows)
        self.counts.setText("   •   ".join(f"{k}  {counts[k]}" for k in ("Review","Approved","Rejected","Benchmark")))
        selected=0
        for i,(folder,r) in enumerate(self.rows):
            if folder==focus:
                selected=i
            self.list.addItem(f"{r['state']}   ·   {Path(r['origin']).name}   {folder.name[:5]}")
        self.list.setCurrentRow(selected)
        self.show_pair(self.list.currentRow())
        self.jobs.clear()
        self.paths=sorted((self.root/"queue").glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)
        for path in self.paths:
            j=engine.read(path)
            self.jobs.addItem(f"{j['status']}   ·   {path.stem[:8]}   ·   {len(j['rows'])} pairs   {j.get('error','')}")
        self.jobs.setCurrentRow(0)
        self.versions.clear()
        self.models=sorted((self.root/"versions").glob("*/model.json"),key=lambda p:p.stat().st_mtime,reverse=True)
        for p in self.models:
            model=engine.read(p)
            self.versions.addItem(f"Ink estimator   {model['id'][:8]}    ·    {len(model['examples'])} training photos    ·    {len(model['benchmarks'])} benchmark pairs")
        self.versions.setCurrentRow(0)
        self.show_report(self.versions.currentRow())

    def show_pair(self,i):
        self.save.setEnabled(i>=0)
        self.reverse.setEnabled(False)
        if i<0:
            self.location.clear()
            self.notes.clear()
            for _,v in self.views:
                v.clear()
            return
        folder,r=self.rows[i]
        self.location.setText(r["origin"])
        self.state.setCurrentText(r["state"])
        self.tag.setCurrentText(r["tag"])
        self.notes.setPlainText(r["note"])
        for (title,v),name in zip(self.views,("source","attempt","target")):
            path=folder/(name+".png")
            title.setVisible(path.exists())
            v.setVisible(path.exists())
            if path.exists():
                im=engine.photo(path)
                im.thumbnail((195,270))
                v.setPixmap(pix(im))
        self.reverse.setEnabled(not (folder/"attempt.png").exists())

    def swap(self):
        f,_=self.rows[self.list.currentRow()]
        try:
            self.refresh(engine.swap(f))
        except ValueError as exc:
            self.status.setText(str(exc))

    def save_review(self):
        f,r=self.rows[self.list.currentRow()]
        r.update(tag=self.tag.currentText(),state=self.state.currentText(),note=self.notes.toPlainText())
        engine.write(f/"record.json",r)
        self.refresh(f)
        self.status.setText("Saved locally. Only approved lessons enter training.")

    def add(self):
        s=self.studio
        source=s.project.generation_photo()
        attempt=getattr(s,"tutor_attempt",None)
        if getattr(s,"tutor_source",None)!=engine.identity(source):
            attempt=None
        f,new=engine.archive(self.root,source,s.preview,s.project.name,attempt=attempt)
        self.refresh(f)
        self.status.setText("Review the match and save your decision." if new else "This exact pair is already archived.")

    def scan(self):
        self.start("scan")

    def queue(self):
        try:
            engine.queue(self.root)
            self.refresh()
            self.status.setText("Queued. Select Run selected job to train locally.")
        except ValueError as exc:
            self.status.setText(str(exc))

    def cancel(self):
        i=self.jobs.currentRow()
        if i<0:
            return
        path=self.paths[i]
        j=engine.read(path)
        if j["status"]=="Queued":
            j["status"]="Cancelled"
            engine.write(path,j)
            self.refresh()

    def run_job(self):
        i=self.jobs.currentRow()
        if i>=0 and engine.read(self.paths[i])["status"]=="Queued":
            self.start("train",self.paths[i].name)
        else:
            self.status.setText("Select a queued job first.")

    def start(self,*args):
        if self.busy:
            return
        self.busy=True
        self.action=args[0]
        self.tabs.setEnabled(False)
        self.bar.show()
        self.status.setText("Scanning local pairs…" if self.action=="scan" else "Preparing examples and fitting the ink estimator…")
        if self.action=="export":
            self.status.setText("Preparing local training and benchmark folders…")
            self.worker.start(sys.executable,["-m","understudy2.training_set",args[1]])
        else:
            self.worker.start(sys.executable,["-m","understudy2.tutor_engine",*args])

    def problem(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.worker_finished(1,None)

    def worker_finished(self,code,status):
        self.busy=False
        self.tabs.setEnabled(True)
        self.bar.hide()
        self.refresh()
        stderr=bytes(self.worker.readAllStandardError()).decode(errors="replace")
        if code:
            self.status.setText(stderr[-420:] or self.worker.errorString())
        elif self.action=="export":
            import json
            data=json.loads(bytes(self.worker.readAllStandardOutput()).decode().splitlines()[-1])
            self.status.setText(f"Exported {data['train']} training pairs, {data['unique']} unique photos, {data['benchmark']} benchmarks. Alignment flags: {len(data['warnings'])}.")
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.root/"exports"/data["folder"]/"review.html")))
        elif self.action=="scan":
            report=engine.read(self.root/"scan.json")
            self.status.setText(f"Added {report['added']} pairs. Skipped {len(report['issues'])}. "+"  ".join(report["issues"][:2]))
        else:
            self.tabs.setCurrentIndex(2)
            self.status.setText("New version saved. Select a version to see results.")

    def reject(self):
        if not self.busy:
            super().reject()

    def show_report(self,i):
        if i<0:
            self.report.setPlainText("Run a rehearsal to create a version.")
            return
        results=engine.read(self.models[i])["benchmarks"]
        lines=["Absolute ink coverage error in percentage points. Lower is better. This does not measure likeness."]
        if not results:
            lines.append("No held-out evaluation. Mark at least one other source as Benchmark and queue a new run.")
        for r in results:
            lines.append(f"{Path(r['name']).name}   ·   Tutor {100*r['error']:.2f}   ·   Training average {100*r['mean_error']:.2f}")
            if "threshold" in r:
                lines.append(f"AI attempt   ·   Default error {100*r['default_error']:.2f}   ·   Suggested {r['threshold']} error {100*r['adjusted_error']:.2f}")
        self.report.setPlainText("\n".join(lines))

    def preview(self):
        s=self.studio
        i=self.versions.currentRow()
        if i<0 or s is None or s.project.photo is None or s.project.stencil is None:
            self.status.setText("Select a version and open a Studio photo with a stencil.")
            return
        from .core import adjust
        im=adjust(s.project.stencil,contrast=s.sliders["contrast"].value(),brightness=s.sliders["brightness"].value())
        value=engine.suggest(engine.read(self.models[i]),s.project.generation_photo(),im)
        s.sliders["threshold"].setValue(value)
        s.binary.setChecked(True)
        self.accept()


def open_tutor(window):
    tutor=Tutor(window)
    try:
        tutor.exec()
    finally:
        tutor.deleteLater()


def install_tutor(window):
    menu=window.menuBar().addMenu("Private Tutor")
    menu.addAction("Open lessons and rehearsals",lambda:open_tutor(window))
