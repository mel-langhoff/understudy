"""CPU contour cleanup. Input to refine() is a print-scale black-on-white proof."""
from PIL import Image, ImageFilter
import numpy as np

def islands(ink,limit):
    """Remove short compact 8-connected black islands. Keep long fine strokes."""
    h,w=ink.shape
    changes=np.diff(np.pad(ink.view(np.int8),((0,0),(1,1))),axis=1)
    rows,left=np.nonzero(changes==1)
    if len(rows)>160000:return ink
    right=np.nonzero(changes==-1)[1]
    parent=list(range(len(rows)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    starts=np.searchsorted(rows,np.arange(h+1))
    for y in range(1,h):
        j=starts[y-1]
        for i in range(starts[y],starts[y+1]):
            while j<starts[y] and right[j]<left[i]:j+=1
            k=j
            while k<starts[y] and left[k]<=right[i]:
                parent[find(k)]=find(i);k+=1
    root=np.array([find(i) for i in range(len(parent))],dtype=int)
    if not len(root):return ink
    area=np.bincount(root,weights=right-left)
    lines=np.bincount(root)
    widths=np.zeros(len(area),int)
    np.maximum.at(widths,root,right-left)
    small=(area<=limit)&(lines<=limit**.5*2)&(widths<=limit**.5*2)
    clean=ink.copy()
    for i in np.flatnonzero(small[root]):
        clean[rows[i],left[i]:right[i]]=False
    return clean

def refine(proof,light=False):
    g=proof.convert('L')
    scale=max(.65,min(1.6,max(g.size)/2048))
    ink=islands(np.asarray(g)<128,round((18 if light else 65)*scale**2))
    src=Image.fromarray(np.where(ink,0,255).astype('uint8'))
    # Narrow closing only near faint lines. Avoid filling holes inside dark regions.
    if light:scale*=.62
    radius=2*round(2*scale)+1
    closed=src.filter(ImageFilter.MinFilter(radius)).filter(ImageFilter.MaxFilter(radius))
    def blur(pic,r):
        return np.asarray(pic.filter(ImageFilter.GaussianBlur(r*scale)),np.float32)
    density=blur(src,10)
    weight=np.clip((density-124)/65,0,1)
    near=blur(src,1.45)
    joined=near+weight*.78*(blur(closed,1.45)-near)
    # Wider smoothing at large shadow boundaries, lighter on isolated cuts.
    broad=blur(src,4.3)
    blend=np.clip((110-np.abs(density-128))/62,0,1)*.78
    tone=joined+(broad-joined)*blend
    tone=np.where((near>212)&(density<118),np.maximum(tone,155),tone)
    return Image.fromarray(np.where(tone<128,0,255).astype('uint8')).convert('RGB')

def finish(im,threshold=128,light=False):
    from .quality13 import finish as cut
    return refine(cut(im,threshold),light)
