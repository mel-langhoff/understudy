"""Stencil-first artistic depth. Never synthesize, erase or duplicate source ink."""
import numpy as np
from PIL import Image, ImageFilter, ImageOps, ImageDraw

CINEMATIC="Cinematic stencil"
OBJECTS="Stencil objects (SAM + depth)"
LOOKS={"Sapphire":"#67dcff","Champagne":"#ffd28a","Trap Barbie":"#ff62c6","Emerald":"#57e7ad"}
def opening(ink,r):
    im=Image.fromarray(ink.astype(np.uint8)*255)
    im=ImageOps.expand(im,border=r,fill=0)
    im=im.filter(ImageFilter.MinFilter(2*r+1)).filter(ImageFilter.MaxFilter(2*r+1))
    return (np.asarray(im)[r:-r,r:-r]>0)&ink

def separate(cls,image,count,mode,threshold,photo,report):
    from .stencil_layers import gray,components,infer_photo,UNASSIGNED
    if not 2<=count<=8 or not 1<=threshold<=255:raise ValueError("Invalid layer count or threshold.")
    ink=np.asarray(gray(image))<threshold
    if not ink.any():raise ValueError("No dark marks. Adjust threshold or invert input.")
    h,w=ink.shape
    if mode==OBJECTS:
        report(5,"Finding objects in the stencil…")
        try:depth,labels=infer_photo(image,ink.shape,True,report)
        except FileNotFoundError as e:raise ValueError("Existing local models unavailable. Choose Cinematic stencil; no download needed.") from e
        if labels is None or not np.any(labels[ink]>0):raise ValueError("No stencil objects detected. Choose Cinematic stencil.")
        if not np.isfinite(depth).all():raise ValueError("Depth estimate was invalid. Choose Cinematic stencil.")
        groups=np.where(labels>0,labels,components(ink)+int(labels.max())).astype(np.int32)
        groups[~ink]=0
        ids=groups[ink];sizes=np.bincount(ids);sums=np.bincount(ids,weights=(1-depth)[ink],minlength=len(sizes))
        active=np.flatnonzero(sizes);means=sums[active]/sizes[active]
        order=active[np.argsort(means,kind="stable")]
        lookup=np.zeros(len(sizes),np.uint8)
        lookup[order]=np.minimum(count-1,np.arange(len(order))*count//len(order))
        owners=lookup[groups]
        names=[f"Object plane {i+1}" for i in range(count)]
    elif mode==CINEMATIC:
        report(10,"Separating fine lines, supporting shapes and silhouettes…")
        scale=min(h,w)
        small=opening(ink,max(1,min(5,round(scale*.0025))))
        broad=opening(ink,max(2,min(24,round(scale*.009))))
        roles=np.where(broad,2,np.where(small,1,0)).astype(np.uint8)
        # Keep small disconnected marks intact rather than shredding them into layers.
        islands=components(ink);ids=islands[ink];sizes=np.bincount(ids)
        votes=np.bincount(ids*3+roles[ink],minlength=len(sizes)*3).reshape(-1,3)
        majority=votes.argmax(axis=1);tiny=sizes<=max(12,round(ink.sum()*.0005));tiny[0]=False
        m=ink&tiny[islands];roles[m]=majority[islands[m]]
        groups=np.zeros(ink.shape,np.int32);owners=np.full(ink.shape,UNASSIGNED,np.uint8)
        names=["Fine foreground","Supporting structure","Deep silhouettes"] if count==3 else [f"Artistic plane {i+1} — "+("Front" if i==0 else "Back" if i==count-1 else "Middle") for i in range(count)]
        offset=0
        for role in range(3):
            report(35+role*18,f"Arranging {['fine details','supporting shapes','bold fills'][role]}…")
            mask=ink&(roles==role);regions=components(mask)
            if not mask.any():continue
            yy=np.nonzero(mask)[0];rids=regions[mask];size=np.bincount(rids);sums=np.bincount(rids,weights=yy,minlength=len(size));active=np.flatnonzero(size)
            ordered=active[np.argsort(-sums[active]/size[active],kind="stable")]
            # Split only entire connected shapes, keeping line/fill ordering.
            lookup=np.zeros(len(size),np.uint8)
            phase=(np.arange(len(ordered))+.5)/len(ordered)
            lookup[ordered]=np.minimum(count-1,np.floor((role+phase)*count/3)).astype(np.uint8)
            owners[mask]=lookup[rids];groups[mask]=rids+offset;offset+=int(regions.max())
        # Uniform line-art often has several distinct connected shapes but no
        # broad shadows. Distribute entire shapes by vertical centroid rather
        # than leaving all linework on one pane.
        if len(np.unique(owners[ink]))==1 and offset>1:
            ids=groups[ink];sizes=np.bincount(ids);ys=np.nonzero(ink)[0]
            sums=np.bincount(ids,weights=ys,minlength=len(sizes));active=np.flatnonzero(sizes)
            order=active[np.argsort(-sums[active]/sizes[active],kind="stable")]
            lookup=np.zeros(len(sizes),np.uint8)
            lookup[order]=np.rint(np.linspace(0,count-1,len(order))).astype(np.uint8)
            owners[ink]=lookup[ids];names=[f"Shape plane {i+1}" for i in range(count)]
        # If an almost uniform drawing cannot support all requested planes, leave
        # them empty rather than invent details or slice a solid shape into strips.
    else:raise ValueError("Unknown cinematic mode.")
    owners[~ink]=UNASSIGNED
    if np.any(owners[ink]==UNASSIGNED):raise RuntimeError("Internal error: missing original ink.")
    report(100,"Composition ready. All source marks preserved.")
    return cls(ink,owners,groups,names,mode,threshold,photo)

def storyboard(plan):
    # Each card uses the same full canvas, preserving spatial registration.
    cellw,cellh=360,360; cols=2; rows=(len(plan.names)+2)//2
    result=Image.new("RGB",(cols*cellw,rows*cellh),"#161f2b");d=ImageDraw.Draw(result)
    cards=[("Combined proof",plan.image())]+[(name,plan.image(i)) for i,name in enumerate(plan.names)]
    for j,(name,im) in enumerate(cards):
        x=(j%cols)*cellw;y=(j//cols)*cellh
        d.rounded_rectangle((x+8,y+8,x+cellw-8,y+cellh-8),radius=10,fill="#26384a")
        d.text((x+20,y+19),name[:42].encode("ascii","replace").decode(),fill="#ffffff")
        art=ImageOps.contain(im,(cellw-36,cellh-60),Image.Resampling.NEAREST).convert("RGB")
        result.paste(art,(x+(cellw-art.width)//2,y+40+(cellh-55-art.height)//2))
    return result
