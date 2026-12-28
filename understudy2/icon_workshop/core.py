"""Non-destructive binary stencil editor. True means engraving ink."""
from pathlib import Path
import io,json,math,os,tempfile,zipfile
import numpy as np
from PIL import Image,ImageOps,ImageDraw,ImageFilter

def gray(im):
    im=ImageOps.exif_transpose(im).convert("RGBA")
    base=Image.new("RGBA",im.size,"white");base.alpha_composite(im)
    return base.convert("L")
def binary(ink):return Image.fromarray(np.where(ink,0,255).astype(np.uint8))
def mask_image(mask):return Image.fromarray(mask.astype(np.uint8)*255)
def physical(w,h):
    if not all(math.isfinite(v) and 1<=v<=16 for v in (w,h)):raise ValueError("Choose a print size from 1 to 16 inches.")
def scale_for(shape,w,h):
    physical(w,h);return min(w*25.4/shape[1],h*25.4/shape[0])
def morph(ink,operation,r):
    r=int(r)
    if not 1<=r<=20:raise ValueError("Radius must be 1–20 pixels.")
    m=mask_image(ink);k=2*r+1
    def dilate(m):return m.filter(ImageFilter.MaxFilter(k))
    def erode(m):return m.filter(ImageFilter.MinFilter(k))
    if operation=="Thicken":m=dilate(m)
    elif operation=="Thin":m=erode(m)
    elif operation=="Bridge gaps":m=erode(dilate(m))
    elif operation=="Simplify specks":m=dilate(erode(m))
    else:raise ValueError("Unknown operation.")
    return np.asarray(m)>127

def stroke(shape,points,r):
    im=Image.new("1",(shape[1],shape[0]));d=ImageDraw.Draw(im)
    if len(points)>1:d.line(points,fill=1,width=2*r+1)
    for x,y in points:d.ellipse((x-r,y-r,x+r,y+r),fill=1)
    return np.asarray(im,dtype=bool)

def component(ink,x,y):
    if not (0<=x<ink.shape[1] and 0<=y<ink.shape[0]) or not ink[y,x]:return np.zeros(ink.shape,bool)
    im=mask_image(ink).copy();ImageDraw.floodfill(im,(x,y),128)
    return np.asarray(im)==128

class Document:
    def __init__(self,image,threshold=160):
        self.source=gray(image)
        self.ink=np.asarray(self.source)<threshold
        self.baseline=self.ink.copy();self.protected=np.zeros(self.ink.shape,bool)
        self.selection=None;self.threshold=threshold;self.past=[];self.future=[]
        self.width,self.height=4.,6.;self.material="Clear glass";self.mirror=False
    def snapshot(self):return (self.ink.copy(),self.protected.copy())
    def remember(self):
        self.past.append(self.snapshot());self.past=self.past[-20:];self.future.clear()
    def undo(self):
        if self.past:self.future.append(self.snapshot());self.ink,self.protected=self.past.pop()
    def redo(self):
        if self.future:self.past.append(self.snapshot());self.ink,self.protected=self.future.pop()
    def area(self,mask=None):
        a=np.ones(self.ink.shape,bool) if mask is None else np.asarray(mask,bool).copy()
        if a.shape!=self.ink.shape:raise ValueError("Mask size mismatch.")
        if self.selection is not None:a&=self.selection
        return a
    def edit(self,candidate,mask=None,remember=True):
        a=self.area(mask)&~self.protected;c=np.asarray(candidate,bool)
        if c.shape!=self.ink.shape:raise ValueError("Candidate size mismatch.")
        if np.any(self.ink[a]!=c[a]):
            if remember:self.remember()
            self.ink[a]=c[a]
    def brush(self,mask,mode,remember=True):
        a=self.area(mask)
        if mode in ("Protect","Unprotect"):
            v=mode=="Protect"
            if np.any(self.protected[a]!=v):
                if remember:self.remember()
                self.protected[a]=v
        elif mode in ("Ink","Erase"):
            self.edit(np.full(self.ink.shape,mode=="Ink"),a,remember)
        else:raise ValueError("Unknown brush.")
    def apply(self,op,r=1):
        if op=="Restore baseline":c=self.baseline
        elif op=="Clear selected ink":c=np.zeros_like(self.ink)
        else:c=morph(self.ink,op,r)
        self.edit(c)
    def select_rect(self,a,b):
        x0,x1=sorted((a[0],b[0]));y0,y1=sorted((a[1],b[1]))
        h,w=self.ink.shape;self.selection=np.zeros((h,w),bool)
        self.selection[max(0,y0):min(h,y1+1),max(0,x0):min(w,x1+1)]=True
    def reset_selection(self):self.selection=None
    def proof(self,mode="Clear glass"):
        palettes={"Clear glass":((27,38,44),(234,245,248)),"Blue glass":((12,39,87),(213,240,255)),
                  "Amber glass":((86,42,17),(255,231,183)),"Frosted glass":((154,169,176),(249,252,253))}
        if mode not in palettes:raise ValueError("Unknown material.")
        bg,fg=palettes[mode];return Image.fromarray(np.where(self.ink[:,:,None],fg,bg).astype(np.uint8))
    def save(self,path):
        physical(self.width,self.height)
        def write(z):
            z.writestr("project.json",json.dumps(dict(version=1,width=self.width,height=self.height,material=self.material,mirror=self.mirror,threshold=self.threshold)))
            for name,im in [("source",self.source),("baseline",binary(self.baseline)),("working",binary(self.ink)),("protected",mask_image(self.protected))]:png(z,name+".png",im)
        atomic_zip(path,write)
    @classmethod
    def load(cls,path):
        with zipfile.ZipFile(path) as z:
            d=json.loads(z.read("project.json"))
            if d["version"]!=1:raise ValueError("Unsupported project.")
            def im(name):
                with Image.open(io.BytesIO(z.read(name+".png"))) as a:return a.convert("L")
            p=cls(im("source"),d["threshold"])
            for k,n,flip in [("baseline","baseline",True),("ink","working",True),("protected","protected",False)]:
                m=np.asarray(im(n))
                if m.shape!=p.ink.shape or not np.isin(m,[0,255]).all():raise ValueError("Invalid project mask.")
                setattr(p,k,(m==0 if flip else m==255).copy())
            p.width,p.height=d["width"],d["height"];physical(p.width,p.height)
            p.material=d["material"];p.proof(p.material)
            if type(d["mirror"]) is not bool:raise ValueError("Invalid mirror setting.")
            p.mirror=d["mirror"]
        return p

def png(z,name,im,dpi=None):
    b=io.BytesIO();im.save(b,format="PNG",**({"dpi":(dpi,dpi)} if dpi else {}));z.writestr(name,b.getvalue())
def atomic_zip(path,writer):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,t=tempfile.mkstemp(dir=path.parent);os.close(fd)
    try:
        with zipfile.ZipFile(t,"w",zipfile.ZIP_DEFLATED) as z:writer(z)
        os.replace(t,path)
    finally:Path(t).unlink(missing_ok=True)
def print_image(doc,dpi=300):
    physical(doc.width,doc.height)
    if dpi not in (150,300,600):raise ValueError("Unsupported print resolution.")
    w,h=round(doc.width*dpi),round(doc.height*dpi)
    im=ImageOps.contain(binary(doc.ink),(w,h),Image.Resampling.NEAREST)
    if doc.mirror:im=ImageOps.mirror(im)
    page=Image.new("L",(w,h),255);page.paste(im,((w-im.width)//2,(h-im.height)//2));return page
