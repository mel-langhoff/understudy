"""One-photo Icon checkpoint route. No style guide, landmark start, or prompt stacking."""
from pathlib import Path
from dataclasses import replace, asdict
import json
import numpy as np
from . import engine, direction33 as d33
from . import direction30 as old

BASE_PROMPT = ("Understudy Icon black and white portrait engraving of the supplied photograph. "
               "Faithful likeness and pose. Bold flowing solid black shapes, smooth tapered white highlights, "
               "clean contours and white background. No hatching, stippling or gray.")
def concise(value,limit):
    s=" ".join(value.split())
    if len(s)<=limit:return s
    part=s[:limit-1]
    return (part.rsplit(" ",1)[0] if " " in part else part).rstrip(",;:.")+"."

def prompt(plan=None):
    if not plan:return BASE_PROMPT
    # Actual visual evidence, not the generic direction summary. Bounded and optional.
    cues=[]
    for item in plan.get("observations",[])[:4]:
        if isinstance(item,str) and item.strip():
            cue=concise(item,72).rstrip(".;")
            if cue and cue not in cues:cues.append(cue)
    return BASE_PROMPT+(" Photo cues: "+"; ".join(cues)+"." if cues else "")

def settings(host, text=BASE_PROMPT):
    # Only explicitly visible sampling values cross the boundary.
    s=engine.Settings(edge=host.edge,seed=host.seed,denoise=host.denoise,cfg=host.cfg,
        strength=host.strength,steps=host.steps,remove_background=False,auto_frame=False,
        visual_style=False,portrait=False,portrait_guide="",auto_detail=False,all_six=False,
        art17="",landscape=False,subject18="",mouth_mode="auto",crop_mode="legacy",
        crop_box=None,manual_mask_sha="",portrait29=False,prompt_text=text)
    s.validate()
    return s

def validate_workflow(g,s):
    expected_nodes={"2","3","4","14","8","16","17","54","58","59","60","61","62"}
    if set(g)!=expected_nodes:raise ValueError("Unexpected additional workflow nodes")
    v=g["17"]["inputs"]
    if {x for x in v if x.startswith("images.")}!={"images.image0"} or v["images.image0"]!=["54",0]:
        raise ValueError("Expected one photographic reference")
    if g["4"]["inputs"]["text"]!=s.prompt_text:raise ValueError("Prompt stacking detected")
    if g["60"]["class_type"]!="UnderstudyStrictLoraV2" or g["60"]["inputs"]!={"model":["59",0],"lora_name":d33.ICON[0],"strength":s.strength}:
        raise ValueError("Wrong Icon adapter or strength")
    if g["59"]["inputs"]["unet_name"]!=engine.MODEL:raise ValueError("Unexpected base")
    sampler=g["14"]["inputs"]
    if sampler["model"]!=["60",0] or sampler["latent_image"]!=["62",0] or g["62"]["inputs"]["pixels"]!=["61",0]:
        raise ValueError("Unexpected sampler model or initialization")
    for key in ("seed","steps","cfg","denoise"):
        if sampler[key]!=getattr(s,key):raise ValueError("Unexpected sampler setting "+key)

def stats(raw,proof):
    a=np.asarray(raw.convert("L"));b=np.asarray(proof.convert("L"))
    return {"ink_fraction":float((b==0).mean()),"raw_midtone_fraction":float(((a>35)&(a<220)).mean()),
            "binary":bool(np.isin(b,[0,255]).all()),"identity_verified":False}

class Session:
    def __init__(self,root,photo,host_settings,*,threshold=128,face_detail=70,material="glass",
                 generator=engine.generate,call=old.brain.request,lock_fn=None):
        self.root=Path(root).resolve();self.backstage=self.root/"backstage"
        if not self.backstage.is_dir():raise ValueError("Backstage missing")
        self.photo=photo.convert("RGB").copy();self.settings=settings(host_settings)
        self.threshold=threshold;self.face_detail=face_detail;self.material=material
        self.generator=generator;self.call=call;self.lock_fn=lock_fn
        self.started=False;self.folder=None;self.raw=None;self.corrected=None;self.makeup_tried=False
        self.plan=None;self.review=None;self.report=None;self.hashes={}
        self.data={"version":"34.0","source_sha256":old.hashes(self.photo),
            "pipeline":"one photo + neutral photo latent + dedicated Icon LoRA",
            "excluded":["style reference","landmark start","portrait prompt stacking","ink directions","automatic Makeup","automatic redraw"],"approved":None}
    def save(self):
        if self.folder:old.atomic(self.folder/"unchained34.json",self.data)
    def generate(self,directed,emit,cancel):
        if self.started:raise ValueError("One generation per window. Open a new Icon 34 window for another take.")
        old.stop(cancel)
        if directed:
            emit("Alphonse · reading source (optional CPU vision)")
            knowledge=old.academy(self.backstage,self.material)
            ctx={"material":self.material,"academy_rules":[r["body"] for r in knowledge["rules"]],
                 "artist_rules":old.brain.settings()["rules"][-10:],
                 "instruction":"Prioritize up to four compact, visible likeness cues; technique is already handled by the Icon checkpoint."}
            self.plan=old.ask(self.backstage,"plan",ctx,[("original source",self.photo)],cancel,self.call)
            self.data["plan"]=self.plan
        else:self.plan=None
        self.settings=replace(self.settings,prompt_text=prompt(self.plan))
        self.data.update(directed=bool(directed),settings=asdict(self.settings),prompt=self.settings.prompt_text)
        old.stop(cancel)
        self.started=True
        # Worker-local checkpoint override, existing strict verifier and GPU lifecycle.
        emit("Icon 34 · direct checkpoint, no landmark or style guidance")
        with d33.icon_adapter():
            folder=self.generator(self.root,self.photo.copy(),self.settings,emit,cancel=cancel)
        folder=Path(folder).resolve()
        if folder.parent!=(self.backstage/"output/icon-gold-studio").resolve():raise ValueError("Unexpected run folder")
        r=json.loads((folder/"report.json").read_text("utf8"))
        if r.get("model")!=d33.expected() or r.get("status") not in ("review","review_failed_blank_or_solid"):
            raise ValueError("Unverified direct Icon result")
        wf=json.loads((folder/"workflow.json").read_text("utf8"));validate_workflow(wf,self.settings)
        ref,init=engine.prepare(self.photo,self.settings.edge)
        for file,expect in (("source.png",self.photo),("prepared.png",self.photo),("reference.png",ref),("init.png",init)):
            if old.hashes(old.rgb(folder/file))!=old.hashes(expect):raise ValueError("Unexpected preparation: "+file)
        raw=old.rgb(folder/"raw.png")
        if raw.size!=ref.size:raise ValueError("Unexpected raw dimensions")
        self.folder=folder;self.report=r;self.raw=raw;self.hashes["original"]=old.hashes(raw)
        self.data.update(raw_sha256=self.hashes["original"],model=r["model"],status="generated",
                         raw_metrics=stats(raw,engine.proof(raw,self.threshold)))
        self.save()
        return True
    def get(self,variant):
        if variant=="original" and self.raw is not None:return self.raw
        if variant=="makeup" and self.corrected is not None:return self.corrected
        raise ValueError("Selected artwork not available")
    def proof(self,variant,threshold):
        return engine.proof(self.get(variant),threshold)
    def verify_pixels(self,variant):
        path=self.folder/("raw.png" if variant=="original" else "unchained-makeup.png")
        if old.hashes(old.rgb(path))!=self.hashes[variant] or old.hashes(self.get(variant))!=self.hashes[variant]:
            raise ValueError("Artwork changed on disk")
        return path
    def makeup(self,emit,cancel):
        if not self.raw or self.makeup_tried:raise ValueError("Makeup is one optional post-generation attempt")
        self.makeup_tried=True
        rawpath=self.verify_pixels("original")
        stage=self.folder/"face-check34";stage.mkdir()
        old.rgb(self.folder/"reference.png").save(stage/"source.png")
        # Never give an optional correction process the original file as its working input.
        working=stage/"raw-input.png";old.rgb(rawpath).save(working)
        if self.lock_fn is None:
            from ..likeness import lock
            fn=lock
        else:fn=self.lock_fn
        try:
            # Uses the same lock and checks for other active local jobs.
            with old.brain.job_guard(self.backstage,self.call):
                old.stop(cancel)
                candidate,report=fn(self.root,stage,working,emit,cancel,True)
                old.stop(cancel)
            if report.get("status") in ("accepted","partial_review"):
                candidate=Path(candidate).resolve()
                if not candidate.is_relative_to(stage.resolve()):raise ValueError("Unexpected Makeup path")
                im=old.rgb(candidate)
                if im.size!=self.raw.size:raise ValueError("Makeup changed canvas")
                if old.hashes(im)!=self.hashes["original"]:
                    im.save(self.folder/"unchained-makeup.png");self.corrected=im;self.hashes["makeup"]=old.hashes(im)
            self.verify_pixels("original")
            self.data["makeup"]=report
        except Exception as exc:
            self.data["makeup"]={"status":"failed","reason":str(exc)}
            raise
        finally:self.save()
        return self.corrected is not None
    def critique(self,variant,threshold,emit,cancel):
        self.verify_pixels(variant)
        raw=self.get(variant);proof=self.proof(variant,threshold)
        emit("Alphonse · comparing raw illustration and binary proof")
        ctx={"material":self.material,"actual_prompt":self.settings.prompt_text,
             "metrics":stats(raw,proof),"variant":variant,"threshold":threshold,
             "instruction":"Distinguish missing Icon design in raw from details lost in binary. Recommend changes only; do not approve or run a new job."}
        self.review=old.ask(self.backstage,"review",ctx,[("original photograph",self.photo),
                    ("illustration",raw),("binary proof",proof)],cancel,self.call)
        self.data.setdefault("reviews",[]).append(dict(variant=variant,threshold=threshold,result=self.review))
        self.save();return self.review
    def choose(self,variant,threshold):
        path=self.verify_pixels(variant);im=self.get(variant);proof=self.proof(variant,threshold)
        m=stats(im,proof)
        if not .005<m["ink_fraction"]<.995:raise ValueError("Blank or solid binary proof; try a different threshold.")
        p=self.folder/f"unchained-{variant}-proof-{threshold}.png";proof.save(p)
        r=dict(self.report,status="complete",version="34.0",art_pipeline="Icon Unchained 34",folder=str(self.folder),
            initial_raw=str(self.folder/"raw.png"),raw=str(path),proof=str(p),threshold=threshold,ink_finish="Original",
            proof_ink=m["ink_fraction"],face_detail27=self.face_detail,face_lock27=variant=="makeup",
            likeness=self.data.get("makeup",{"status":"disabled"}) if variant=="makeup" else {"status":"disabled"},
            likeness_review_required=True,correction={"status":"disabled"})
        # Existing 33 proof contract also handles 34; no change to the Gold UI.
        r["direction33_proof"]={"path":str(p),"proof_sha256":old.hashes(proof),"raw_sha256":self.hashes[variant],
             "threshold":threshold,"mode":"Original","face_detail":self.face_detail}
        self.data["approved"]={"variant":variant,"threshold":threshold,"proof":str(p)}
        self.save();old.atomic(self.folder/"report.json",r)
        return r,im.copy()
