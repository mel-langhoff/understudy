"""Alternative assignments from one inference pass; never alter source ink."""
from copy import copy
import numpy as np
import cv2
from . import tutor

NAMES=('Coherent contours','Object-aware','Original depth layout')
KEYS=('contours','objects','legacy')
PRESETS={
    'Portrait':dict(detail=13,smoothing=35,noise=20,preserve=95,balance=False),
    'Animals':dict(detail=7,smoothing=25,noise=10,preserve=100,balance=False),
    'Landscape':dict(detail=13,smoothing=20,noise=10,preserve=90,balance=True),
    'Architecture':dict(detail=13,smoothing=20,noise=30,preserve=95,balance=True),
}

def group_ink(r,kind):
    """Connect ink components over small gaps. Object mode joins adjacent
    original regions only across similar depth and keeps semantic boundaries.
    """
    ink=r.ink
    if kind=='contours':
        radius=max(1,round(max(ink.shape)/900))
        k=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(radius*2+1,radius*2+1))
        expanded=cv2.morphologyEx(ink.astype('uint8'),cv2.MORPH_CLOSE,k)
        _,groups=cv2.connectedComponents(expanded|ink.astype('uint8'),8)
        return groups.astype('int32')
    # Start with whole original regions. Join bordering ink where there is
    # no large jump in predicted depth. Union-find avoids per-region raster scans.
    g=r.regions
    ids,inv,counts=np.unique(g[ink],return_inverse=True,return_counts=True)
    means=np.bincount(inv,weights=r.depth[ink])/counts
    parent=np.arange(len(ids))
    lo=np.zeros(int(g.max())+1,'int32')
    lo[ids]=np.arange(len(ids))
    pairs=[]
    for a,b,ma,mb in zip(
       [g[:,:-1],g[:-1,:],g[:-1,:-1],g[:-1,1:]],
       [g[:,1:],g[1:,:],g[1:,1:],g[1:,:-1]],
       [ink[:,:-1],ink[:-1,:],ink[:-1,:-1],ink[:-1,1:]],
       [ink[:,1:],ink[1:,:],ink[1:,1:],ink[1:,:-1]]):
        valid=ma&mb&(a!=b)
        if valid.any():
            pairs.append(np.sort(np.column_stack((lo[a[valid]],lo[b[valid]])),axis=1))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    if pairs:
        pairs=np.unique(np.concatenate(pairs),axis=0)
        pairs=sorted(pairs,key=lambda ab:abs(means[ab[0]]-means[ab[1]]))
        low=means.copy()
        high=means.copy()
        for a,b in pairs:
            x,y=find(a),find(b)
            if x==y:
                continue
            # Bound the depth span of the merged group to avoid chaining.
            bottom=min(low[x],low[y])
            top=max(high[x],high[y])
            if top-bottom<=.18:
                parent[y]=x
                low[x],high[x]=bottom,top
    mapping=np.zeros(int(g.max())+1,'int32')
    mapping[ids]=np.array([find(i)+1 for i in range(len(ids))])
    return mapping[g]

def candidate(r,kind,balance,learn):
    new=copy(r)
    new.regions=r.regions.copy() if kind=='legacy' else group_ink(r,kind)
    new.kind=kind
    new.owners=r.owners.copy()
    if kind!='legacy':
        # Robust region means assign a single plane to each group. Smoothed
        # depth affects the group position without introducing new bands.
        new.depth=cv2.GaussianBlur(r.depth,(0,0),max(1.,max(r.ink.shape)/350))
        ids,inv,counts=np.unique(new.regions[new.ink],return_inverse=True,return_counts=True)
        means=np.bincount(inv,weights=new.depth[new.ink])/counts
        top,bottom=np.percentile(r.depth[r.ink],[99,1])
        idx=np.clip(np.rint((top-means)/max(top-bottom,1e-6)*(new.count-1)),0,new.count-1)
        if top-bottom<1e-4:
            idx[:]=(new.count-1)//2
        table=np.zeros(int(new.regions.max())+1,'uint8')
        table[ids]=idx
        new.owners=table[new.regions]
    return tutor.prepare(new,balance,learn)

def alternatives(r,balance,learn):
    return [candidate(r,kind,balance if kind=='legacy' else False,learn) for kind in KEYS]

def inspect(r):
    count=np.bincount(r.owners[r.ink],minlength=r.count)
    links=cuts=0
    for a,b,ma,mb in ((r.owners[:,:-1],r.owners[:,1:],r.ink[:,:-1],r.ink[:,1:]),
                      (r.owners[:-1,:],r.owners[1:,:],r.ink[:-1,:],r.ink[1:,:])):
        both=ma&mb
        links+=int(both.sum())
        cuts+=int((both & (a!=b)).sum())
    limit=max(1,round(r.ink.sum()*.005))
    return dict(active=int(np.count_nonzero(count)),empty=int(np.count_nonzero(count==0)),
                sparse=int(np.count_nonzero((count>0)&(count<limit))),
                cuts=cuts,cut_rate=cuts/max(1,links),largest=float(count.max()/max(1,count.sum())),
                coverage=float(r.ink.mean()))

def report(r):
    m=inspect(r)
    return (f"{m['active']}/{r.count} active · {m['empty']} empty · {m['sparse']} sparse\n"
        f"{m['cuts']:,} split ink edges ({m['cut_rate']:.2%}) · largest pane {m['largest']:.0%}\n"
        f"Ink coverage {m['coverage']:.1%} · unchanged across arrangements")

def compare_dialog(parent):
    """Show current alternatives side by side, with comparable diagnostics."""
    from PySide6.QtWidgets import QDialog,QHBoxLayout,QVBoxLayout,QLabel,QPushButton
    from PySide6.QtGui import QPixmap,QImage
    from PySide6.QtCore import Qt
    from PIL import Image
    from .magician import colors
    d=QDialog(parent)
    d.resize(1200,650)
    d.setWindowTitle('Compare arrangements')
    layout=QHBoxLayout(d)
    for index,r in enumerate(parent.candidates):
        column=QVBoxLayout()
        layout.addLayout(column)
        column.addWidget(QLabel((*NAMES,'The Artist')[index]))
        rgb=np.full_like(r.rgb,255)
        rgb[r.ink]=colors(r.count)[r.owners[r.ink]]
        im=Image.fromarray(rgb)
        im.thumbnail((260 if len(parent.candidates)>3 else 310,430))
        label=QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pix=QPixmap.fromImage(QImage(im.tobytes(),*im.size,im.width*3,QImage.Format.Format_RGB888).copy())
        label.setPixmap(pix)
        column.addWidget(label,1)
        stats=QLabel(report(r))
        stats.setWordWrap(True)
        column.addWidget(stats)
        button=QPushButton('Use this arrangement')
        def choose(_,i=index):
            parent.arrangement.setCurrentIndex(i)
            d.accept()
        button.clicked.connect(choose)
        column.addWidget(button)
    d.exec()
