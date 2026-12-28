from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPainter,QColor,QPen,QFont
from PySide6.QtWidgets import (QDialog,QWidget,QHBoxLayout,QVBoxLayout,QLabel,
    QPushButton,QCheckBox,QListWidget,QDoubleSpinBox,QFormLayout,QFileDialog,
    QMessageBox,QComboBox,QDialogButtonBox)
from .edit import Draft
from .model import artwork
from .viewport import bitmap


class Canvas(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor=editor
        self.setMinimumSize(340,350)
        self.last=None
        self.box=QRectF()
        self.ghosts=[]
        s=editor.scene
        d=editor.draft
        for i,color in [(editor.index-1,'#bc62ac'),(editor.index+1,'#4ea8c3')]:
            if 0<=i<len(s.panes) and s.panes[i].visible:
                self.ghosts.append(bitmap(s.panes[i].render(d.width,d.height,d.dpi),color))
        self.cached=None

    def refresh(self):
        self.cached=None
        self.update()

    def paintEvent(self,event):
        e=self.editor
        d=e.draft
        with QPainter(self) as q:
            q.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
            q.fillRect(self.rect(),QColor('#080e17'))
            ratio=min((self.width()-40)/d.width,(self.height()-40)/d.height)
            w,h=d.width*ratio,d.height*ratio
            self.box=QRectF((self.width()-w)/2,(self.height()-h)/2,w,h)
            q.fillRect(self.box,QColor('#f6f4ef'))
            q.save()
            q.setClipRect(self.box)
            if e.ghost.isChecked():
                q.setOpacity(.32)
                for im in self.ghosts:
                    q.drawImage(self.box,im)
            q.setOpacity(1)
            if self.cached is None:
                self.cached=bitmap(d.composed(),'#171b26')
            q.drawImage(self.box,self.cached)
            if e.grid.isChecked():
                q.setPen(QPen(QColor(44,110,120,75),1,Qt.PenStyle.DashLine))
                for x in range(1,round(d.width*2)):
                    xx=self.box.left()+x*ratio/2
                    q.drawLine(QPointF(xx,self.box.top()),QPointF(xx,self.box.bottom()))
                for y in range(1,round(d.height*2)):
                    yy=self.box.top()+y*ratio/2
                    q.drawLine(QPointF(self.box.left(),yy),QPointF(self.box.right(),yy))
                q.setPen(QPen(QColor('#ca8d44'),1))
                q.drawLine(QPointF(self.box.center().x(),self.box.top()),QPointF(self.box.center().x(),self.box.bottom()))
                q.drawLine(QPointF(self.box.left(),self.box.center().y()),QPointF(self.box.right(),self.box.center().y()))
            q.restore()
            q.setPen(QPen(QColor('#d8bc82'),1))
            q.drawRect(self.box)

    def pixel(self,p):
        mask=self.editor.draft.ink
        return ((p.x()-self.box.left())/self.box.width()*mask.width,
                (p.y()-self.box.top())/self.box.height()*mask.height)

    def mousePressEvent(self,event):
        e=self.editor
        if event.button()!=Qt.MouseButton.LeftButton or not self.box.contains(event.position()):
            return
        mode=e.mode.currentText()
        if mode=='Move overlay':
            if e.selected() is None:
                return
        elif e.draft.overlays:
            e.status.setText('Merge your overlays before drawing or erasing.')
            return
        e.draft.remember()
        self.last=event.position()
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self,event):
        if self.last is None:
            return
        e=self.editor
        p=event.position()
        if e.mode.currentText()=='Move overlay':
            item=e.selected()
            if item:
                delta=p-self.last
                item.x=max(-32,min(32,item.x+delta.x()/self.box.width()*e.draft.width))
                item.y=max(-32,min(32,item.y+delta.y()/self.box.height()*e.draft.height))
                e.sync_fields()
        else:
            e.draft.stroke(self.pixel(self.last),self.pixel(p),e.brush.value(),e.mode.currentText()=='Erase')
        self.last=p
        self.refresh()

    def mouseReleaseEvent(self,event):
        self.last=None


class Editor(QDialog):
    def __init__(self,scene,index,parent=None):
        super().__init__(parent)
        self.scene,self.index=scene,index
        self.draft=Draft(scene,index)
        self.setWindowTitle(f'Engrave · Pane {index+1:02} · {scene.panes[index].name}')
        self.resize(1070,760)
        self.lock=False
        root=QHBoxLayout(self)
        left=QVBoxLayout()
        root.addLayout(left,1)
        self.canvas=Canvas(self)
        title=QLabel('INDIVIDUAL PANE  •  Black marks engrave')
        title.setObjectName('section')
        left.addWidget(title)
        left.addWidget(self.canvas,1)
        self.status=QLabel('Pink = front neighbor   ·   Blue = rear neighbor   ·   Guides never export')
        left.addWidget(self.status)
        right=QVBoxLayout()
        root.addLayout(right)
        self.mode=QComboBox()
        self.mode.addItems(['Draw','Erase','Move overlay'])
        right.addWidget(QLabel('Tool'))
        right.addWidget(self.mode)
        self.brush=QDoubleSpinBox()
        self.brush.setDecimals(3)
        self.brush.setRange(.005,.5)
        self.brush.setSingleStep(.01)
        self.brush.setValue(.035)
        self.brush.setSuffix(' in')
        right.addWidget(QLabel('Brush diameter'))
        right.addWidget(self.brush)
        self.grid=QCheckBox('Half-inch grid + center guides')
        self.grid.setChecked(True)
        self.ghost=QCheckBox('Show neighboring panes')
        self.ghost.setChecked(True)
        for check in (self.grid,self.ghost):
            check.toggled.connect(self.canvas.update)
            right.addWidget(check)
        right.addWidget(QLabel('ARTWORK OVERLAYS'))
        self.items=QListWidget()
        self.items.setMaximumHeight(140)
        self.items.currentRowChanged.connect(self.sync_fields)
        right.addWidget(self.items)
        self.btn(right,'Add artwork…',self.add)
        self.btn(right,'Remove selected overlay',self.remove)
        self.fields={}
        form=QFormLayout()
        for label,key,low,high,step in [('Scale','scale',.05,4,.05),('Angle','angle',-180,180,5),
            ('X (in)','x',-32,32,.05),('Y (in)','y',-32,32,.05),('Threshold','threshold',1,255,5)]:
            box=QDoubleSpinBox()
            box.setRange(low,high)
            box.setSingleStep(step)
            box.setDecimals(0 if key in ('angle','threshold') else 3)
            box.setKeyboardTracking(False)
            box.valueChanged.connect(lambda val,k=key:self.set_field(k,val))
            form.addRow(label,box)
            self.fields[key]=box
        right.addLayout(form)
        self.btn(right,'Merge overlays into drawing',self.merge)
        self.btn(right,'Undo edit',lambda:self.travel(self.draft.past,self.draft.future))
        self.btn(right,'Redo edit',lambda:self.travel(self.draft.future,self.draft.past))
        right.addStretch()
        note=QLabel('Apply rasterizes this pane. Undo in the main workspace restores the original artwork and transforms.')
        note.setWordWrap(True)
        note.setFixedWidth(225)
        right.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Apply|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.accept)
        buttons.rejected.connect(self.reject)
        right.addWidget(buttons)
        self.sync_items()

    def btn(self,layout,text,fn):
        b=QPushButton(text)
        b.clicked.connect(fn)
        layout.addWidget(b)

    def selected(self):
        i=self.items.currentRow()
        return self.draft.overlays[i] if 0<=i<len(self.draft.overlays) else None

    def sync_items(self):
        self.items.clear()
        for item in self.draft.overlays:
            self.items.addItem(item.name)
        self.items.setCurrentRow(len(self.draft.overlays)-1)
        self.sync_fields()
        self.canvas.refresh()

    def sync_fields(self,*args):
        self.lock=True
        p=self.selected()
        for key,w in self.fields.items():
            w.setEnabled(p is not None)
            if p is not None:
                w.setValue(getattr(p,key))
        self.lock=False

    def set_field(self,key,val):
        p=self.selected()
        if p is not None and not self.lock and getattr(p,key)!=val:
            self.draft.remember()
            setattr(p,key,val)
            self.canvas.refresh()

    def add(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Import overlays','','Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)')
        try:
            images=[artwork(path) for path in paths]
        except Exception as exc:
            QMessageBox.warning(self,'Import',str(exc))
            return
        for path,image in zip(paths,images):
            self.draft.overlay(image,Path(path).stem)
        if images:
            self.mode.setCurrentText('Move overlay')
            self.sync_items()

    def remove(self):
        if self.selected() is not None:
            self.draft.remember()
            self.draft.overlays.pop(self.items.currentRow())
            self.sync_items()

    def merge(self):
        if self.draft.overlays:
            self.draft.merge()
            self.sync_items()
        self.mode.setCurrentText('Draw')
        self.status.setText('Merged artwork can now be drawn on or erased.')

    def travel(self,src,dst):
        self.draft.history(src,dst)
        self.sync_items()
