"""Deterministic edits with explicit pixel protection; no automatic anatomical claim."""
from PIL import Image, ImageOps, ImageDraw
from .legacy.artistry import refinement, lettering
import numpy as np

def box_for(box,size):
    if not isinstance(box,(list,tuple)) or len(box)!=4:raise ValueError("Draw a rectangle first")
    if any(type(x) is not int for x in box):raise ValueError("Pixel rectangle must be integers")
    x,y,w,h=box
    if min(x,y)<0 or min(w,h)<1 or x+w>size[0] or y+h>size[1]:raise ValueError("Region outside base image")
    return x,y,w,h

def constrain(base,donor,edit_box=None,protect_box=None):
    """Exact RGB pixels outside editable region and inside protected region."""
    base=base.convert("RGB");donor=donor.convert("RGB")
    if abs((donor.width/donor.height)/(base.width/base.height)-1)>.05:
        raise ValueError("Donor aspect ratio differs; refusing forced alignment")
    if donor.size!=base.size:donor=donor.resize(base.size,Image.Resampling.LANCZOS)
    if edit_box is None and protect_box is None:return donor
    mask=Image.new("L",base.size,0 if edit_box else 255);d=ImageDraw.Draw(mask)
    if edit_box:
        x,y,w,h=box_for(edit_box,base.size);d.rectangle((x,y,x+w-1,y+h-1),fill=255)
    if protect_box:
        x,y,w,h=box_for(protect_box,base.size);d.rectangle((x,y,x+w-1,y+h-1),fill=0)
    return Image.composite(donor,base,mask)

def edit(base,threshold=128,thickness=0,smooth=0,edit_box=None,protect_box=None,word=None,font=None):
    if word:
        if edit_box is None:raise ValueError("Draw the exact sign area first")
        donor=lettering(base,box_for(edit_box,base.size),word,font)
    else:donor=refinement(base,threshold,thickness,smooth)
    return constrain(base,donor,edit_box,protect_box)

def compose(source,raw,maps,out,weights=None):
    """Reuse 3.1.1 consensus algorithm; only semantic-compatible maps are inputs."""
    from .fusion311 import combine
    allowed={"traditional","dexined","id-contour","id-sketch","id-anime","pidinet","depth","birefnet"}
    actual={}
    for k,im in maps.items():
        if k not in allowed:raise ValueError("Unqualified map for consensus: "+k)
        if im.size!=source.size:raise ValueError("Unaligned specialist map: "+k)
        actual[k]=im
    if not any(k not in ("depth","birefnet") for k in actual):
        raise ValueError("Choose a structural drawing specialist for fusion")
    if abs((raw.width/raw.height)/(source.width/source.height)-1)>.025:
        raise ValueError("Generated image aspect ratio differs; fusion skipped")
    actual["flux"]=raw
    out.mkdir(parents=True,exist_ok=False)
    return [out/name for name in combine(source,actual,weights or {},out)]
