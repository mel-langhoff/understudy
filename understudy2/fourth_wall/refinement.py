"""Conservative, resolution-aware cleanup of the complete stencil."""
from copy import copy
import numpy as np
import cv2
from PIL import Image
from .edit import as_art

def refine(mask, smoothing=35, noise=20, preserve=90, weight=0):
    """Boolean ink in/out. Controls are percentages, weight is -100..100.

    All distances scale with the long edge of the raster. Fine detail protection
    retains thin strokes near the original boundaries, excluding rejected specks.
    """
    ink=np.asarray(mask,dtype=bool)
    if ink.ndim!=2 or not ink.size:
        raise ValueError('Expected a two-dimensional ink mask.')
    if not all(0<=v<=100 for v in (smoothing,noise,preserve)) or not -100<=weight<=100:
        raise ValueError('Invalid refinement settings.')
    if not (smoothing or noise or weight) or not ink.any():
        return ink.copy()
    unit=max(0.5,max(ink.shape)/1400)
    src=ink.astype('uint8')
    if noise:
        n,labels,stats,_=cv2.connectedComponentsWithStats(src,8)
        # Protect elongated marks such as whiskers and narrow crown ornamentation.
        min_area=max(1,round((noise/100)*40*unit*unit))
        span=np.maximum(stats[:,cv2.CC_STAT_WIDTH],stats[:,cv2.CC_STAT_HEIGHT])
        keep=(stats[:,cv2.CC_STAT_AREA]>=min_area) | (span>=max(2,round(7*unit)))
        keep[0]=False
        src=keep[labels].astype('uint8')
    out=src
    if smoothing and src.any():
        sigma=max(.15,2.5*unit*smoothing/100)
        soft=cv2.GaussianBlur(src.astype('float32'),(0,0),sigma,borderType=cv2.BORDER_REPLICATE)
        out=(soft>=.5).astype('uint8')
        if preserve:
            dist=cv2.distanceTransform(src,cv2.DIST_L2,5)
            # Thin structures must not disappear from a strong smoothing pass.
            thick=cv2.dilate(dist,np.ones((3,3),'uint8'))
            protected=(src!=0)&(thick<=max(1.,2.5*unit*preserve/100))
            out[protected]=1
    if weight:
        radius=max(0,round(abs(weight)/100*3*unit))
        if radius:
            kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,2*radius+1))
            out=(cv2.dilate if weight>0 else cv2.erode)(out,kernel)
    return out.astype(bool)

def stack_masks(scene):
    dpi=min(300,2400/max(scene.width,scene.height))
    masks=[(i,np.asarray(p.render(scene.width,scene.height,dpi))>=128)
           for i,p in enumerate(scene.panes) if p.visible and p.source is not None]
    if not masks:
        raise ValueError('Show at least one pane containing artwork.')
    return masks

def combine(masks):
    return np.logical_or.reduce([m for _,m in masks])

def redistribute(masks,target):
    """Original pixels retain memberships (including intentional overlaps).
    New pixels go to the nearest original ink, ties resolved front first.
    """
    original=combine(masks)
    if not target.any():
        raise ValueError('Cleanup would remove all ink. Reduce the settings.')
    added=target & ~original
    owner=np.full(original.shape,-1,dtype='int16')
    if added.any():
        for i,m in reversed(masks):
            owner[m]=i
        _,labels=cv2.distanceTransformWithLabels((~original).astype('uint8'),
            cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
        table=np.full(int(labels.max())+1,-1,dtype='int16')
        table[labels[original]]=owner[original]
        owner[added]=table[labels[added]]
    return [(i,(m & target)|(added & (owner==i))) for i,m in masks]

def updated(scene,masks,target):
    result=copy(scene)
    result.panes=[copy(p) for p in scene.panes]
    for i,m in redistribute(masks,target):
        p=result.panes[i]
        p.source=as_art(Image.fromarray(m.astype('uint8')*255))
        p.x=p.y=p.angle=0
        p.scale=1
        p.mirror=p.invert=False
        p.threshold=160
    return result
