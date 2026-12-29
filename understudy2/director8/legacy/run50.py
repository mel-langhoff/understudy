"""One-take by default. Artist choices override AI. All artifacts retained."""
import json,time,uuid,shutil
from pathlib import Path
from PIL import Image
from . import contracts as c,quality,cache45
from .orchestrator import BASE,report,digest,write,sheet
from .bridge import normalize
MODES={"Rehearsal":512,"Main Act":1024,"Opening Night":1600}
PROTOCOL="director50-single-v1"
class Cancelled(Exception):pass

def run50(source,direction,bridge,local,output,adapter="",mode="Rehearsal",cancel=lambda:False,emit=lambda *a:None,benchmark=None,force_revisions=None,profile="portrait",planning=False,visual=True,specialists=(),seed=42,parent=None):
    if profile not in c.PROFILES:raise ValueError("Select a subject profile")
    if mode not in MODES:raise ValueError("Select a preview mode")
    if not 1<=len(direction.strip())<=1500:raise ValueError("Direction must contain 1–1500 characters")
    if adapter=="(active)":adapter=bridge.active_adapter()
    if adapter not in bridge.adapter_ids():raise ValueError("Unknown adapter")
    revisions=0 if force_revisions is None else int(force_revisions)
    if not 0<=revisions<=2 or not 0<=seed<2**63-2:raise ValueError("Invalid revision count or seed")
    if len(specialists)>3 or len(set(specialists))!=len(specialists):raise ValueError("Choose up to three distinct specialists")
    source=Path(source).resolve();output=Path(output).resolve();out=output/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
    start=time.monotonic();phase=0
    rec={"schema_version":1,"director_version":"5.0.0","status":"running","source_sha256":digest(source),"direction":direction,"mode":mode,
         "adapter":adapter,"adapter_identity":bridge.identity("flux",adapter),"protocol":PROTOCOL if profile=="portrait" and not planning and visual and not specialists and revisions==0 and seed==42 else PROTOCOL+"-custom","benchmark":benchmark,"profile":profile,
         "planning":planning,"visual":visual,"seed":seed,"parent":parent,"specialists":[],"attempts":[],"events":[],"recommended":None,"timings":[],"cache_hits":0}
    def event(stage,msg,n=None):
        nonlocal phase
        if n is not None:phase=max(phase,n)
        rec["events"].append(msg);rec["elapsed_seconds"]=round(time.monotonic()-start,2)
        write(out/"director.json",rec);emit(stage,msg,phase,5)
    def check():
        if cancel():raise Cancelled("Stopped at a safe stage boundary; completed takes retained.")
    def op(label,fn):
        check();t=time.monotonic()
        try:return fn()
        finally:rec["timings"].append({"operation":label,"seconds":round(time.monotonic()-t,3)})
    def rel(p):return Path(p).relative_to(out).as_posix()
    def ask(label,instructions,img,validator):
        raw=op(label,lambda:local.ask(instructions,img,c.GUIDANCE_SCHEMA if label=="plan" else c.REVIEW_SCHEMA))
        (out/(label+"-raw.txt")).write_text(raw,encoding="utf8");return validator(raw)
    try:
        event("setup","Checking source and local queue.")
        original=out/"source.png";normalize(source,original)
        with Image.open(original) as im:
            im.thumbnail((MODES[mode],MODES[mode]));im.save(out/"working.png")
        working=out/"working.png";rec["working_sha256"]=digest(working)
        with bridge.lock():
            check();local.require_idle()
            prompt=BASE+direction
            event("plan","Using your selected "+profile+" profile and artistic direction.",1)
            if planning:
                try:
                    model=op("discover-gemma",local.model);rec["model"]=model
                    pk=cache45.key(PROTOCOL,rec["working_sha256"],direction,profile,model.get("digest"))
                    cached=cache45.load(output/"cache50",pk) if model.get("digest") else None
                    if cached:g=c.guidance(json.dumps(cached));rec["cache_hits"]+=1
                    else:
                        # CPU planning, keep idle FLUX loaded if already present.
                        g=ask("plan","Write direct image-editing imperatives, maximum 60 words. Never describe a plan or future actions. Subject profile is "+profile+". Preserve exact composition. Artist's instruction: "+direction,working,c.guidance)
                        if model.get("digest"):cache45.save(output/"cache50",pk,g)
                    hint=g["prompt"].strip()
                    if len(hint.split())<=75 and not any(x in hint.lower() for x in ("i will","i'll","we will","here’s the plan","here's the plan","phase 1","based on the provided")):
                        prompt+=" | "+hint;rec["guidance"]=g
                    else:event("plan","Ignoring non-actionable AI guidance; using artist direction.")
                except (ValueError,RuntimeError,OSError) as e:
                    event("plan","Planning unavailable; using artist direction: "+str(e)[:200])
            event("specialists","Specialists are opt-in.",2)
            conditioning=working;maps={}
            available=bridge.inventory() if specialists else {}
            for engine in specialists:
                check()
                if engine not in available:raise ValueError("Specialist unavailable: "+engine)
                dest=out/("specialist-"+engine)
                ident=bridge.identity(engine);stored=output/"cache50"/cache45.key(PROTOCOL,engine,ident,rec["working_sha256"])
                cached=None
                if ident and (stored/"saved.json").is_file():
                    try:
                        saved=json.loads((stored/"saved.json").read_text("utf8"))
                        if digest(stored/"candidate.png")==saved["sha256"]:cached=saved
                    except (OSError,ValueError,KeyError):pass
                if cached:
                    dest.mkdir();p=dest/"candidate.png";shutil.copy2(stored/"candidate.png",p)
                    meta={"cached":True};rec["cache_hits"]+=1
                else:
                    p,meta=op(engine,lambda:bridge.run(engine,working,dest))
                    if ident:
                        stored.mkdir(parents=True,exist_ok=True);shutil.copy2(p,stored/"candidate.png");write(stored/"saved.json",{"sha256":digest(p)})
                rec["specialists"].append({"engine":engine,"image":rel(p),"details":meta})
                if engine=="birefnet":conditioning=p
                else:maps[engine]=p
            for i in range(revisions+1):
                check();local.release_gemma();local.require_idle()
                a={"number":i+1,"status":"running","seed":seed+i,"prompt":prompt,"candidates":[]};rec["attempts"].append(a)
                event("generate",f"FLUX take {i+1} (one server job).",3)
                try:
                    raw,meta=op("flux",lambda:bridge.run("flux",conditioning,out/f"take-{i+1}",dict(profile=profile,seed=seed+i,prompt=prompt[:4000],adapter=adapter or None,strength=1.0)))
                except Exception as exc:
                    a.update(status="failed",error=str(exc));rec["external_submission_uncertain"]=True;raise
                a["generation"]=meta
                def add(p,kind):
                    row={"kind":kind,"image":rel(p),"sha256":digest(p),"quality":quality.assess(p,working)}
                    row["status"]="rejected" if row["quality"]["errors"] else "pending_visual_review"
                    a["candidates"].append(row);return row
                event("screen","Checking native pixels; preserving raw artwork.")
                r=add(raw,"FLUX raw")
                # Always offer a strictly binary printable proof if raw is not binary.
                if r["quality"]["strict_bw"]<1:add(quality.proofs(raw,raw.parent),"Tonal proof")
                if maps:
                    try:
                        for p in bridge.hybrid(working,{**maps,"flux":raw},out/f"fusion-{i+1}"):add(p,"Experimental hybrid "+p.stem)
                    except Exception as e:event("screen","Hybrid not available: "+str(e)[:180])
                a["status"]="complete";report(out,rec);check()
                if meta.get("metadata",{}).get("partial_worker_error"):
                    rec["external_submission_uncertain"]=True
                    event("screen","Recovered completed image after worker error; inspect queue before another take.")
                    break
                survivors=[x for x in a["candidates"] if not x["quality"]["errors"]]
                # Binary first when available; AI sees the actual printable option.
                survivors.sort(key=lambda x:x["quality"]["strict_bw"],reverse=True)
                event("review","Visual critique of strongest technical candidate." if visual else "Manual review; no Gemma call.",4)
                if visual and survivors:
                    try:
                        local.free_comfy()
                        item=survivors[0]
                        board=sheet([("Original",working),("Candidate",out/item["image"])],out/f"review-{i+1}.png")
                        review=ask(f"review-{i+1}","Compare left source and right stencil. Rate facial/subject likeness, structure and engraving 0–5. Reject distorted expression, missing anatomy, invented details, coloring-book outlines or lost deliberate shadows. Give specific revision imperatives. Artist direction: "+direction,board,c.review)
                        item["review"]=review
                        item["status"]="accepted_for_artist_review" if quality.visual_pass(review) else "rejected"
                        if quality.visual_pass(review):rec["recommended"]=item["image"];break
                        prompt=BASE+direction+" | Revision: "+review["revision"]
                    except (ValueError,RuntimeError,OSError) as e:
                        event("review","Visual review unavailable: "+str(e)[:200]);break
                else:break
                check()
            rec["status"]="complete_manual_review"
            event("done" if rec["recommended"] else "rejected","Review ready; artist has final approval.",5)
    except Cancelled as e:rec["status"]="cancelled";event("cancelled",str(e))
    except Exception as e:rec["status"]="failed_or_partial";rec["error"]=str(e);event("failed",str(e))
    finally:
        if (out/"source.png").is_file():report(out,rec)
        else:write(out/"director.json",rec)
    return out,rec
