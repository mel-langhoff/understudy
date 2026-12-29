"""Generate all ink finishes from one existing image, with background CPU work."""
import queue
from copy import deepcopy
from PySide6.QtCore import Qt,QSize,QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QPushButton,
    QToolButton,QButtonGroup,QLabel,QScrollArea,QWidget,QProgressBar,QSizePolicy)
from ..ui import pix
from .finish20 import gallery,MODES
from .help15 import INK

class Compare(QDialog):
    def __init__(self,parent,selected):
        super().__init__(parent)
        self.host=parent
        image,record,matching,label,bypass=selected
        self.source=image.copy();self.matching=matching;self.label=label
        self.photo_only=parent.raw is None and matching is None
        self.level=parent.threshold.value();self.face_detail=parent.face_detail23.value()
        self.modes=tuple(dict.fromkeys(parent.ink_mode.itemText(i) for i in range(parent.ink_mode.count())))
        self.current=parent.ink_mode.currentText()
        self.original=bypass
        self.record=deepcopy(record)
        if self.photo_only:
            group=parent.subject18.currentData() or ("Portraits" if parent.portrait.isChecked() else "Photo only")
            self.record={"settings":{"subject18":group,"portrait":group=="Portraits"}}
        self.portrait=self.record.get('settings',{}).get('portrait',False)
        self.setWindowTitle('Icon Gold 27.0 · All ink finishes')
        self.selected=self.current;self.results={};self.failed=set();self.cells={};self.count=0;self.user_selected=False
        self.work=None;self.pending=None
        screen=self.screen().availableGeometry()
        self.resize(min(1150,screen.width()-40),min(860,screen.height()-70))
        layout=QVBoxLayout(self)
        self.status=QLabel(f'{len(self.modes)} finishes · Threshold {self.level} · Facial detail {self.face_detail}% · CPU only')
        layout.addWidget(self.status)
        source_note=QLabel(self.label+(' · These are CPU finish examples of the input photo. Generate once to see actual Icon artwork.' if self.photo_only else ''))
        source_note.setWordWrap(True);layout.addWidget(source_note)
        self.progress=QProgressBar();self.progress.setRange(0,len(self.modes));self.progress.setValue(0)
        self.progress.setFormat('%v of %m · %p%');layout.addWidget(self.progress)
        main=QHBoxLayout();layout.addLayout(main,1)
        scroll=QScrollArea();scroll.setWidgetResizable(True)
        content=QWidget();grid=QGridLayout(content)
        grid.setSpacing(8);scroll.setWidget(content);main.addWidget(scroll,3)
        cols=3 if screen.width()>=1080 else 2
        self.buttons=QButtonGroup(self);self.buttons.setExclusive(True)
        for i,name in enumerate(self.modes):
            cell=QToolButton();cell.setText(name);cell.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            cell.setIconSize(QSize(168,132));cell.setMinimumSize(178,168)
            cell.setCheckable(True);cell.setEnabled(False);cell.setToolTip(INK.get(name,'Preview '+name))
            cell.clicked.connect(lambda checked=False,m=name:self.select(m,True))
            self.buttons.addButton(cell);self.cells[name]=cell
            grid.addWidget(cell,i//cols,i%cols)
        grid.setRowStretch((len(self.modes)+cols-1)//cols,1)
        right=QVBoxLayout();main.addLayout(right,2)
        self.title=QLabel('Select a finished thumbnail');self.title.setWordWrap(True);right.addWidget(self.title)
        self.large=QLabel('Waiting for previews…');self.large.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.large.setMinimumSize(200,240)
        self.large.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored);right.addWidget(self.large,1)
        self.help=QLabel('');self.help.setWordWrap(True);right.addWidget(self.help)
        self.keep=QPushButton('Choose finish for next generation' if self.photo_only else 'Use selected finish');self.keep.setEnabled(False);self.keep.clicked.connect(self.choose);right.addWidget(self.keep)
        self.stop=QPushButton('Cancel preview generation');self.stop.clicked.connect(self.cancel_previews);right.addWidget(self.stop)
        self.close_button=QPushButton('Close without changing');self.close_button.clicked.connect(self.reject);right.addWidget(self.close_button)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll)
        QTimer.singleShot(0,self.start)

    def start(self):
        if self.work is not None or self.pending:return
        from ...babies57.jobs import Work
        self.work=Work(lambda emit,cancel:gallery(self.source,self.level,self.modes,self.portrait,
                        self.record,not self.original,emit,cancel,self.face_detail))
        self.work.start();self.timer.start(75)

    def select(self,name,user=False):
        if name not in self.results:return
        if user:self.user_selected=True
        self.selected=name;self.cells[name].setChecked(True)
        self.title.setText(name+(' · current finish' if name==self.current else ''))
        self.help.setText(INK.get(name,''))
        self.keep.setEnabled(self.pending is None)
        self.update_large()

    def update_large(self):
        if self.selected not in self.results:return
        pm=pix(self.results[self.selected])
        self.large.setPixmap(pm.scaled(self.large.size(),Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'large'):self.update_large()

    def poll(self):
        while self.work:
            try:event=self.work.events.get_nowait()
            except queue.Empty:return
            if event[0]=='progress':
                name,thumb,large,error=event[1];self.count+=1
                self.progress.setValue(self.count)
                cell=self.cells[name]
                if error:
                    self.failed.add(name);cell.setText(name+' · unavailable');cell.setToolTip(error)
                else:
                    self.results[name]=large
                    cell.setIcon(QIcon(pix(thumb)));cell.setEnabled(True)
                    if (name==self.current and not self.user_selected) or self.selected not in self.results:self.select(name)
                self.status.setText(f'{self.count} of {len(self.modes)} finishes · CPU only')
                continue
            _,_,error=event;self.timer.stop();self.work.join();self.work=None
            self.stop.setEnabled(False)
            self.status.setText(error.splitlines()[0] if error else
                 f'{len(self.results)} previews ready'+(f' · {len(self.failed)} unavailable' if self.failed else '')+
                 (' · stopped early' if self.count<len(self.modes) else ' · CPU only'))
            if self.pending=='apply':self.apply()
            elif self.pending=='close':super().reject()

    def cancel_previews(self):
        if self.work:
            self.work.cancel();self.stop.setEnabled(False);self.status.setText('Stopping after current CPU finish…')

    def choose(self):
        if self.selected not in self.results:return
        if self.work:
            self.pending='apply';self.chosen=self.selected;self.keep.setEnabled(False)
            self.cancel_previews()
        else:self.chosen=self.selected;self.apply()

    def apply(self):
        from PySide6.QtWidgets import QMessageBox
        try:
            if self.matching is not None:
                self.host.load_take(*self.matching)
                self.matching=None
            self.host.ink_mode.setCurrentText(self.chosen)
            if not self.photo_only:
                self.host.binary.setChecked(True)
            self.host.refresh()
            if self.photo_only:
                self.host.status.setText('Selected '+self.chosen+' for the next generation. No artwork changed.')
            super().accept()
        except Exception as exc:
            self.pending=None
            self.keep.setEnabled(True)
            QMessageBox.warning(self,'Apply finish',str(exc))

    def reject(self):
        if self.work:
            self.pending='close';self.keep.setEnabled(False);self.cancel_previews()
        else:super().reject()

    def closeEvent(self,event):
        if self.work:
            self.reject();event.ignore()
        else:super().closeEvent(event)
