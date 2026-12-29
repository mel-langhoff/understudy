"""Color-guided correction for scraps missed by the automatic foreground mask.

Only the highlighted local corridor may change. No external model or CV library.
"""
import numpy as np
from PIL import Image,ImageDraw,ImageFilter

def smart_region(photo,mask,points,radius,keep,tolerance=28):
    if photo.size!=mask.size or not points:
        raise ValueError("Paint a short stroke over the area to correct.")
    if not 1<=radius<=120 or not 4<=tolerance<=90:
        raise ValueError("Invalid smart brush settings.")
    w,h=photo.size
    pts=[(max(0,min(w-1,round(x))),max(0,min(h-1,round(y)))) for x,y in points]
    band=max(4,round(radius*2.2))
    l=max(0,min(x for x,y in pts)-band);r=min(w,max(x for x,y in pts)+band+1)
    t=max(0,min(y for x,y in pts)-band);b=min(h,max(y for x,y in pts)+band+1)
    box=(l,t,r,b)
    pw,ph=r-l,b-t
    if pw*ph>2_000_000:
        raise ValueError("Use a shorter stroke for local correction.")
    p=[(x-l,y-t) for x,y in pts]
    corridor=Image.new("L",(pw,ph)); pen=ImageDraw.Draw(corridor)
    if len(p)>1:pen.line(p,fill=255,width=2*band+1,joint="curve")
    for x,y in p:pen.ellipse((x-band,y-band,x+band,y+band),fill=255)
    # Thin actual scribble is the color seed; wider corridor is search area.
    seed=Image.new("L",(pw,ph));d=ImageDraw.Draw(seed)
    if len(p)>1:d.line(p,fill=255,width=1)
    for x,y in p:d.point((x,y),fill=255)
    arr=np.asarray(photo.crop(box).convert("RGB"),dtype=np.float32)
    seeds=np.asarray(seed)>0
    samples=arr[seeds]
    if not len(samples):return mask.copy()
    samples=samples[np.linspace(0,len(samples)-1,min(40,len(samples))).astype(int)]
    dist=np.full((ph,pw),np.inf,dtype=np.float32)
    for color in samples:
        dist=np.minimum(dist,np.sqrt(np.mean((arr-color)**2,axis=2)))
    allowed=(np.asarray(corridor)>0)&(dist<=tolerance)
    # Grow only into connected, color-compatible pixels. Stop at abrupt
    # changes, including edges with almost identical grayscale luminance.
    region=seeds&allowed
    for i in range(min(320,band*2+8)):
        expanded=np.asarray(Image.fromarray(region.astype(np.uint8)*255).filter(ImageFilter.MaxFilter(3)))>0
        nxt=expanded&allowed
        if np.array_equal(nxt,region):break
        region=nxt
    out=mask.copy()
    out.paste(255 if keep else 0,box,Image.fromarray(region.astype(np.uint8)*255))
    return out
