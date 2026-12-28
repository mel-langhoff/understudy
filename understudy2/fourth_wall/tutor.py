"""Local, opt-in region regression. Each distinct photo has equal weight."""
import hashlib
import json
from pathlib import Path
from datetime import datetime
from uuid import uuid4
import numpy as np
from PIL import Image

ROOT=Path.home()/'.fourth_wall'/'lessons'

def active_path(kind='legacy'):
    if kind not in ('legacy','objects','contours','artist'):
        raise ValueError('Unknown arrangement')
    return ROOT/('active.txt' if kind=='legacy' else 'active-'+kind+'.txt')

def available():
    return any(active_path(k).is_file() for k in ('legacy','objects','contours','artist'))

def features(r):
    y,x=np.nonzero(r.ink)
    ids,inv,n=np.unique(r.regions[y,x],return_inverse=True,return_counts=True)
    h,w=r.ink.shape
    def mean(a):
        return np.bincount(inv,weights=a)/n
    z=mean(r.depth[y,x])
    X=np.column_stack([np.ones(len(ids)),z,mean(x/w),mean(y/h),
        np.sqrt(n/n.sum()),mean(r.rgb[y,x].mean(axis=1)/255),z*z])
    return ids,X,n

def prepare(r,balance=True,learn=False):
    ids,X,n=features(r)
    current=np.bincount(r.regions[r.ink],weights=r.owners[r.ink])[ids]/n
    if balance:
        # Monotone weighted quantiles. Keep each connected region together.
        order=np.argsort(-X[:,1],kind='stable')
        wt=np.sqrt(n[order])
        rank=(wt.cumsum()-wt/2)/wt.sum()
        if len(rank)>1 and np.ptp(X[:,1])>.001:
            rank=(rank-rank[0])/np.ptp(rank)
            current[order]=np.rint(rank*(r.count-1))
    r.features=X
    r.ids=ids
    r.initial=current.copy()
    r.version='baseline'
    active=active_path(getattr(r,'kind','legacy'))
    if learn and active.is_file():
        version=active.read_text().strip()
        model=json.loads((ROOT/Path(version).name).read_text())
        current+=np.clip(X@model['weights'],-.25,.25)*(r.count-1)
        r.version=version
    table=np.zeros(int(r.regions.max())+1,'uint8')
    table[ids]=np.clip(np.rint(current),0,r.count-1)
    valid=np.zeros(len(table),bool)
    valid[ids]=True
    r.owners=np.where(valid[r.regions],table[r.regions],r.owners)
    r.predicted=r.owners.copy()
    return r

def approve(r):
    key=hashlib.sha256(r.rgb.tobytes()+str(r.rgb.shape).encode()).hexdigest()
    folder=ROOT/key
    folder.mkdir(parents=True,exist_ok=True)
    tag=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    tmp=folder/('.'+uuid4().hex)
    tmp.mkdir()
    Image.fromarray(r.rgb).save(tmp/'source.png')
    np.savez_compressed(tmp/'maps.npz',prediction=r.predicted,approved=r.owners,
                        regions=r.regions,ink=r.ink,depth=r.depth)
    b=np.bincount(r.regions[r.ink],weights=r.owners[r.ink])[r.ids]
    y=b/np.bincount(r.regions[r.ink])[r.ids]
    record=dict(count=r.count,version=r.version,kind=getattr(r,'kind','legacy'),features=r.features.tolist(),
                baseline=r.initial.tolist(),approved=y.tolist())
    (tmp/'lesson.json').write_text(json.dumps(record))
    tmp.rename(folder/tag)
    return folder/tag

def fit(rows):
    a=np.eye(7)*.03
    b=np.zeros(7)
    for row in rows:
        X=np.array(row['features'])
        target=(np.array(row['approved'])-row['baseline'])/(row['count']-1)
        a+=X.T@X/len(X)
        b+=X.T@target/len(X)
    return np.linalg.solve(a,b)

def train(kind="legacy"):
    rows=[]
    for folder in sorted(ROOT.glob('*')):
        paths=sorted(folder.glob('[0-9]*/lesson.json'),reverse=True)
        for path in paths:
            row=json.loads(path.read_text())
            if row.get('kind','legacy')==kind and row['count']>1:
                rows.append(row)
                break
    if len(rows)<3:
        return f'{len(rows)}/3 distinct photos approved. Add more photos with at least two panes.'
    scores=[]
    for i,row in enumerate(rows):
        w=fit(rows[:i]+rows[i+1:])
        top=row['count']-1
        base=np.array(row['baseline'])
        predicted=np.clip(np.rint(base+np.clip(np.array(row['features'])@w,-.25,.25)*top),0,top)
        scores.append([np.mean(abs((v-row['approved'])/top)) for v in (base,predicted)])
    before,after=np.mean(scores,axis=0)
    model=dict(weights=fit(rows).tolist(),photos=len(rows),baseline=before,held_out=after)
    name=datetime.now().strftime('model-%Y%m%d-%H%M%S-%f.json')
    (ROOT/name).write_text(json.dumps(model))
    if after<before:
        temp=active_path(kind).with_suffix('.tmp')
        temp.write_text(name)
        temp.replace(active_path(kind))
        status='New version available. Enable Use local model.'
    else:
        status='No improvement. Current settings retained.'
    return f'{len(rows)} photos · held-out relative position error {before:.1%} → {after:.1%}. '+status

def gallery(parent):
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QListWidget,QLabel,QHBoxLayout
    from PySide6.QtGui import QImage,QPixmap
    from PySide6.QtCore import Qt
    from .magician import colors
    paths=sorted(ROOT.glob('*/[0-9]*/lesson.json'),key=lambda p:p.parent.name,reverse=True)
    d=QDialog(parent)
    d.setWindowTitle('Local lessons')
    layout=QVBoxLayout(d)
    items=QListWidget()
    items.setMaximumHeight(112)
    layout.addWidget(items)
    row=QHBoxLayout()
    layout.addLayout(row)
    views=[]
    for title in ['Source','Predicted','Approved']:
        col=QVBoxLayout()
        row.addLayout(col)
        col.addWidget(QLabel(title))
        label=QLabel()
        label.setFixedSize(270,330)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(label)
        views.append(label)
    msg=QLabel('No saved lessons yet. Choose Approve && Teach after separating a photograph.')
    layout.addWidget(msg)
    def select(i):
        try:
            p=paths[i]
            meta=json.loads(p.read_text())
            with np.load(p.with_name('maps.npz'),allow_pickle=False) as data:
                ink=data['ink']
                before,after=data['prediction'],data['approved']
                with Image.open(p.with_name('source.png')) as src:
                    images=[src.copy()]
                for owners in [before,after]:
                    rgb=np.full((*ink.shape,3),255,'uint8')
                    rgb[ink]=colors(meta['count'])[owners[ink]]
                    images.append(Image.fromarray(rgb))
                for label,im in zip(views,images):
                    im.thumbnail((270,330))
                    label.setPixmap(QPixmap.fromImage(QImage(im.tobytes(),*im.size,im.width*3,QImage.Format.Format_RGB888).copy()))
                msg.setText(f"{meta['version']}   /   {meta['count']} panes   /   {np.mean(before[ink]!=after[ink]):.1%} of ink reassigned")
        except Exception as exc:
            msg.setText(str(exc))
    items.currentRowChanged.connect(select)
    items.addItems([p.parent.name for p in paths])
    if paths:
        items.setCurrentRow(0)
    d.exec()
