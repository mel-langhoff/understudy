"""Conservative raw-only binary proofs. No invented strokes, no model calls."""
import numpy as np
from PIL import Image,ImageFilter
from . import engine

def box_pixels(box,size):
    if box is None:return 0,0,*size
    if len(box)!=4 or any(type(x)!=int for x in box):raise ValueError("Expected integer region coordinates.")
    x,y,X,Y=box;w,h=size
    if not (0<=x<X<=1000 and 0<=y<Y<=1000):raise ValueError("Region must be inside 0–1000.")
    return x*w//1000,y*h//1000,(X*w+999)//1000,(Y*h+999)//1000

def render(raw,threshold,mode="Original",box=None):
    p=engine.proof(raw,threshold);base=np.asarray(p.convert("L"))==0
    if mode=="Original":return p,{"added":0,"removed":0}
    if mode not in ("Bold","Balanced","Detailed"):raise ValueError("Invalid proof recipe.")
    a=np.asarray(raw.convert("L"),dtype=np.int16);h,w=a.shape
    x,y,X,Y=box_pixels(box,raw.size)
    mask=np.zeros((h,w),bool);mask[y:Y,x:X]=True
    if mode=="Bold":
        candidate=np.asarray(engine.proof(raw,min(254,threshold+18)).convert("L"))==0
        add=candidate&~base&mask
    else:
        # Recover actual dark raw pixels that the median filter suppressed.
        # Detailed also accepts faint ridges if locally darker than surroundings.
        near=np.asarray(Image.fromarray((base*255).astype("uint8")).filter(ImageFilter.MaxFilter(5)))>0
        blur=np.asarray(raw.convert("L").filter(ImageFilter.GaussianBlur(2)),dtype=np.int16)
        contrast=blur-a
        cap=min(235,threshold+(42 if mode=="Detailed" else 0))
        add=(a<cap)&(contrast>= (15 if mode=="Detailed" else 9))&near&~base&mask
        # Deterministic budget proportional to selected area; strongest contrast first.
        budget=int(min(w*h*.025,(X-x)*(Y-y)*.10))
        ids=np.flatnonzero(add)
        if len(ids)>budget:
            order=ids[np.argsort(-contrast.ravel()[ids],kind="stable")[:budget]]
            add=np.zeros_like(base);add.ravel()[order]=True
    out=base|add
    return Image.fromarray(np.where(out,0,255).astype("uint8")).convert("RGB"),{"added":int(add.sum()),"removed":0,"region":box,"mode":mode}

def metrics(proof,material="glass",width_mm=80):
    a=np.asarray(proof.convert("L"))==0
    if not 5<=width_mm<=1000:raise ValueError("Printed width must be 5–1000 mm.")
    # Isolated one-pixel marks are a warning, not material-specific tolerances.
    padded=np.pad(a,1)
    neighbors=sum(padded[1+dy:1+dy+a.shape[0],1+dx:1+dx+a.shape[1]].astype(np.uint8)
        for dx,dy in ((-1,-1),(0,-1),(1,-1),(-1,0),(1,0),(-1,1),(0,1),(1,1)))
    return {"material":material,"print_width_mm":width_mm,"pixel_pitch_mm":width_mm/a.shape[1],
            "ink_fraction":float(a.mean()),"isolated_black_pixels":int((a&(neighbors==0)).sum()),
            "note":"Pixel-scale indicators only. Check against your real engraving tool and material; no fabricated material tolerance."}
