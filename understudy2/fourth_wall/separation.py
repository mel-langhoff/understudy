"""Assign a single, registered ink mask to near-to-far panes."""
from dataclasses import dataclass

import numpy as np
import cv2
from PIL import Image
from . import vision
from .model import Pane,artwork
from .edit import as_art

@dataclass
class Map:
    rgb: np.ndarray
    depth: np.ndarray
    regions: np.ndarray
    owners: np.ndarray
    ink: np.ndarray
    count: int
    objects: int

    def panes(self,compact=False):
        out=[]
        for i in range(self.count):
            p=Pane(f'Depth {i+1:02}' + (' · near' if i==0 else ' · far' if i==self.count-1 else ''))
            pixels=self.ink & (self.owners==i)
            if pixels.any():
                p.source=as_art(Image.fromarray(pixels.astype('uint8')*255))
            else:
                p.name+=' · empty'
                if compact:
                    continue
            out.append(p)
        return out


def clean(mask,minimum):
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype('uint8'),8)
    keep=stats[:,4]>=minimum
    keep[0]=False
    return keep[labels]


def linework(rgb,detail):
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    gray=cv2.bilateralFilter(gray,9,38,6)
    contrast=cv2.createCLAHE(clipLimit=3,tileGridSize=(12,12)).apply(gray)
    shadow=np.clip((145.-cv2.GaussianBlur(gray,(0,0),12))/85,0,1)
    base=gray
    gray=np.uint8(gray*(1-shadow)+contrast*shadow)
    blur=cv2.GaussianBlur(gray,(0,0),7)
    local=cv2.subtract(blur,gray)
    edge=cv2.Canny(gray,35+detail,85+detail*2)>0
    ink=clean((local>detail+2)|(base<24)|(edge & (local>3)),9)
    return cv2.morphologyEx(ink.astype('uint8'),cv2.MORPH_CLOSE,np.ones((2,2),'uint8'))>0


def masks(rgb,d,report):
    segment=vision.Segmenter(rgb)
    dd=cv2.resize(d,(256,256))
    # Sample the whole frame and also target areas with many contour pixels.
    edge=cv2.Canny(cv2.resize(rgb,(256,256)),50,110)
    points=[]
    for y in range(0,256,24):
        for x in range(0,256,24):
            if np.count_nonzero(edge[y:y+24,x:x+24])>=9:
                points.append((x+12,y+12))
    if not points:
        points=[(128,128)]
    found=[]
    for j,(x,y) in enumerate(points):
        report(30+int(50*j/len(points)),f'SAM 2.1 · region {j+1} of {len(points)}')
        logits,scores=segment.ask([((x+.5)/256,(y+.5)/256)])
        for m,score in zip(logits[0],scores[0]):
            if score<.015 or m[y,x]<=0:
                continue
            pix=m>0
            area=int(pix.sum())
            if not 200<area<38500:
                continue
            stable=(m>1).sum()/max((m>-1).sum(),1)
            if stable<.62:
                continue
            spread=np.ptp(np.percentile(dd[pix],[10,90]))
            if spread>.36:
                continue
            if score<.27 and (area>5000 or stable<.81):
                continue
            pix=cv2.morphologyEx(pix.astype('uint8'),cv2.MORPH_CLOSE,np.ones((4,4),'uint8'))>0
            found.append((float(score)+.45*stable-.45*spread,area,pix))
    accepted=[]
    for quality,area,pix in sorted(found,key=lambda row:-row[0]):
        if any(np.count_nonzero(pix & other)/np.count_nonzero(pix | other)>.65 for _,other in accepted):
            continue
        accepted.append((area,pix))
        if len(accepted)>=40:
            break
    labels=np.zeros((256,256),'uint8')
    for idx,(_,pix) in enumerate(sorted(accepted,key=lambda row:-row[0]),1):
        # Expand slightly to capture the object outline on either side of the edge.
        expanded=cv2.dilate(pix.astype('uint8'),np.ones((5,5),'uint8'))>0
        labels[expanded]=idx
    return cv2.resize(labels,(rgb.shape[1],rgb.shape[0]),interpolation=cv2.INTER_NEAREST)


def partition(rgb,d,labels,ink,count):
    if not ink.any():
        raise ValueError('No usable linework. Try Fine detail or keep the background.')
    # Treat whole SAM masks as groups. Fill uncovered areas from smooth depth.
    z=cv2.GaussianBlur(d,(0,0),3)
    for i in np.unique(labels):
        if i:
            region=labels==i
            z[region]=np.median(d[region])
    lo,hi=np.percentile(z[ink],[1,99])
    owners=np.floor((hi-z)/max(hi-lo,1e-6)*count).clip(0,count-1).astype('uint8')
    # Uncovered regions get connected depth patches for manual reassignment.
    groups=labels.astype('int32')
    offset=int(groups.max())
    for i in range(count):
        n,parts=cv2.connectedComponents(((owners==i)&(labels==0)).astype('uint8'))
        valid=parts>0
        groups[valid]=parts[valid]+offset
        offset+=n-1
    return Map(rgb,d,groups,owners,ink,count,len(np.unique(labels[labels>0])))


def process(path,count,mode='Objects + depth',detail=13,cut=0,report=lambda *a:None,flux=None,reverse=False,refinement=None,remove_background=False):
    if not 1<=count<=24:
        raise ValueError('Choose 1–24 panes')
    report(3,'Preparing original photograph')
    src=artwork(path)
    src.thumbnail((1400,1400))
    if min(src.size)<40:
        raise ValueError('Choose a larger photograph.')
    rgb=np.asarray(Image.alpha_composite(Image.new('RGBA',src.size,'white'),src).convert('RGB'))
    allowed=np.asarray(src.getchannel('A'))>64
    line_rgb=rgb
    line_src=src
    if remove_background:
        from .background import isolate
        report(5,'U²-Net · removing background')
        line_rgb,allowed=isolate(src,rgb)
        line_src=Image.fromarray(line_rgb).convert('RGBA')
    report(10,'Depth Anything V2 · estimating distances')
    d=vision.depth(rgb)
    if reverse:
        d=1-d
    report(25,'SAM 2.1 · reading image' if mode=='Objects + depth' else 'Preparing depth bands')
    labels=masks(rgb,d,report) if mode=='Objects + depth' else np.zeros(d.shape,'uint8')
    report(82,'Extracting one aligned stencil')
    if flux:
        stencil=flux(line_src,report)
        ink=np.asarray(stencil.convert('L').resize(src.size))<144
    else:
        ink=linework(line_rgb,detail)
    ink &= allowed
    if cut:
        ink &= cv2.dilate((d>=cut/100).astype('uint8'),np.ones((7,7),'uint8'))>0
    original=ink.copy()
    if refinement is not None:
        from .refinement import refine
        report(90,'Refining contours and preserving thin lines')
        ink=refine(ink,**refinement)
        ink &= allowed
        if cut:
            ink &= cv2.dilate((d>=cut/100).astype('uint8'),np.ones((7,7),'uint8'))>0
    report(96,'Assigning ink to panes')
    result=partition(rgb,d,labels,ink,count)
    result.original_ink=original
    return result

def matched_stencil(path,source):
    stencil=artwork(path)
    if abs((stencil.width/stencil.height)/(source.width/source.height)-1)>.02:
        raise ValueError('Choose a stencil with the same aspect ratio and framing as your photo.')
    return Image.alpha_composite(Image.new('RGBA',stencil.size,'white'),stencil).convert('RGB')
