"""Repair a saved stack at print resolution without requiring its photo."""
from copy import copy
import numpy as np
import cv2
from PIL import Image
from .refinement import stack_masks
from .edit import as_art

def repair_masks(masks,link=1):
    if not masks:
        raise ValueError('No visible artwork.')
    ink=np.logical_or.reduce([m for _,m in masks])
    if not ink.any():
        raise ValueError('No ink on visible panes.')
    owner=np.zeros(ink.shape,'uint8')
    # Frontmost owner for overlaps in the original preview.
    for i,m in reversed(masks):
        owner[m]=i
    bits=ink.astype('uint8')
    if link:
        radius=max(1,round(max(ink.shape)/1400*link))
        kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,2*radius+1))
        bits=cv2.morphologyEx(bits,cv2.MORPH_CLOSE,kernel)|bits
    n,labels=cv2.connectedComponents(bits,8)
    # Count votes by component, then choose weighted median of original pane
    # memberships, minimizing absolute displacement in the stack.
    weights=np.zeros((n,len(masks)),'int32')
    for j,(_,m) in enumerate(masks):
        weights[:,j]=np.bincount(labels[m],minlength=n)
    totals=weights.sum(axis=1)
    median=np.argmax(weights.cumsum(axis=1)*2>=totals[:,None],axis=1)
    table=np.array([i for i,_ in masks],'uint8')[median]
    repaired=table[labels]
    return ink,owner,repaired

def bake(scene,masks,ink,owners):
    result=copy(scene)
    result.panes=[copy(p) for p in scene.panes]
    for i,_ in masks:
        p=result.panes[i]
        mask=ink&(owners==i)
        p.source=as_art(Image.fromarray(mask.astype('uint8')*255)) if mask.any() else None
        p.x=p.y=p.angle=0
        p.scale=1
        p.mirror=p.invert=False
        p.threshold=160
    return result

def show(parent):
    from PySide6.QtWidgets import (QDialog,QHBoxLayout,QVBoxLayout,QLabel,
        QSpinBox,QDialogButtonBox)
    from PySide6.QtCore import Qt,QTimer
    from PySide6.QtGui import QImage,QPixmap
    from .magician import colors
    scene=parent.scene
    masks=stack_masks(scene)
    d=QDialog(parent)
    d.setWindowTitle('Repair connected contours')
    d.resize(990,740)
    layout=QVBoxLayout(d)
    row=QHBoxLayout()
    layout.addLayout(row,1)
    labels=[]
    for title in ['Current assignment','Coherent assignment']:
        col=QVBoxLayout()
        row.addLayout(col)
        col.addWidget(QLabel(title))
        im=QLabel()
        im.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(im,1)
        labels.append(im)
    row=QHBoxLayout()
    layout.addLayout(row)
    row.addWidget(QLabel('Link nearby ink (0 = touching only)'))
    spin=QSpinBox()
    spin.setRange(0,3)
    spin.setValue(1)
    row.addWidget(spin)
    stats=QLabel()
    stats.setWordWrap(True)
    layout.addWidget(stats)
    warning=QLabel('This preserves the visible composite at shared print resolution, but collapses existing overlaps and bakes visible transforms. Hidden panes are unchanged. Undo restores the original stack.')
    warning.setWordWrap(True)
    layout.addWidget(warning)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Apply coherent placement')
    buttons.rejected.connect(d.reject)
    layout.addWidget(buttons)
    state={}
    def refresh():
        ink,owner,repaired=repair_masks(masks,spin.value())
        state.update(ink=ink,owners=repaired)
        for label,which in zip(labels,[owner,repaired]):
            rgb=np.full((*ink.shape,3),255,'uint8')
            rgb[ink]=colors(len(scene.panes))[which[ink]]
            im=Image.fromarray(rgb)
            im.thumbnail((460,500))
            label.setPixmap(QPixmap.fromImage(QImage(im.tobytes(),*im.size,im.width*3,QImage.Format.Format_RGB888).copy()))
        moved=np.count_nonzero(ink&(owner!=repaired))
        stats.setText(f'{moved/ink.sum():.1%} of visible ink moved · {len(np.unique(repaired[ink]))} active panes after repair · no visible ink removed')
    timer=QTimer(d)
    timer.setSingleShot(True)
    timer.timeout.connect(refresh)
    spin.valueChanged.connect(lambda _:timer.start(120))
    def accept():
        timer.stop()
        refresh()
        d.accept()
    buttons.accepted.connect(accept)
    refresh()
    if d.exec()==QDialog.DialogCode.Accepted:
        return bake(scene,masks,state['ink'],state['owners'])
    return None
