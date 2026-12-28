"""Heuristic feature-aware layout. No new engraving pixels are generated."""
from copy import copy
import numpy as np
import cv2
from . import tutor

def face_box(rgb):
    # Some head poses, shadows and hats defeat this detector; manual box is supported.
    from pathlib import Path
    path=Path(cv2.data.haarcascades)/'haarcascade_frontalface_default.xml' if hasattr(cv2,'data') else None
    if path is None or not path.is_file():
        return None
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    scale=min(1.,640/max(gray.shape))
    small=cv2.resize(gray,None,fx=scale,fy=scale)
    faces=cv2.CascadeClassifier(str(path)).detectMultiScale(cv2.equalizeHist(small),1.1,5,minSize=(35,35))
    if not len(faces):
        return None
    return tuple(round(v/scale) for v in max(faces,key=lambda b:b[2]*b[3]))

def groups(r,box):
    # Original object/depth regions remain the fallback outside the face.
    result=r.regions.astype('int32').copy()+1
    if box is None:
        return result
    x,y,w,h=box
    if w<8 or h<8:
        raise ValueError('Draw a larger rectangle around the face.')
    zone=np.zeros(r.ink.shape,'uint8')
    def ellipse(cx,cy,rx,ry,tag):
        cv2.ellipse(zone,(round(x+w*cx),round(y+h*cy)),
                    (max(1,round(w*rx)),max(1,round(h*ry))),0,0,360,tag,-1)
    ellipse(.5,.50,.56,.60,1)  # face and jaw boundary
    ellipse(.5,.88,.36,.23,2)  # chin
    ellipse(.5,.75,.31,.13,3)  # mouth
    ellipse(.5,.51,.15,.22,4)  # nose
    ellipse(.29,.34,.22,.13,5) # left eye/brow
    ellipse(.71,.34,.22,.13,6) # right eye/brow
    # Group each feature as a unit instead of slicing it by depth.
    for tag in range(1,7):
        result[zone==tag]=int(result.max())+1
    return result

def build(r,box=None,learn=False,balance=65,spread=100,detect=True):
    new=copy(r)
    new.kind='artist'
    new.face_box=face_box(r.rgb) if box is None and detect else box
    new.regions=groups(r,new.face_box)
    new.locked=np.zeros_like(r.ink)
    new.owners=r.owners.copy()
    new.artist_source=r
    return replan(new,balance,spread,learn)

def replan(r,balance=65,spread=100,learn=False):
    if not 0<=balance<=100 or not 0<=spread<=200:
        raise ValueError('Settings out of range')
    remembered=r.owners.copy()
    ids,X,n=tutor.features(r)
    depth=X[:,1]
    order=np.argsort(-depth,kind='stable')
    # Quantiles use sublinear group weights so one massive component
    # cannot force every other feature into the same plane.
    wt=n[order]**.65
    rank=(wt.cumsum()-wt/2)/wt.sum()
    pos=np.full(len(ids),.5)
    if len(ids)>1:
        pos[order]=(rank-rank[0])/np.ptp(rank)
    hi,lo=np.percentile(r.depth[r.ink],[99,1])
    natural=np.clip((hi-depth)/max(hi-lo,1e-6),0,1) if hi-lo>1e-6 else np.full(len(ids),.5)
    mix=natural*(1-balance/100)+pos*(balance/100)
    mix=np.clip(.5+(mix-.5)*spread/100,0,1)
    table=np.zeros(int(r.regions.max())+1,'uint8')
    table[ids]=np.rint(mix*(r.count-1)).astype('uint8')
    r.owners=table[r.regions]
    tutor.prepare(r,False,learn)
    r.owners[r.locked]=remembered[r.locked]
    return r

def suggest(r):
    counts=np.bincount(r.owners[r.ink],minlength=r.count)
    return int(np.count_nonzero(counts))

def preview(parent):
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QSlider,QLabel
    from PySide6.QtCore import Qt
    from .viewport import View
    d=QDialog(parent)
    d.setWindowTitle('Parallax inspection')
    d.resize(790,710)
    layout=QVBoxLayout(d)
    view=View()
    scene=copy(parent.scene_template)
    scene.panes=parent.result_map.panes(compact=parent.compact.isChecked())
    view.scene=scene
    view.yaw=view.pitch=0
    view.crisp=True
    layout.addWidget(view,1)
    controls=QHBoxLayout()
    layout.addLayout(controls)
    slider=QSlider(Qt.Orientation.Horizontal)
    slider.setRange(-60,60)
    slider.valueChanged.connect(lambda v:(setattr(view,'yaw',v),view.update()))
    for name,value in [('Left',-30),('Front',0),('Right',30)]:
        b=QPushButton(name)
        b.clicked.connect(lambda _,v=value:slider.setValue(v))
        controls.addWidget(b)
    controls.addWidget(slider,1)
    layout.addWidget(QLabel('Simulated alignment at the current physical spacing. Inspect feature separation at both angles.'))
    d.exec()
