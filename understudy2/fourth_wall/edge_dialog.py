"""Review cleanup of one composite before committing the pane changes."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QFormLayout,
    QSpinBox,QDialogButtonBox,QComboBox,QGraphicsView,QGraphicsScene,QPushButton)
from PySide6.QtGui import QPixmap,QImage,QPainter
from PySide6.QtCore import Qt,QTimer
import numpy as np
from .refinement import refine,combine,stack_masks,updated

class Controls:
    def __init__(self,form):
        self.fields={}
        for key,title,lo,hi,value in [
                ('smoothing','Contour smoothing',0,100,35),
                ('noise','Speck removal',0,100,20),
                ('preserve','Fine detail protection',0,100,90),
                ('weight','Ink weight',-100,100,0)]:
            box=QSpinBox()
            box.setRange(lo,hi)
            box.setValue(value)
            box.setSuffix('%')
            box.setSingleStep(5)
            form.addRow(title,box)
            self.fields[key]=box
    def values(self):
        return {k:v.value() for k,v in self.fields.items()}

class Preview(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setMinimumSize(280,280)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,False)
    def show_mask(self,mask):
        h,w=mask.shape
        arr=np.ascontiguousarray(np.uint8(~mask)*255)
        pix=QPixmap.fromImage(QImage(arr.tobytes(),w,h,w,QImage.Format.Format_Grayscale8).copy())
        self.scene().clear()
        self.scene().addPixmap(pix)
        self.setSceneRect(0,0,w,h)
        self.fit()
    def fit(self):
        self.fitInView(self.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
    def wheelEvent(self,e):
        z=1.25 if e.angleDelta().y()>0 else .8
        if .03<self.transform().m11()*z<16:
            self.scale(z,z)
        e.accept()

class EdgeDialog(QDialog):
    def __init__(self,scene,parent=None):
        super().__init__(parent)
        self.setWindowTitle('Refine edges')
        self.resize(1150,760)
        self.original_scene=scene
        self.masks=stack_masks(scene)
        self.raw=combine(self.masks)
        if not self.raw.any():
            raise ValueError('No ink present on visible panes.')
        self.target=self.raw
        layout=QVBoxLayout(self)
        row=QHBoxLayout()
        layout.addLayout(row,1)
        self.views=[]
        for heading in ['Before','Refined']:
            col=QVBoxLayout()
            row.addLayout(col)
            col.addWidget(QLabel(heading))
            view=Preview()
            col.addWidget(view,1)
            self.views.append(view)
        form=QFormLayout()
        layout.addLayout(form)
        self.controls=Controls(form)
        self.stats=QLabel()
        layout.addWidget(self.stats)
        hint=QLabel('Scroll to inspect pixels. Drag to pan. Cleanup bakes visible pane transforms into print-aligned masks. Undo restores originals.')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        fit=QPushButton('Fit both previews')
        fit.clicked.connect(lambda:[v.fit() for v in self.views])
        layout.addWidget(fit)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Apply to visible panes')
        self.buttons.accepted.connect(self.commit)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        for box in self.controls.fields.values():
            box.valueChanged.connect(lambda _:self.timer.start(180))
        self.views[0].show_mask(self.raw)
        self.refresh()
        QTimer.singleShot(0,lambda:[v.fit() for v in self.views])
    def refresh(self):
        self.target=refine(self.raw,**self.controls.values())
        self.views[1].show_mask(self.target)
        removed=int(np.sum(self.raw & ~self.target))
        added=int(np.sum(self.target & ~self.raw))
        self.stats.setText(f'{removed:,} pixels removed   /   {added:,} added   /   {self.target.mean():.1%} ink coverage')
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.target.any()))
    def commit(self):
        self.timer.stop()
        self.refresh()
        if self.target.any():
            self.refined_scene=updated(self.original_scene,self.masks,self.target)
            self.accept()
