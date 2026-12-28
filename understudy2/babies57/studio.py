"""Persistent projects, native generation, and non-destructive revision routing."""
from pathlib import Path
import hashlib
import importlib
import json
import os
import secrets
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from PIL import Image, ImageOps

def sha(data): return hashlib.sha256(data).hexdigest()
def stamp(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def atomic_json(path,obj):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".pending-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf8") as f: json.dump(obj,f,indent=2,ensure_ascii=False)
        os.replace(tmp,path)
    finally: Path(tmp).unlink(missing_ok=True)

def read_image(path):
    with Image.open(path) as im: return im.convert("RGB")

class Projects:
    def __init__(self,home):
        self.root=Path(home)/"projects"
    def create(self,image,name):
        self.root.mkdir(parents=True,exist_ok=True)
        identifier=uuid.uuid4().hex
        tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=self.root))
        try:
            image.convert("RGB").save(tmp/"source.png")
            data=dict(version=1,id=identifier,name=str(name)[:200],created=stamp(),
                      source_sha256=sha((tmp/"source.png").read_bytes()),settings={},ratings={})
            atomic_json(tmp/"project.json",data)
            tmp.rename(self.root/identifier)
            return data
        finally:
            if tmp.exists(): shutil.rmtree(tmp)
    def folder(self,identifier):
        if not isinstance(identifier,str) or len(identifier)!=32 or any(c not in "0123456789abcdef" for c in identifier):
            raise ValueError("Invalid project ID")
        return self.root/identifier
    def open(self,identifier):
        root=self.folder(identifier); d=json.loads((root/"project.json").read_text("utf8"))
        if d.get("id")!=identifier or d.get("version")!=1:
            raise ValueError("Project metadata does not match folder.")
        if sha((root/"source.png").read_bytes())!=d["source_sha256"]:
            raise ValueError("Project source has changed; import it as a new project.")
        return d,read_image(root/"source.png")
    def save(self,d):
        root=self.folder(d["id"])
        old=json.loads((root/"project.json").read_text("utf8"))
        if d["source_sha256"]!=old["source_sha256"]:
            raise ValueError("Project source is immutable.")
        atomic_json(root/"project.json",d)
    def list(self):
        rows=[]
        for p in self.root.glob("*/project.json"):
            try:
                d=json.loads(p.read_text("utf8"))
                if d["id"]==p.parent.name and (p.parent/"source.png").is_file(): rows.append(d)
            except (OSError,ValueError,KeyError,TypeError):continue
        return sorted(rows,key=lambda x:x["created"],reverse=True)

def make_request(style_id,style_name,mode,engine,notes="",seed="",edge=512,threshold=128,
                 freedom="Faithful",intensity="Balanced",palette="Style default",palette_text="",custom=False,cache=False):
    if type(style_id) is not int or not 1<=style_id<=57:raise ValueError("Select a style.")
    if mode not in ("Artistic","Stencil"):raise ValueError("Select output mode.")
    if not str(seed).strip(): seed=secrets.randbelow(2**31)
    else: seed=int(seed)
    if not 0<=seed<2**63:raise ValueError("Seed must be 0 to 2^63-1.")
    if edge not in (512,640,768,1024):raise ValueError("Unsupported image size.")
    if not 1<=threshold<=254:raise ValueError("Invalid threshold.")
    if custom and not notes.strip():raise ValueError("Enter your custom art direction.")
    return dict(base=style_id,style=f"{style_id:02d}  {style_name}",mode=mode,
        engine=engine,notes=notes.strip(),seed=seed,edge=edge,threshold=threshold,
        identity="Strict",freedom=freedom,intensity=intensity,focus="Whole image",
        palette=palette,palette_text=palette_text,custom=custom,cache=cache,
        face_fidelity=True,guide_name="",background_removed=False,fit=False)

def revision_request(prior,correction,engine,edge,cache=False):
    if not correction.strip():raise ValueError("Describe what should change in the selected artwork.")
    d=dict(prior,parent=prior["id"],correction=correction.strip(),engine=engine,
           edge=edge,cache=cache,region=None)
    # A revision uses the previous style and mode, not unrelated controls.
    return d

def valid_box(box,size):
    if not isinstance(box,(tuple,list)) or len(box)!=4 or any(type(n)is not int for n in box):
        raise ValueError("Drag a rectangle on the artwork first.")
    x,y,w,h=box
    if min(x,y)<0 or min(w,h)<2 or x+w>size[0] or y+h>size[1]:raise ValueError("Selection is outside the artwork.")
    return x,y,w,h

def binary(im):
    c=im.convert("RGB").getcolors(3)
    return c is not None and {v for _,v in c}<={(0,0,0),(255,255,255)}

def protected_composite(base,donor,box,mode,threshold):
    base=base.convert("RGB"); donor=donor.convert("RGB")
    x,y,w,h=valid_box(box,base.size)
    if abs((donor.width/donor.height)/(base.width/base.height)-1)>.05:
        raise ValueError("Model changed aspect ratio; protected edit cannot be safely aligned.")
    if mode=="Stencil" and not binary(base):raise ValueError("Protected stencil requires an actual binary take.")
    donor=donor.resize(base.size,Image.Resampling.LANCZOS)
    if mode=="Stencil":
        donor=ImageOps.autocontrast(ImageOps.grayscale(donor),cutoff=.25).point(lambda v:255 if v>=threshold else 0).convert("RGB")
    composite=base.copy();composite.paste(donor.crop((x,y,x+w,y+h)),(x,y))
    return composite

class ProtectedArchive:
    """Interpose only at the archive boundary; the installed model code is unchanged."""
    def __init__(self,archive,base,box):
        self.archive=archive;self.base=base.copy();self.box=valid_box(box,base.size)
        self.root=archive.root
        self.saved=[]
    def add(self,source,raw,guide,meta):
        out=protected_composite(self.base,raw,self.box,meta["mode"],meta["threshold"])
        detail=dict(meta,operation="Exact protected rectangle revision",protected_region=list(self.box))
        if meta["mode"]=="Stencil":
            ink=out.convert("L").histogram()[0]/(out.width*out.height)
            detail.update(ink_fraction=ink,technical_warning="Check missing detail or heavy shadows." if not .01<=ink<=.65 else "")
        rec=self.archive.add(source,out,guide,detail);self.saved.append(rec);return rec
    def list(self):return self.archive.list()

class Backend:
    """Use the live installed Costume Department, not a duplicate generator."""
    def __init__(self,mod,home,backstage=None):
        self.mod=mod;self.home=Path(home)
        from .bridge import ROOT
        self.root=Path(backstage or ROOT.parent/"backstage")
        self.run_module=importlib.import_module("understudy2.costumes.wardrobe4")
        self.takes=importlib.import_module("understudy2.costumes.takes")
        self.pref=importlib.import_module("understudy2.costumes.fitting41")
    def archive(self,photo):return self.takes.Archive(self.home,photo)
    def preview(self,data):
        from . import trained
        if data["engine"]==trained.ENGINE:return trained.prompt(data)
        return self.run_module.prompt_for(data,bool(data.get("parent")))
    def execute(self,photo,data,emit,cancel,prior_path=None,region=None):
        photo=photo.convert("RGB").copy();archive=self.archive(photo)
        source=photo;ref=photo.copy();request=dict(data)
        if prior_path is not None:
            path=Path(prior_path)
            if path.resolve() not in {p.resolve() for p,_ in archive.list()}:
                raise ValueError("Selected take does not belong to this photograph.")
            source=read_image(path/"source.png");ref=read_image(path/"art.png")
        elif request.get("parent"):
            raise ValueError("Revision requires selected artwork.")
        if region is not None:
            if prior_path is None:raise ValueError("Protected edits require selected artwork.")
            x,y,w,h=valid_box(region,ref.size)
            request["correction"]+=" Change only the selected rectangle at approximate coordinates "+f"{x/ref.width:.2f},{y/ref.height:.2f} to {(x+w)/ref.width:.2f},{(y+h)/ref.height:.2f} (fractions of image width and height). Keep framing unchanged."
            request["region"]=None
            archive=ProtectedArchive(archive,ref,region)
        if request["engine"]==self.run_module.AUTO:
            request["preferred_engine"]=self.pref.preferred(self.home/"costume-preferences-41.json",request).get("engine")
        self.preview(request)
        from . import trained
        if request["engine"]==trained.ENGINE:
            return trained.run(source,ref,request,archive,self.root,emit,cancel)
        return self.run_module.run(source,ref,request,archive,self.root,emit,cancel)
    def prefer(self,meta):
        return self.pref.remember(self.home/"costume-preferences-41.json",meta)
    def local_ink(self,photo,path,meta,threshold):
        raw=read_image(path/"raw.png")
        ink=self.takes.finish(raw,threshold)
        n=ink.convert("L").histogram()[0]/(ink.width*ink.height)
        d=dict(meta,parent=meta["id"],mode="Stencil",threshold=threshold,
               operation="Local ink adjustment",ink_fraction=n,
               technical_warning="Check missing detail or heavy shadows." if not .01<=n<=.65 else "")
        return self.archive(photo).add(read_image(path/"source.png"),raw,None,d)
