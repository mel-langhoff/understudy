from pathlib import Path
from PySide6.QtWidgets import (QDialog,QHBoxLayout,QVBoxLayout,QPushButton,
 QLabel,QCheckBox,QSpinBox,QComboBox,QMessageBox)
from PySide6.QtCore import Qt
from ..ui import pix
from . import quality14 as q
from PIL import Image,ImageChops

class Fit(QDialog):
    def __init__(self,host):
        super().__init__(host)
        self.host=host;self.folder=Path(host.record['folder'])
        self.original=host.raw.convert('RGB')
        self.maps=q.load(self.folder,self.original)
        self.setWindowTitle('Icon Gold 27.0 · Fit expression on CPU')
        layout=QVBoxLayout(self)
        controls=QHBoxLayout();layout.addLayout(controls)
        self.face=QComboBox()
        self.face.addItems([f'Face {i+1}' for i in range(len(self.maps))])
        controls.addWidget(self.face)
        self.amount=QSpinBox();self.amount.setRange(10,100);self.amount.setValue(65)
        self.amount.setSuffix('%');controls.addWidget(QLabel('Amount'));controls.addWidget(self.amount)
        self.checks={}
        for name in ('right_eye','left_eye','right_brow','left_brow','lips'):
            check=QCheckBox('Smile' if name=='lips' else name.replace('_',' ').capitalize())
            check.setChecked(True);controls.addWidget(check);self.checks[name]=check
        layout.addWidget(QLabel('Sides are from the subject’s perspective. Checked features apply to the selected face only.'))
        row=QHBoxLayout();layout.addLayout(row);self.views=[]
        for label in ('Photo','Current','Proposed'):
            col=QVBoxLayout();row.addLayout(col);col.addWidget(QLabel(label))
            view=QLabel();col.addWidget(view);self.views.append(view)
        self.info=QLabel();self.info.setWordWrap(True);layout.addWidget(self.info)
        self.keep=QPushButton('Keep as revision');layout.addWidget(self.keep)
        self.keep.clicked.connect(self.apply)
        cancel=QPushButton('Cancel');cancel.clicked.connect(self.reject);layout.addWidget(cancel)
        self.face.currentIndexChanged.connect(self.refresh);self.amount.valueChanged.connect(self.refresh)
        for check in self.checks.values():check.toggled.connect(self.refresh)
        from .help15 import bind
        bind(self)
        self.refresh()
    def refresh(self,*args):
        self.keep.setEnabled(False)
        try:
            idx=self.face.currentIndex();features=[n for n,c in self.checks.items() if c.isChecked()]
            level=self.amount.value()/100
            self.new,logs,box=q.adjust(self.original,self.maps,idx,features,level)
            self.meta=dict(face=idx+1,amount=level,features=logs,version='20.0')
            with Image.open(self.folder/'reference.png') as im:photo=im.convert('RGB')
            size=min(330,self.screen().availableGeometry().width()//4)
            for view,src in zip(self.views,(photo,self.original,self.new)):
                view.setPixmap(pix(src.crop(box)).scaled(size,size,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            changed=bool(ImageChops.difference(self.original,self.new).getbbox())
            self.keep.setEnabled(changed)
            self.info.setText(('Preview of illustration before ink finish. ' if changed else 'No safe change. ')+
                ' · '.join(k.replace('_',' ')+' '+v for k,v in logs.items()))
        except Exception as exc:self.info.setText(str(exc))
    def apply(self):
        try:
            dest=q.save(self.folder,self.original,self.new,self.meta)
            self.host.change_detail(self.new,dest)
            self.host.status.setText('Expression revision ready. Check the proof or Undo refinement.')
            self.accept()
        except Exception as exc:QMessageBox.warning(self,'Fit expression',str(exc))
