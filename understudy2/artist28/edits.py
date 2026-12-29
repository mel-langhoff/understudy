"""Print-proof edits. All writes pass through one exact binary mask."""
from pathlib import Path
import json, uuid
import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageChops, ImageOps
from .brain import fingerprint
CPU=("lighten","darken","smooth","despeckle","pinholes","source_dark","source_light")
GPU=("regenerate_region","regenerate_face")
CHOICES={
    **{k:("1","2","3") for k in CPU},
    "regenerate_region":("faithful","smoother ink","less black","more detail"),
    "regenerate_face":("eyes","brows","nose","lips","all"),
}
def actions(source,selected):
    return {**{k:{"type":"choices","choices":list(v)} for k,v in CHOICES.items()
        if selected and (source or k not in ("source_dark","source_light",*GPU))},
        "remember_rule":{"type":"text","limit":500}}
def binary(im,threshold=128):
    return im.convert("L").point(lambda x:255 if x>=threshold else 0).convert("RGB")
def require_binary(im):
    rgb=im.convert("RGB");a=np.asarray(rgb)
    if not np.all(((a==0)|(a==255))) or not np.all(a[:,:,0]==a[:,:,1]) or not np.all(a[:,:,0]==a[:,:,2]):
        raise ValueError("Choose Binary proof in Icon Gold before opening the Interactive Artist.")
    return rgb.copy()
def rect_mask(size,boxes,protected=()):
    m=Image.new("L",size);d=ImageDraw.Draw(m)
    for rects,fill in ((boxes,255),(protected,0)):
        for l,t,r,b in rects:
            if not (0<=l<r<=size[0] and 0<=t<b<=size[1]):raise ValueError("Invalid selection.")
            d.rectangle((l,t,r-1,b-1),fill=fill)
    return m
def merge(base,patch,mask):
    if base.size!=patch.size or base.size!=mask.size:raise ValueError("Edit dimensions mismatch.")
    if mask.mode!="L" or any(mask.histogram()[1:255]):raise ValueError("Edit mask must be binary.")
    return Image.composite(binary(patch),base,mask)
def isolated(im,mask,limit,white=False,cancel=lambda:False):
    # Run-length connected components, 8-connected. Never remove a component
    # touching an unselected/protected pixel or the image edge.
    a=np.asarray(im.convert("L")); selected=np.asarray(mask)>0
    foreground=(a==255 if white else a==0)
    h,w=a.shape; parent=[];counts=[];safe=[];runs=[];prev=[]
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    def join(i,j):
        i,j=find(i),find(j)
        if i==j:return
        if counts[i]<counts[j]:i,j=j,i
        parent[j]=i;counts[i]+=counts[j];safe[i]=safe[i] and safe[j]
    for y,row in enumerate(foreground):
        if y%32==0 and cancel():raise InterruptedError("Cancelled")
        edges=np.flatnonzero(np.diff(np.r_[False,row,False]))
        cur=[];j=0
        for l,r in zip(edges[::2],edges[1::2]):
            i=len(parent);parent.append(i);counts.append(int(r-l))
            safe.append(bool(y>0 and y<h-1 and l>0 and r<w and selected[y,l:r].all()))
            cur.append((l,r,i));runs.append((y,l,r,i))
            while j<len(prev) and prev[j][1]<l:j+=1
            k=j
            while k<len(prev) and prev[k][0]<=r:join(i,prev[k][2]);k+=1
        prev=cur
    out=a.copy()
    for y,l,r,i in runs:
        j=find(i)
        if safe[j] and counts[j]<=limit:out[y,l:r]=0 if white else 255
    return Image.fromarray(out).convert("RGB")
def cpu(base,mask,kind,value,source=None,cancel=lambda:False):
    if kind not in CPU or value not in CHOICES[kind]:raise ValueError("Invalid cleanup operation.")
    if not mask.getbbox():raise ValueError("Select an editable region.")
    if cancel():raise InterruptedError("Cancelled")
    n=int(value);size=2*n+1;gray=base.convert("L")
    if kind=="lighten":patch=gray.filter(ImageFilter.MaxFilter(size))
    elif kind=="darken":patch=gray.filter(ImageFilter.MinFilter(size))
    elif kind=="smooth":patch=gray.filter(ImageFilter.MedianFilter(size))
    elif kind in ("despeckle","pinholes"):patch=isolated(base,mask,(6,24,64)[n-1],kind=="pinholes",cancel)
    else:
        if source is None:raise ValueError("Verified original photo unavailable.")
        src=source.resize(base.size,Image.Resampling.LANCZOS).convert("L")
        tone=np.asarray(src,dtype=np.int16);local=np.asarray(src.filter(ImageFilter.GaussianBlur(max(2,min(base.size)/100))),dtype=np.int16)
        a=np.array(gray);delta=(32,22,12)[n-1]
        if kind=="source_dark":a[(tone<120)&(tone<local-delta)]=0
        else:a[(tone>165)&(tone>local+delta)]=255
        patch=Image.fromarray(a)
    if cancel():raise InterruptedError("Cancelled")
    return merge(base,patch,mask)
def load_prepared(root,host):
    """Only a same-source saved take is eligible for source-guided edits."""
    record=host.record or {}
    folder=Path(record["folder"]).resolve()
    if not folder.is_relative_to((Path(root)/"backstage/output/icon-gold-studio").resolve()):raise ValueError("Take outside Icon Gold output.")
    def read(name):
        with Image.open(folder/name) as im:return im.convert("RGB")
    if fingerprint(read("source.png"))!=fingerprint(host.source):raise ValueError("Original photo does not match this take.")
    raw=host.raw;ref=read("reference.png");prepared=read("prepared.png")
    if raw is None or ref.size!=raw.size:raise ValueError("Reference dimensions differ from the active take.")
    if fingerprint(prepared.resize(ref.size,Image.Resampling.LANCZOS))!=fingerprint(ref):
        raise ValueError("Saved prepared photo and model reference pixels do not agree.")
    if abs((prepared.width/prepared.height)/(ref.width/ref.height)-1)>.06:raise ValueError("Photo and proof framing differ.")
    return prepared
def square(box,size):
    l,t,r,b=box;w,h=size
    d=min(w,h,max(32,round(max(r-l,b-t)*1.25)))
    if d<max(r-l,b-t) or (r-l)*(b-t)>.40*w*h:raise ValueError("Select one smaller local area (at most 40% of the proof).")
    x=max(0,min(w-d,(l+r-d)//2));y=max(0,min(h-d,(t+b-d)//2))
    return x,y,x+d,y+d
DIRECTIONS={
 "faithful":"Follow the exact original photo crop. Preserve all shapes, accessories and visible lettering.",
 "smoother ink":"Use smooth tapered outlines and coherent shadows, not rough texture. Preserve original shapes.",
 "less black":"Open excessive black shadows using clear white openings supported by the photograph.",
 "more detail":"Retain defining small features, contours, markings and original visible lettering. Avoid invented marks."}
def regenerate(root,folder,base,source,mask,kind,value,seed,threshold,emit,cancel,generator=None,face_redraw=None):
    if kind not in GPU or value not in CHOICES[kind] or source is None:raise ValueError("Unsupported redraw.")
    box=mask.getbbox()
    if not box:raise ValueError("Select an editable region.")
    if min(box[2]-box[0],box[3]-box[1])<24:raise ValueError("Select a region at least 24 proof pixels wide and tall.")
    if min((box[2]-box[0])*source.width/base.width,(box[3]-box[1])*source.height/base.height)<24:raise ValueError("Original photo crop is too small.")
    from ..icon_live.gold import engine,detail10,face19
    box=square(box,base.size);photo=detail10.sample(source,box,base.size)
    original=base.crop(box);folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if cancel():raise InterruptedError("Cancelled")
    if kind=="regenerate_region":
        s=engine.Settings(edge=512,seed=seed,steps=20,cfg=1.5,strength=1.0,denoise=.80,
            remove_background=False,auto_frame=False,visual_style=False,subject18="Photo only",
            art17="Intelligent ink",crop_mode="original",prompt_text=DIRECTIONS[value])
        s.validate()
        job=Path((generator or engine.generate)(root,photo,s,lambda m:emit(str(m)),cancel=cancel,detail_parent=folder/"detail-jobs"))
        if json.loads((job/"report.json").read_text("utf8")).get("status")!="review":raise ValueError("Redraw did not produce a reviewable candidate.")
        patch=detail10.rgb(job/"raw.png")
        if patch.size!=(512,512):raise ValueError("Unexpected redraw dimensions.")
        active=mask
        info={"job":str(job),"crop":box,"recipe":value}
    else:
        patch,job,masks,scores,note=(face_redraw or face19.redraw)(root,folder,photo,original,seed,lambda m,*_:emit(str(m)),cancel)
        selected=Image.new("L",patch.size)
        wanted=list(masks) if value=="all" else (["left_eye","right_eye"] if value=="eyes" else ["left_brow","right_brow"] if value=="brows" else [value])
        for key in wanted:
            # Only improved, geometrically supported features qualify.
            if key in masks and scores.get(key,{}).get("suggested") and not scores[key].get("state_conflict"):
                selected=ImageChops.lighter(selected,masks[key])
        if not selected.getbbox():raise ValueError("No supported improved Makeup feature. "+note)
        mapped=Image.new("L",base.size);mapped.paste(selected.resize(original.size,Image.Resampling.NEAREST),box)
        active=ImageChops.darker(mask,mapped.point(lambda x:255 if x>=128 else 0))
        if not active.getbbox():raise ValueError("No mapped feature falls inside the editable region.")
        info={"job":str(job),"crop":box,"geometry":scores,"note":note}
    if cancel():raise InterruptedError("Cancelled")
    candidate=base.copy();candidate.paste(binary(patch.resize(original.size,Image.Resampling.LANCZOS),threshold),box)
    return merge(base,candidate,active),active,info
class Session:
    def __init__(self,base,directory,source_hash=None):
        self.base=require_binary(base);self.current=self.base.copy();self.directory=Path(directory)
        self.source_hash=source_hash;self.pending=None;self.history=[];self.future=[]
    def propose(self,image,mask,meta):
        image=merge(self.current,image,mask)
        if fingerprint(image)==fingerprint(self.current):raise ValueError("No pixel changes in this selection. Try a different region or strength.")
        self.pending=(image.copy(),mask.copy(),dict(meta))
    def discard(self):self.pending=None
    def keep(self):
        if self.pending is None:raise ValueError("Preview a change first.")
        image,mask,meta=self.pending;dest=self.directory/"revisions"/uuid.uuid4().hex
        dest.mkdir(parents=True)
        self.current.save(dest/"before.png");image.save(dest/"after.png");mask.save(dest/"mask.png")
        (dest/"edit.json").write_text(json.dumps({**meta,"source_sha":self.source_hash,"before_sha":fingerprint(self.current),"after_sha":fingerprint(image)},indent=2),"utf8")
        self.history.append(self.current);self.future.clear();self.current=image;self.pending=None
        return dest
    def undo(self):
        self.discard()
        if self.history:self.future.append(self.current);self.current=self.history.pop()
    def redo(self):
        self.discard()
        if self.future:self.history.append(self.current);self.current=self.future.pop()
