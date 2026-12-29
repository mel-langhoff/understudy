"""Native Stencil Lab comparison, using the current Studio project only."""
import json
import tempfile
import time
import uuid
from pathlib import Path

from PySide6.QtCore import Qt, QRect, QProcess, QProcessEnvironment, QTimer
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QSpinBox, QCheckBox, QPlainTextEdit, QFileDialog, QMessageBox,
    QProgressBar)
from .backstage_bridge import DEFAULT_BACKSTAGE
from .portrait_lab import Focus, Review, save_pair
from .core import load_image
from .tutor_engine import identity

TITLES = {'A': 'A · Original recipe', 'B': 'B · Subject-guided ink',
          'C': 'C · No style references', 'D': 'D · Detail regeneration', 'E': 'E · Untrained base', 'F': 'F · Trained Icon'}


def paths(root):
    root = Path(root)
    python = next((p for p in (root/'.venv/Scripts/python.exe', root/'.venv/bin/python') if p.is_file()), None)
    if python is None or not (root/'stencil_lab/studio.py').is_file():
        raise FileNotFoundError(f'Backstage environment or Stencil Lab adapter missing: {root}')
    return python


def merge(base, donor, box):
    """Replace an explicitly selected region, not the entire stencil."""
    x,y,r,b = box
    if not (0 <= x < r <= base.width and 0 <= y < b <= base.height):
        raise ValueError('Select a region inside the canvas.')
    if donor.size != base.size:
        raise ValueError('Candidate sizes differ; cannot safely align.')
    result = base.copy()
    result.paste(donor.crop(box), (x,y))
    return result


def commit(studio, source, result):
    studio.tutor_source = identity(source)
    studio.tutor_attempt = result.copy()
    studio.project.change(result.copy())
    studio.dirty = True
    studio.reset_controls()
    studio.sync()


class RegionView(Focus):
    """Show an exact rectangle without the Portrait Lab's shadow-lift preview."""
    def mouseReleaseEvent(self, e):
        self.mouseMoveEvent(e)
        self.start = None
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#10131a"))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        a = self.area()
        p.drawPixmap(a, self.original)
        if self.region:
            x,y,r,b = self.region
            sx,sy = a.width()/self.photo.width,a.height()/self.photo.height
            rect = QRect(a.x()+round(x*sx),a.y()+round(y*sy),round((r-x)*sx),round((b-y)*sy))
            p.setPen(QPen(QColor("#ffd266"),2))
            p.drawRect(rect)
        p.end()


class LabOptions(QDialog):
    def __init__(self, parent, photo, root):
        super().__init__(parent)
        self.setWindowTitle('Stencil Lab · current photograph')
        self.resize(760, 510)
        self.files = []
        self.root = root
        row = QHBoxLayout(self)
        self.focus = RegionView(photo)
        row.addWidget(self.focus, 1)
        col = QVBoxLayout()
        row.addLayout(col,1)
        col.addWidget(QLabel('Subject profile'))
        self.profile = QComboBox()
        self.profile.addItems(['Portrait', 'Animal', 'Scene', 'General'])
        col.addWidget(self.profile)
        self.mode = QComboBox()
        self.mode.addItems(['Automatic artistic references', 'Choose reference stencils', 'No references'])
        col.addWidget(self.mode)
        self.count = QSpinBox()
        self.count.setRange(1,20)
        self.count.setValue(3)
        self.count.setPrefix('References: ')
        col.addWidget(self.count)
        self.pick = QPushButton('Choose reference files…')
        self.pick.clicked.connect(self.choose)
        col.addWidget(self.pick)
        self.names = QLabel('')
        self.names.setWordWrap(True)
        col.addWidget(self.names)
        self.compare = QCheckBox('Compare recipes A / B / C (slower)')
        self.compare.setChecked(True)
        col.addWidget(self.compare)
        self.education = QCheckBox('Education audition · base vs trained Icon')
        col.addWidget(self.education)
        self.strength = QSpinBox()
        self.strength.setRange(10,150)
        self.strength.setValue(100)
        self.strength.setSuffix('% LoRA strength')
        col.addWidget(self.strength)
        self.education.toggled.connect(lambda checked: self.mode.setCurrentIndex(2) if checked else None)
        self.detail = QCheckBox('Regenerate selected detail (drag on photo)')
        col.addWidget(self.detail)
        self.seed = QSpinBox()
        self.seed.setRange(0, 2147483647)
        self.seed.setValue(42)
        self.seed.setPrefix('Seed: ')
        col.addWidget(self.seed)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText('Optional instructions: preserve chin, crown, eyes…')
        col.addWidget(self.notes,1)
        self.start = QPushButton('Generate')
        self.start.setObjectName('primary')
        self.start.clicked.connect(self.validate)
        col.addWidget(self.start)
        cancel = QPushButton('Cancel')
        cancel.clicked.connect(self.reject)
        col.addWidget(cancel)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.refresh()
        from .themes.atelier_workspace import collapse_lab_options
        collapse_lab_options(self, col)

    def refresh(self):
        self.count.setVisible(self.mode.currentIndex()==0)
        self.pick.setVisible(self.mode.currentIndex()==1)
        self.names.setVisible(self.mode.currentIndex()==1)
        self.names.setText(', '.join(Path(p).name for p in self.files) or 'No files selected')

    def choose(self):
        files,_ = QFileDialog.getOpenFileNames(self,'Choose style stencils',str(self.root/'datasets/references'),
                                               'Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)')
        if len(files)>20:
            QMessageBox.warning(self,'References','Choose at most 20.')
        elif files:
            self.files = list(dict.fromkeys(files))
        self.refresh()

    def request(self):
        mode = self.mode.currentIndex()
        detail = None
        if self.detail.isChecked() and not self.education.isChecked():
            if self.focus.region is None:
                raise ValueError('Drag a rectangle on the source first.')
            x,y,r,b = self.focus.region
            w,h = self.focus.photo.size
            left,top,right,bottom = [round(v*100/n) for v,n in ((x,w),(y,h),(r,w),(b,h))]
            detail=[left,top,right-left,bottom-top]
            if min(detail[2:])<5:
                raise ValueError('Detail must cover at least 5% of the width and height.')
        if mode==1 and not self.files and not self.education.isChecked():
            raise ValueError('Choose reference files or another reference mode.')
        return dict(profile=self.profile.currentText().lower(), references=[self.count.value(),len(self.files),0][mode],
                    manual=self.files if mode==1 else [], compare=self.compare.isChecked(), detail=detail,
                    seed=self.seed.value(), instructions=self.notes.toPlainText(),
                    education=self.education.isChecked(), strength=self.strength.value()/100)

    def validate(self):
        try:
            self.request()
        except ValueError as e:
            QMessageBox.warning(self,'Stencil Lab',str(e))
        else:
            self.accept()


class LabRun(QDialog):
    def __init__(self, parent, source, request, root):
        super().__init__(parent)
        self.setWindowTitle('Stencil Lab · generation')
        self.resize(700,360)
        self.root = Path(root)
        self.python = paths(root)
        self.temp = tempfile.TemporaryDirectory(prefix='understudy-stencil-')
        self.work = Path(self.temp.name)
        source.convert('RGB').save(self.work/'source.png')
        (self.work/'request.json').write_text(json.dumps(request),encoding='utf8')
        self.out = self.root/'output'/'stencil_lab'/('studio-'+uuid.uuid4().hex)
        self.candidates = {}
        self._done = self.cancelled = False
        self.failure = ''
        self.started = time.monotonic()
        self.last = ''
        layout = QVBoxLayout(self)
        self.status = QLabel('Starting Backstage…')
        layout.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0,0)
        layout.addWidget(self.bar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log,1)
        self.cancel = QPushButton('Stop waiting')
        self.cancel.clicked.connect(self.reject)
        layout.addWidget(self.cancel)
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(self.root))
        env = QProcessEnvironment.systemEnvironment()
        for key in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE','PYTHONUNBUFFERED'):
            env.insert(key,'1')
        self.process.setProcessEnvironment(env)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_log)
        self.process.finished.connect(self.worker_done)
        self.process.errorOccurred.connect(self.error)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(500)
        self.process.start(str(self.python),['-u','-m','stencil_lab.studio','--source',str(self.work/'source.png'),
                            '--request',str(self.work/'request.json'),'--output',str(self.out)])

    def read_log(self):
        chunk = bytes(self.process.readAllStandardOutput()).decode('utf8',errors='replace')
        if chunk:
            self.last = (self.last+chunk)[-4000:]
            self.log.setPlainText(self.last.replace('\r','\n'))
            self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def refresh(self):
        try:
            info = json.loads((self.out/'run.json').read_text(encoding='utf8'))
            jobs = [j['label'] for j in info['jobs']]
            for name in jobs:
                if name not in self.candidates and (self.out/(name+'.png')).is_file():
                    self.candidates[name] = load_image(self.out/(name+'.png'))
            self.bar.setRange(0,len(jobs))
            self.bar.setValue(len(self.candidates))
        except (OSError,ValueError,KeyError):
            jobs = []
        self.status.setText(f'{len(self.candidates)} / {len(jobs) or "?"} candidates saved · {int(time.monotonic()-self.started)}s elapsed')

    def error(self, error):
        if error==QProcess.ProcessError.FailedToStart:
            self.failure=self.process.errorString()
            self.worker_done(1,QProcess.ExitStatus.CrashExit)

    def worker_done(self, code, status):
        if self._done:
            return
        self._done=True
        self.timer.stop()
        self.read_log()
        self.refresh()
        self.temp.cleanup()
        if code or status!=QProcess.ExitStatus.NormalExit:
            self.failure=self.failure or ('Stopped waiting. A queued ComfyUI job may still finish.' if self.cancelled else self.last[-1800:])
        if self.candidates:
            super().accept()
        else:
            super().reject()

    def reject(self):
        if self._done:
            return super().reject()
        self.cancelled=True
        self.cancel.setEnabled(False)
        self.process.kill()


class LabReview(Review):
    def __init__(self, parent, photo, candidates):
        self.candidates = candidates
        self.photo = photo
        super().__init__(parent,photo,[(TITLES[k],None,None,v) for k,v in candidates.items()])
        self.result_image = None
        row = QHBoxLayout()
        self.base = QComboBox()
        self.donor = QComboBox()
        for box, title in ((self.base,'Base'),(self.donor,'Donor')):
            row.addWidget(QLabel(title))
            box.addItems(list(candidates))
            row.addWidget(box)
        if len(candidates)>1:
            self.donor.setCurrentIndex(1)
        combine=QPushButton('Combine selected region…')
        combine.clicked.connect(self.combine)
        combine.setEnabled(len(candidates)>1)
        row.addWidget(combine)
        self.layout().insertLayout(self.layout().count()-2,row)

    def pick(self,i):
        self.result_image=list(self.candidates.values())[i].copy()
        super().pick(i)

    def combine(self):
        base=self.candidates[self.base.currentText()]
        donor=self.candidates[self.donor.currentText()]
        d=QDialog(self)
        d.setWindowTitle('Drag a rectangle to copy the corresponding donor region')
        d.resize(850,550)
        col=QVBoxLayout(d)
        row=QHBoxLayout()
        col.addLayout(row,1)
        focus=RegionView(base)
        row.addWidget(focus,1)
        reference=RegionView(donor)
        reference.setEnabled(False)
        row.addWidget(reference,1)
        note=QLabel('Base (left) · Donor (right). Check alignment before accepting.')
        col.addWidget(note)
        btn=QPushButton('Preview composite')
        col.addWidget(btn)
        def preview():
            try:
                if focus.region is None:
                    raise ValueError('Select a rectangle on the base.')
                im=merge(base,donor,focus.region)
            except ValueError as e:
                note.setText(str(e))
                return
            review=Review(d,self.photo,[('Composite',None,None,im)])
            review.save.hide()
            if review.exec()==QDialog.DialogCode.Accepted:
                self.result_image=im
                d.accept()
            review.deleteLater()
        btn.clicked.connect(preview)
        if d.exec()==QDialog.DialogCode.Accepted:
            self.accept()
        d.deleteLater()


def open_lab(studio, root=DEFAULT_BACKSTAGE):
    source=studio.project.generation_photo()
    if source is None:
        return studio.message('Open a photograph first.')
    root=Path(root)
    try:
        paths(root)
        options=LabOptions(studio,source,root)
        try:
            if options.exec()!=QDialog.DialogCode.Accepted:
                return
            request=options.request()
        finally:
            options.deleteLater()
        run=LabRun(studio,source,request,root)
        try:
            run.exec()
            if run.failure:
                studio.message(run.failure)
            if not run.candidates:
                return
            candidates=run.candidates.copy()
            out=run.out
        finally:
            run.deleteLater()
        review=LabReview(studio,source,candidates)
        try:
            if review.exec()!=QDialog.DialogCode.Accepted or review.result_image is None:
                return
            result=review.result_image
            commit(studio,source,result)
            if review.save.isChecked():
                try:
                    info=json.loads((out/'run.json').read_text(encoding='utf8'))
                    save_pair(source,('Stencil Lab',source,request,result,[Path(r['path']).name for r in info['references']]))
                except (OSError,ValueError,KeyError) as e:
                    studio.message(f'Stencil applied, but approval could not be saved: {e}')
        finally:
            review.deleteLater()
    except Exception as e:
        studio.message(str(e))
