"""Stencil-first layer ownership. Every source ink pixel has at most one pane."""
import io, json, os, tempfile, zipfile, zlib
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageFilter, ImageDraw

UNASSIGNED=255
from .cinematic_layers import CINEMATIC, OBJECTS
MODES=("Artistic depth","Spatial guide","Ink objects","Photo depth","Photo objects + depth",CINEMATIC,OBJECTS)
COLORS=np.array([[219,77,116],[31,147,172],[184,116,38],[104,89,190],[48,148,86],[195,80,35],[54,103,176],[139,49,120]],dtype=np.uint8)

def gray(image):
    im=ImageOps.exif_transpose(image).convert("RGBA")
    bg=Image.new("RGBA",im.size,"white"); bg.alpha_composite(im)
    return bg.convert("L")

def components(ink):
    try:
        from scipy.ndimage import label
    except ImportError:
        # Run-length union-find, no dependency on scipy or OpenCV.
        h,w=ink.shape; links=[0]; runs=[]; prev=[]
        def root(i):
            while links[i]!=i:
                links[i]=links[links[i]]; i=links[i]
            return i
        for y,row in enumerate(ink):
            edges=np.flatnonzero(np.diff(np.r_[False,row,False]))
            cur=[]; j=0
            for a,b in zip(edges[::2],edges[1::2]):
                i=len(links);links.append(i)
                while j<len(prev) and prev[j][1]<a:j+=1
                k=j
                while k<len(prev) and prev[k][0]<=b:
                    links[root(i)]=root(prev[k][2]);k+=1
                cur.append((a,b,i));runs.append((y,a,b,i))
            prev=cur
        out=np.zeros(ink.shape,np.int32); ids={}
        for y,a,b,i in runs:
            r=root(i);out[y,a:b]=ids.setdefault(r,len(ids)+1)
        return out
    return label(ink,structure=np.ones((3,3),int))[0].astype(np.int32)

def bins(score,ink,count):
    vals=score[ink]
    if not len(vals):raise ValueError("No dark marks at this threshold.")
    lo,hi=float(vals.min()),float(vals.max())
    if hi-lo<1e-8:return np.full(ink.shape,count//2,np.uint8)
    return np.clip(np.floor((score-lo)/(hi-lo)*count),0,count-1).astype(np.uint8)

def region_average(score,groups,ink):
    labels=groups[ink]; weights=score[ink]
    sums=np.bincount(labels,weights=weights)
    sizes=np.bincount(labels)
    return (sums/np.maximum(sizes,1))[groups]

def artistic(ink):
    # Thin marks near the viewer; broad dark masses farther behind.
    thick=np.zeros(ink.shape,np.float32); current=ink.copy()
    for _ in range(12):
        if not current.any():break
        thick+=current
        p=np.pad(current,1)
        current=np.logical_and.reduce([p[i:i+ink.shape[0],j:j+ink.shape[1]] for i in range(3) for j in range(3)])
    density=np.asarray(Image.fromarray(ink.astype(np.uint8)*255).filter(ImageFilter.BoxBlur(max(2,round(min(ink.shape)*.015)))),dtype=np.float32)/255
    return thick+4*density

def infer_photo(photo,shape,objects,report):
    try:
        from . import vision
    except ImportError as exc:raise FileNotFoundError("Existing local depth dependencies unavailable; choose Cinematic stencil.") from exc
    ph=photo.convert("RGB"); ph.thumbnail((1024,1024))
    rgb=np.asarray(ph)
    report(10,"Estimating relative photo depth…")
    d=vision.depth(rgb)
    def resize(arr,typ,resample):
        return np.asarray(Image.fromarray(arr.astype(typ)).resize((shape[1],shape[0]),resample))
    depth=resize(d,np.float32,Image.Resampling.BILINEAR)
    if objects:
        from .separation import masks
        groups=resize(masks(rgb,d,report),np.int32,Image.Resampling.NEAREST)
    else:groups=None
    return depth,groups

class Plan:
    def __init__(self,ink,owners,groups,names,mode,threshold=160,photo=None):
        self.ink=np.array(ink,dtype=bool,copy=True)
        self.owners=np.array(owners,dtype=np.uint8,copy=True)
        self.groups=np.array(groups,dtype=np.int32,copy=True)
        self.names=list(names);self.mode=mode;self.threshold=threshold
        self.photo=photo.copy() if photo is not None else None
        self.past=[];self.future=[];self.validate()
    @classmethod
    def separate(cls,image,count=3,mode=MODES[0],threshold=160,photo=None,report=lambda *a:None):
        if mode in (CINEMATIC,OBJECTS):
            from .cinematic_layers import separate
            return separate(cls,image,count,mode,threshold,photo,report)
        if not 2<=count<=8 or mode not in MODES or not 1<=threshold<=255:raise ValueError("Invalid separation settings.")
        ink=np.asarray(gray(image))<threshold
        if not ink.any():raise ValueError("No ink. Adjust threshold.")
        report(5,"Finding connected ink regions…")
        groups=components(ink)
        h,w=ink.shape
        yy=np.broadcast_to(np.linspace(1,0,h,dtype=np.float32)[:,None],ink.shape)
        if mode==MODES[0]:score=artistic(ink)
        elif mode==MODES[1]:score=yy
        elif mode==MODES[2]:score=region_average(yy,groups,ink)
        else:
            if photo is None:raise ValueError("Choose an aligned original photograph first.")
            if abs(photo.width/photo.height-w/h)/(w/h)>.02:raise ValueError("Reference and stencil aspect ratios differ. Align/crop the reference first.")
            try:depth,labels=infer_photo(photo,ink.shape,mode==MODES[4],report)
            except FileNotFoundError as exc:raise FileNotFoundError(f"Existing model missing or checksum mismatch. No download attempted. Choose Artistic depth, Spatial guide or Ink objects. ({exc})") from exc
            score=1-depth
            if labels is not None:
                # Preserve semantic groups while using individual ink islands outside detected masks.
                # Non-overlap guaranteed even when SAM proposals overlap.
                groups=np.where(labels>0,labels,groups+int(labels.max())).astype(np.int32)
                groups[~ink]=0
                score=region_average(score,groups,ink)
        owners=bins(score,ink,count);owners[~ink]=UNASSIGNED
        report(100,"Layers ready")
        return cls(ink,owners,groups,[f"Layer {i+1} — "+("Front" if i==0 else "Back" if i==count-1 else "Middle") for i in range(count)],mode,threshold,photo)
    def validate(self):
        if self.ink.ndim!=2 or self.owners.shape!=self.ink.shape or self.groups.shape!=self.ink.shape:raise ValueError("Invalid image dimensions.")
        if not 2<=len(self.names)<=8 or any(not isinstance(x,str) or not x.strip() or len(x)>150 for x in self.names):raise ValueError("Invalid layer names.")
        if np.any((self.owners!=UNASSIGNED)&((self.owners>=len(self.names))|~self.ink)):raise ValueError("Invalid pixel ownership.")
        if np.any(self.groups<0) or np.any(self.groups[~self.ink]!=0):raise ValueError("Invalid region map.")
    def snapshot(self):return self.owners.copy(),self.names.copy()
    def remember(self):
        self.past.append(self.snapshot());self.past=self.past[-20:];self.future.clear()
    def history(self,src,dst):
        if src:
            dst.append(self.snapshot());self.owners,self.names=src.pop()
    def undo(self):self.history(self.past,self.future)
    def redo(self):self.history(self.future,self.past)
    def assign(self,mask,index,remember=True):
        if index!=UNASSIGNED and not 0<=index<len(self.names):raise ValueError("Invalid layer.")
        mask=np.asarray(mask,dtype=bool)
        if mask.shape!=self.ink.shape:raise ValueError("Invalid brush mask.")
        mask=mask&self.ink
        if not mask.any() or not np.any(self.owners[mask]!=index):return
        if remember:self.remember()
        self.owners[mask]=index
    def reverse(self):
        self.remember();m=self.owners!=UNASSIGNED
        self.owners[m]=len(self.names)-1-self.owners[m]
    def missing(self):return self.ink&(self.owners==UNASSIGNED)
    def stats(self):return [int((self.owners==i).sum()) for i in range(len(self.names))]
    def image(self,index=None):
        m=self.owners!=UNASSIGNED if index is None else self.owners==index
        return Image.fromarray(np.where(m,0,255).astype(np.uint8))
    def original(self):return Image.fromarray(np.where(self.ink,0,255).astype(np.uint8))
    def color(self):
        a=np.full((*self.ink.shape,3),255,np.uint8)
        for i in range(len(self.names)):a[self.owners==i]=COLORS[i]
        a[self.missing()]=[255,0,0]
        return Image.fromarray(a)
    def save(self,path,width,height):
        def write(z):
            z.writestr("plan.json",json.dumps(dict(version=1,names=self.names,mode=self.mode,threshold=self.threshold,width=width,height=height)))
            png(z,"ink.png",self.original());png(z,"owners.png",Image.fromarray(self.owners))
            b=io.BytesIO();np.save(b,self.groups,allow_pickle=False);z.writestr("regions.npy",b.getvalue())
            if self.photo is not None:png(z,"photo.png",self.photo)
        atomic_zip(path,write)
    @classmethod
    def load(cls,path):
        with zipfile.ZipFile(path) as z:
            d=json.loads(z.read("plan.json"))
            if d["version"]!=1:raise ValueError("Unsupported plan.")
            def im(n):
                with Image.open(io.BytesIO(z.read(n))) as a:return a.copy()
            p=cls(np.asarray(im("ink.png").convert("L"))==0,np.asarray(im("owners.png").convert("L")),np.load(io.BytesIO(z.read("regions.npy")),allow_pickle=False),d["names"],d["mode"],d["threshold"],im("photo.png") if "photo.png" in z.namelist() else None)
        w,h=d["width"],d["height"];physical(w,h)
        return p,w,h
    def panes(self):
        from .model import Pane
        out=[]
        for i,name in enumerate(self.names):
            pane=Pane(name);im=Image.new("RGBA",(self.ink.shape[1],self.ink.shape[0]),(0,0,0,0))
            im.putalpha(Image.fromarray((self.owners==i).astype(np.uint8)*255));pane.source=im;out.append(pane)
        return out

def png(z,name,image,dpi=None):
    b=io.BytesIO();image.save(b,format="PNG",**({"dpi":(dpi,dpi)} if dpi else {}));z.writestr(name,b.getvalue())
def atomic_zip(path,writer):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent);os.close(fd)
    try:
        with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED) as z:writer(z)
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)
def physical(w,h):
    if not 1<=w<=16 or not 1<=h<=16:raise ValueError("Size must be 1–16 inches.")
def registered(owners,w,h,dpi):
    W,H=round(w*dpi),round(h*dpi);im=Image.fromarray(owners)
    im=ImageOps.contain(im,(W,H),Image.Resampling.NEAREST)
    out=Image.new("L",(W,H),UNASSIGNED);out.paste(im,((W-im.width)//2,(H-im.height)//2))
    return np.asarray(out)
def pdf(images,w,h):
    # PDF grayscale 1-bit images, no antialiasing, exact shared physical page size.
    objs=[b"<< /Type /Catalog /Pages 2 0 R >>",b""]
    pages=[]
    for im in images:
        page=len(objs)+1;pages.append(page);img=page+1;content=page+2
        W,H=im.size;raw=np.packbits(np.asarray(im.convert("L"))>127,axis=1).tobytes();data=zlib.compress(raw)
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w*72:.5f} {h*72:.5f}] /Resources << /XObject << /Im {img} 0 R >> >> /Contents {content} 0 R >>".encode())
        objs.append(f"<< /Type /XObject /Subtype /Image /Width {W} /Height {H} /ColorSpace /DeviceGray /BitsPerComponent 1 /Interpolate false /Filter /FlateDecode /Length {len(data)} >>\nstream\n".encode()+data+b"\nendstream")
        s=f"q {w*72:.5f} 0 0 {h*72:.5f} 0 0 cm /Im Do Q".encode()
        objs.append(f"<< /Length {len(s)} >>\nstream\n".encode()+s+b"\nendstream")
    objs[1]=f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{p} 0 R' for p in pages)}] >>".encode()
    out=bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n");offset=[0]
    for i,obj in enumerate(objs,1):
        offset.append(len(out));out.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    pos=len(out);out.extend(f"xref\n0 {len(offset)}\n0000000000 65535 f \n".encode())
    for o in offset[1:]:out.extend(f"{o:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(offset)} /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n".encode());return bytes(out)
def export(plan,path,w,h,dpi=300,mirror=False):
    physical(w,h);plan.validate()
    if plan.missing().any():raise ValueError("Assign all red missing ink before exporting.")
    if dpi not in (150,300,600):raise ValueError("Unsupported DPI.")
    owners=plan.owners[:,::-1] if mirror else plan.owners
    o=registered(owners,w,h,dpi)
    def write(z):
        def pages():
            for i in range(len(plan.names)):
                native=Image.fromarray(np.where(owners==i,0,255).astype(np.uint8))
                png(z,f"native/layer-{i+1:02}.png",native)
                p=Image.fromarray(np.where(o==i,0,255).astype(np.uint8));png(z,f"print/layer-{i+1:02}.png",p,dpi);z.writestr(f"print/layer-{i+1:02}.pdf",pdf([p],w,h))
                yield p
        z.writestr("print/templates.pdf",pdf(pages(),w,h))
        proof=Image.fromarray(np.where(o!=UNASSIGNED,0,255).astype(np.uint8));png(z,"print/combined-proof.png",proof,dpi)
        guide=Image.new("L",proof.size,255);d=ImageDraw.Draw(guide);a=round(dpi*.2);r=round(dpi*.08)
        for x,y in [(a,a),(guide.width-a-1,a),(a,guide.height-a-1),(guide.width-a-1,guide.height-a-1)]:
            d.line((x-r,y,x+r,y),fill=0,width=max(1,dpi//150));d.line((x,y-r,x,y+r),fill=0,width=max(1,dpi//150))
        png(z,"print/registration-guide.png",guide,dpi);z.writestr("print/registration-guide.pdf",pdf([guide],w,h))
        z.writestr("manifest.json",json.dumps(dict(names=plan.names,front_to_back=True,mode=plan.mode,size_inches=[w,h],dpi=dpi,mirror=mirror,ink_pixels=plan.stats(),print_instruction="Print at 100% actual size. Registration guide is separate; do not engrave the marks."),indent=2))
    atomic_zip(path,write)
