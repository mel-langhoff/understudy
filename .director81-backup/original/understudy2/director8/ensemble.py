"""Integrated Director 8.0 orchestration; explicit artist approval is final."""
import json,hashlib,time,uuid,os
from pathlib import Path
from contextlib import contextmanager
from PIL import Image,ImageOps
from .legacy import artistry,quality,contracts
from .legacy.academy import Academy
from .legacy.local import Local
from .legacy.bridge import Bridge
from .legacy.orchestrator import sheet
from .legacy.stage import status as stage_status
from .legacy.departments import makeup,casting_summary
from .native import Native,Cancelled,check,png,hash_bytes
from .mage_core import KLEIN,MAGE
from .refinement import compose,constrain,box_for,edit
FLUX="Existing FLUX / Education LoRA"
AUTO="Alphonse chooses"
COMPARE="Compare Klein + Mage"
ENGINES=(AUTO,MAGE,KLEIN,COMPARE,FLUX)
PROFILES=("portrait","animal","scene","general")
STRUCTURAL=("traditional","dexined","id-contour","id-sketch","id-anime","pidinet")
SPECIALISTS=("birefnet",*STRUCTURAL,"depth")
BASE="Create professional black ink stencil artwork. Preserve the source subject, expression, pose, proportions, and actual visible accessories and lettering. Never invent features. Use white negative space and selected black contours and shadows. "

def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def write(path,obj):
    path=Path(path);tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding="utf8");tmp.replace(path)
def load_image(path):
    with Image.open(path) as im:
        im=ImageOps.exif_transpose(im).convert("RGBA");white=Image.new("RGBA",im.size,"white");white.alpha_composite(im);return white.convert("RGB")
@contextmanager
def shared_lock(root):
    # Same lock file as recovered Backstage 2.0.2 benchmark runner; never a memory threshold.
    p=Path(root)/"output/backstage2/.running";p.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        with os.fdopen(fd,"w") as f:f.write(str(os.getpid()))
        yield
    finally:p.unlink(missing_ok=True)

def select(request,available,ranking=()):
    choice=request["engine"]
    if choice==COMPARE:
        if not all(x in available for x in (KLEIN,MAGE)):raise RuntimeError("Comparison requires both native graphs.")
        return [KLEIN,MAGE],"Matched sequential comparison"
    if choice!=AUTO:
        if choice not in available:raise RuntimeError("Selected engine unavailable: "+choice)
        return [choice],"Artist-selected engine"
    if request.get("adapter"):
        if FLUX not in available:raise RuntimeError("Registered legacy adapter requested but FLUX unavailable.")
        return [FLUX],"Artist-selected Education adapter"
    for row in ranking:
        if row["kind"] in available and row["matched"]>=3:return [row["kind"]],"Matched artist ratings (at least 3 paired photos)"
    order=[MAGE,KLEIN] if request.get("profile")=="animal" or request.get("revision") else [KLEIN,MAGE]
    for e in order:
        if e in available:return [e],"Heuristic: animal/revision prioritizes Mage; otherwise Klein. Not a measured ranking."
    if FLUX in available:return [FLUX],"Only legacy graph available"
    raise RuntimeError("No compatible generation engine found.")

def validate(r):
    if r.get("engine") not in ENGINES:raise ValueError("Choose an engine")
    if r.get("profile") not in PROFILES:raise ValueError("Choose a subject profile")
    if not isinstance(r.get("direction"),str) or not 1<=len(r["direction"].strip())<=1500:raise ValueError("Enter 1–1500 characters of artistic direction")
    if type(r.get("seed")) is not int or not 0<=r["seed"]<2**63-2:raise ValueError("Invalid seed")
    if type(r.get("edge")) is not int or r["edge"] not in (512,640,768,1024,1280):raise ValueError("Choose a supported target size")
    if r.get("adapter") and r["engine"] not in (FLUX,AUTO):raise ValueError("Legacy adapters cannot be used on native Klein or Mage")
    sp=r.get("specialists",[])
    if not isinstance(sp,list) or len(sp)>3 or len(set(sp))!=len(sp) or any(x not in SPECIALISTS for x in sp):raise ValueError("Choose up to three supported specialists")
    if r.get("revision") and sp:raise ValueError("Source-based specialist fusion is not aligned to a revised stencil. Disable specialists.")
    warnings=artistry.conflicts(r["direction"],r["profile"])
    if warnings and not r.get("confirm_conflict"):raise ValueError(" ".join(warnings)+" Confirm the subject first.")
    return r

def academy_path(root):return Path(root)/"output/director-academy/academy.sqlite3"
def shared_contract(r,ctx,shape):
    # Engine intentionally excluded; candidate kind includes raw/proof/engine.
    keys=("direction","profile","material","style","seed","edge","revision","edit_box","protect_box","specialists","adapter","planning","vision","binary")
    settings={k:r.get(k) for k in keys}
    settings["shape"]=shape
    # Scope to effective rules/doc snippets; no per-image hashes, so paired-source rankings can accumulate.
    settings["curriculum"]=ctx;settings["protocol"]="director8-v1"
    return hash_bytes(json.dumps(settings,sort_keys=True).encode())

def rank_engine(academy,contract,engines):
    # Use raw output feedback for apples-to-apples routing.
    ranked=academy.rankings(contract,[e+" raw" for e in engines])
    return [{**v,"kind":v["kind"].removesuffix(" raw")} for v in ranked]

def run(request,out,emit=lambda *a:None,cancel=lambda:False,native_factory=Native,bridge_factory=Bridge,local_factory=Local,lock_factory=shared_lock):
    r=validate(request);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    root=Path(r["backstage"]);comfy=root.parent/"ComfyUI_windows_portable/ComfyUI"
    source=load_image(r["source"]);base=load_image(r["base"]) if r.get("revision") else source
    for key in ("edit_box","protect_box"):
        if r.get(key):box_for(r[key],base.size)
    if (r.get("edit_box") or r.get("protect_box")) and not r.get("revision"):raise ValueError("Pixel protection requires an existing stencil.")
    source.save(out/"original.png");base.save(out/"reference.png")
    a=Academy(academy_path(root));ctx=a.context(r["direction"],r["material"],r["profile"],r["style"])
    contract=shared_contract(r,ctx,"aspect-preserved")
    record={"version":"8.0.0","status":"running","request":r,"source_sha256":hash_bytes(png(source)),"reference_sha256":hash_bytes(png(base)),"contract":contract,"curriculum":ctx,"candidates":[],"events":[],"specialists":[]}
    start=time.monotonic()
    def log(stage,msg,value=0,total=0):
        record["events"].append({"stage":stage,"message":msg})
        record["elapsed_seconds"]=round(time.monotonic()-start,3);write(out/"report.json",record);emit(stage,msg,value,total)
    def add(p,engine,kind,seconds,meta=None):
        p=Path(p);q=quality.assess(p,out/"reference.png")
        row={"path":p.relative_to(out).as_posix(),"engine":engine,"kind":kind,"sha256":digest(p),"quality":q,"seconds":round(seconds,3),"metadata":meta or {}}
        record["candidates"].append(row);write(out/"report.json",record)
        return row
    try:
        log("setup","Checking existing backend and curriculum.")
        if r.get("stage_status"):record["stage_manager"]=stage_status()
        if r.get("casting_registry"):record["casting_registry"]=casting_summary(r["casting_registry"])
        with lock_factory(root):
            check(cancel);local=local_factory();native=None
            try:native=native_factory(comfy)
            except Exception as e:log("setup","Native graph unavailable: "+str(e)[:300])
            available=[e for e in (KLEIN,MAGE) if native and native.available(e)]
            bridge=None
            if r["engine"]==FLUX or r.get("adapter") or r.get("specialists") or (r["engine"]==AUTO and not available):
                bridge=bridge_factory(root)
                if r.get("adapter") and r["adapter"] not in bridge.adapter_ids():raise ValueError("Education adapter ID not registered")
                available.append(FLUX)
            routing=rank_engine(a,contract,[e for e in available if e!=FLUX])
            chosen,why=select(r,available,routing);record["selection"]={"engines":chosen,"reason":why,"ranking":routing}
            log("cast",why)
            prompt=BASE+r["direction"]+artistry.rule_prompt(ctx)
            if r.get("revision"):
                prompt="Edit the supplied existing stencil, not a new photograph. Keep all unrequested features and composition unchanged. "+r["direction"]+artistry.rule_prompt(ctx)
            if r.get("planning"):
                check(cancel)
                try:
                    raw=local.ask("Provide direct bounded image-editing instructions. No invented accessories or new subjects. Artist direction: "+r["direction"]+artistry.review_context(ctx,r["direction"]),out/"reference.png",contracts.GUIDANCE_SCHEMA)
                    plan=contracts.guidance(raw);record["plan"]=plan
                    if artistry.review_conflicts(plan["prompt"]):log("plan","Ignoring conflicting AI guidance.")
                    else:prompt+=" | Optional artistic guidance: "+plan["prompt"]
                except Exception as e:log("plan","Local guidance unavailable; using artist instruction: "+str(e)[:250])
            maps={}
            conditioning=base
            if r.get("specialists"):
                for sp in r["specialists"]:
                    check(cancel)
                    if sp not in bridge.inventory():log("specialists","Unavailable: "+sp);continue
                    log("specialists","Running "+sp)
                    try:
                        p,meta=bridge.run(sp,out/"reference.png",out/("specialist-"+sp))
                        if sp=="birefnet":
                            conditioning=load_image(p)
                            if meta.get("mask"):
                                with Image.open(meta["mask"]) as im:maps[sp]=im.copy()
                        else:maps[sp]=load_image(p)
                        record["specialists"].append({"engine":sp,"path":str(p),"details":meta})
                    except Exception as e:log("specialists","Specialist failed: "+str(e)[:250])
            for i,engine in enumerate(chosen):
                check(cancel);local.release_gemma();local.require_idle()
                if i:local.free_comfy()
                log("generate",engine+" — generation",0,4 if engine!=FLUX else 0)
                t=time.monotonic();take=out/("take-"+str(i+1))
                if engine==FLUX:
                    take.mkdir();cond=take/"source.png";conditioning.save(cond)
                    p,meta=bridge.run("flux",cond,take/"legacy",dict(profile=r["profile"],seed=r["seed"],prompt=prompt[:4000],adapter=r.get("adapter") or None,strength=1.0))
                else:
                    p,meta=native.run(engine,conditioning,prompt[:4000],r["seed"],r["edge"],take,cancel,log,root/"output/director8-cache" if r.get("cache") else None)
                dt=time.monotonic()-t;check(cancel)
                generated=load_image(p)
                if r.get("revision"):
                    protected=constrain(base,generated,r.get("edit_box"),r.get("protect_box"))
                    protected.save(take/"protected.png");p=take/"protected.png"
                    # Raw donor stays on disk, but never offered as protected candidate.
                row=add(p,engine,engine+" raw",dt,meta)
                if row["quality"]["strict_bw"]<1:
                    proof=quality.proofs(p,take)
                    if r.get("revision"):constrain(base,load_image(proof),r.get("edit_box"),r.get("protect_box")).save(proof)
                    add(proof,engine,engine+" binary proof",dt)
                if maps and any(x in maps for x in STRUCTURAL):
                    try:
                        for fusion in compose(base,generated,maps,take/"fusion"):
                            add(fusion,engine,engine+" "+fusion.stem+" composite",dt)
                    except Exception as e:log("fusion","Fusion skipped: "+str(e)[:250])
                if meta.get("metadata",{}).get("partial_worker_error"):raise RuntimeError("Recovered legacy image with uncertain worker state; no further job submitted.")
            check(cancel)
            if r.get("vision"):
                local.free_comfy()
                for index,engine in enumerate(chosen):
                    check(cancel)
                    rows=[x for x in record["candidates"] if x["engine"]==engine and not x["quality"]["errors"]]
                    if not rows:continue
                    item=max(rows,key=lambda x:x["quality"]["strict_bw"])
                    try:
                        board=sheet([("Original",out/"original.png"),("Candidate",out/item["path"])],out/f"critique-{index}.png")
                        raw=local.ask("Compare original and candidate. Evaluate likeness, structural accuracy and engraving usability. "+artistry.review_context(ctx,r["direction"]),board,contracts.REVIEW_SCHEMA)
                        item["visual_review"]=contracts.review(raw)
                    except Exception as e:log("critique","Advisory critique unavailable: "+str(e)[:250])
            record["status"]="complete_manual_review";log("done","Select the take to apply. Artist approval required.",1,1)
    except Cancelled as e:record["status"]="cancelled";log("cancelled",str(e))
    except Exception as e:record["status"]="failed_or_partial";record["error"]=str(e);log("error",str(e))
    finally:record["elapsed_seconds"]=round(time.monotonic()-start,3);write(out/"report.json",record)
    return record

def rate(root,report,relative,score,note):
    row=next((x for x in report["candidates"] if x["path"]==relative),None)
    if not row:raise ValueError("Candidate not found")
    return Academy(academy_path(root)).feedback(report["source_sha256"],report["contract"],row["kind"],score,note,row["sha256"])


def run_makeup(r,out,emit,cancel,makeup_fn=makeup,lock_factory=shared_lock):
    out=Path(out);base=load_image(r["base"]);start=time.monotonic()
    record={"version":"8.0.0","status":"running","request":r,"source_sha256":hash_bytes(png(load_image(r["source"]))),"contract":hash_bytes(b"makeup-explicit-v1"),"candidates":[]}
    try:
        with lock_factory(r["backstage"]):
            check(cancel);emit("makeup","Running the installed Makeup Department face workflow.",0,0)
            path=makeup_fn(r["makeup_root"],r["source"],r["base"],r["donor"],r["faces"],out/"makeup")
            check(cancel)
            result=constrain(base,load_image(path),r.get("edit_box"),r.get("protect_box"));result.save(out/"makeup-protected.png")
            p=out/"makeup-protected.png"
            record["candidates"].append({"path":p.name,"kind":"Makeup face donor","engine":"Makeup","sha256":digest(p),"quality":quality.assess(p,r["base"]),"seconds":round(time.monotonic()-start,3)})
            record["status"]="complete_manual_review"
    except Cancelled as e:record.update(status="cancelled",error=str(e))
    except Exception as e:record.update(status="failed_or_partial",error=str(e))
    record["elapsed_seconds"]=round(time.monotonic()-start,3);write(out/"report.json",record);emit("done",record["status"],1,1);return record
