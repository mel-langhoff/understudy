"""Local foreground mask editing and edge-band tracing. Pillow + NumPy only."""
from dataclasses import dataclass
import hashlib
import io
import math
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageOps
import numpy as np

MAX_EDGE=1400

def source_hash(source):
    im=source.convert("RGB")
    return hashlib.sha256(str(im.size).encode()+im.tobytes()).hexdigest()

@dataclass(frozen=True)
class ManualMask:
    source_sha: str
    size: tuple
    png: bytes

    @property
    def sha(self):
        return hashlib.sha256(self.png).hexdigest()

    def image(self,source,expected=None):
        if self.source_sha!=source_hash(source) or self.size!=source.size:
            raise ValueError("Edited mask belongs to a different source photograph.")
        if expected is not None and self.sha!=expected:
            raise ValueError("Edited foreground mask changed; reopen the editor.")
        with Image.open(io.BytesIO(self.png)) as im:
            if im.size!=source.size or im.mode!="L":
                raise ValueError("Manual foreground mask has invalid dimensions or mode.")
            return im.copy()

def make_mask(source,mask):
    matte=mask.convert("L")
    if matte.size!=source.size:
        # Bilinear avoids ringing around the manually drawn boundary.
        matte=matte.resize(source.size,Image.Resampling.BILINEAR)
    if matte.getextrema()[1]==0:
        raise ValueError("There is no foreground left. Restore or trace the subject first.")
    buf=io.BytesIO();matte.save(buf,"PNG")
    return ManualMask(source_hash(source),source.size,buf.getvalue())

def composite(source,manual,expected):
    matte=manual.image(source,expected)
    coverage=sum(matte.histogram()[128:])/(matte.width*matte.height)
    if not matte.getbbox():
        raise ValueError("Manual foreground mask is empty.")
    return Image.composite(source.convert("RGB"),Image.new("RGB",source.size,"white"),matte),matte,{
        "status":"applied","method":"artist-edited edge mask","coverage":coverage,
        "mask_sha256":manual.sha,"source_sha256":manual.source_sha}

def work_photo(source):
    rgb=source.convert("RGB")
    return rgb.copy() if max(rgb.size)<=MAX_EDGE else ImageOps.contain(rgb,(MAX_EDGE,MAX_EDGE),Image.Resampling.LANCZOS)

def edge_field(photo):
    """Color gradient at two scales, not semantic segmentation."""
    arr=np.asarray(photo.convert("RGB").filter(ImageFilter.GaussianBlur(1.15)),dtype=np.float32)/255
    broad=np.asarray(photo.convert("RGB").filter(ImageFilter.GaussianBlur(2.7)),dtype=np.float32)/255
    dy,dx=np.gradient(arr,axis=(0,1))
    by,bx=np.gradient(broad,axis=(0,1))
    # Keep signed gradients in each RGB channel, including equal-luminance edges.
    return dx,dy,bx,by

def edge_view(fields):
    dx,dy,bx,by=fields
    a=np.sqrt(np.mean(dx*dx+dy*dy,axis=2))
    return Image.fromarray(np.uint8(np.clip(a*1650,0,255)),"L")

def _ring(points,step):
    p=np.asarray(points,dtype=np.float32)
    if p.ndim!=2 or p.shape[1]!=2 or len(p)<3 or not np.isfinite(p).all():
        raise ValueError("Trace a rough, closed loop around a subject first.")
    p=p[np.r_[True,np.linalg.norm(np.diff(p,axis=0),axis=1)>.8]]
    if len(p)>2 and np.linalg.norm(p[-1]-p[0])<1:
        p=p[:-1]
    if len(p)<3:
        raise ValueError("Outline needs at least three distinct points.")
    p=np.vstack((p,p[0]))
    lengths=np.linalg.norm(np.diff(p,axis=0),axis=1)
    cumulative=np.r_[0,np.cumsum(lengths)]
    total=float(cumulative[-1])
    if total<18:
        raise ValueError("Outline is too small. Trace a larger region.")
    n=max(12,min(1800,round(total/max(2,step))))
    t=np.linspace(0,total,n,endpoint=False)
    a=np.stack([np.interp(t,cumulative,p[:,i]) for i in range(2)],axis=1)
    # Small denoise only for jitter in the hand-traced centerline.
    return (np.roll(a,1,axis=0)+2*a+np.roll(a,-1,axis=0))/4

def _sample(field,x,y):
    """Bilinear vector samples for subpixel edge localization."""
    h,w=field.shape[:2]
    x=np.clip(x,0,w-1);y=np.clip(y,0,h-1)
    ix=np.floor(x).astype(int);iy=np.floor(y).astype(int)
    jx=np.minimum(ix+1,w-1);jy=np.minimum(iy+1,h-1)
    fx=(x-ix)[...,None];fy=(y-iy)[...,None]
    return ((1-fx)*(1-fy)*field[iy,ix]+fx*(1-fy)*field[iy,jx]+
            (1-fx)*fy*field[jy,ix]+fx*fy*field[jy,jx])

def snap_outline(points,fields,radius=20,sensitivity=0.7):
    """Find a coherent local boundary inside the user's highlighted band.

    Sample candidate points along normals to the rough outline; prefer strong
    normal-direction color gradients, penalize offset jumps and distance from
    the stroke, solve a cyclic dynamic program. Never searches outside the band.
    """
    if not 3<=radius<=90 or not 0<=sensitivity<=1:
        raise ValueError("Invalid edge finder settings.")
    dx,dy,bx,by=fields;h,w=dx.shape[:2]
    p=_ring(points, max(3,radius/6))
    p[:,0]=np.clip(p[:,0],0,w-1);p[:,1]=np.clip(p[:,1],0,h-1)
    tangent=np.roll(p,-2,axis=0)-np.roll(p,2,axis=0)
    norm=np.linalg.norm(tangent,axis=1)
    if np.any(norm<.01):
        tangent[norm<.01]=[1,0];norm=np.linalg.norm(tangent,axis=1)
    n=np.stack([-tangent[:,1]/norm,tangent[:,0]/norm],axis=1)
    k=min(31,2*radius+1);k=k if k%2 else k-1
    offs=np.linspace(-radius,radius,k)
    candidate=p[:,None,:]+n[:,None,:]*offs[None,:,None]
    x,y=candidate[:,:,0],candidate[:,:,1]
    inside=(x>=0)&(x<=w-1)&(y>=0)&(y<=h-1)
    def response(gx,gy):
        g=_sample(gx,x,y)*n[:,None,0,None]+_sample(gy,x,y)*n[:,None,1,None]
        return np.sqrt(np.mean(g*g,axis=2))
    strength=.66*response(dx,dy)+.34*response(bx,by)
    # Damp isolated weak or noisy gradients, saturation avoids runaway attraction.
    score=np.clip(strength/.10,0,1)**.85
    dist=np.abs(offs)/radius
    cost=(.14+.35*(1-sensitivity))*dist[None,:]**1.4-(.25+1.7*sensitivity)*score
    cost=np.where(inside,cost,1e3)
    # Rotate the ring so the seam sits on a strong, unambiguous edge;
    # evaluate several starting offsets, including the unmodified centerline.
    certainty=np.max(score,axis=1)-np.median(score,axis=1)
    seam=int(np.argmax(certainty))
    cost=np.roll(cost,-seam,axis=0)
    candidate=np.roll(candidate,-seam,axis=0)
    delta=np.abs(offs[:,None]-offs[None,:])/max(1,radius)
    transition=(.8*delta+2.2*delta**2).astype(np.float32)
    first=np.argsort(cost[0])[:5].tolist()
    if k//2 not in first:first.append(k//2)
    best=None
    for start in first:
        dp=np.full(k,np.inf,dtype=np.float64);dp[start]=cost[0,start]
        parents=np.empty((len(p),k),dtype=np.int16)
        for i in range(1,len(p)):
            v=dp[:,None]+transition
            parents[i]=np.argmin(v,axis=0)
            dp=v[parents[i],np.arange(k)]+cost[i]
        end=int(np.argmin(dp+transition[:,start]));value=float(dp[end]+transition[end,start])
        if best is None or value<best[0]:
            path=np.empty(len(p),dtype=np.int16);path[-1]=end
            for i in range(len(p)-1,0,-1):path[i-1]=parents[i,path[i]]
            best=(value,path)
    out=candidate[np.arange(len(p)),best[1]]
    out=np.roll(out,seam,axis=0)
    return [(float(x),float(y)) for x,y in out]

def apply_outline(mask,points,mode="keep"):
    if len(points)<3:
        raise ValueError("Trace an outline first.")
    region=Image.new("L",mask.size,0)
    ImageDraw.Draw(region).polygon(points,fill=255)
    if mode=="keep":return region
    if mode=="restore":return ImageChops.lighter(mask,region)
    if mode=="erase":return ImageChops.darker(mask,ImageOps.invert(region))
    raise ValueError("Unknown mask action.")

def brush(mask,a,b,radius,keep):
    """Paint continuous round brush strokes into the editable mask."""
    if radius<1:raise ValueError("Invalid brush radius.")
    d=ImageDraw.Draw(mask);color=255 if keep else 0
    d.line((a,b),fill=color,width=2*radius)
    for x,y in (a,b):
        d.ellipse((x-radius,y-radius,x+radius,y+radius),fill=color)
