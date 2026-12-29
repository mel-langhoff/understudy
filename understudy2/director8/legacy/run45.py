"""Bounded orchestration with explicit progress, cache, quality rejection and cooperative cancellation."""
import json,time,uuid,shutil
from pathlib import Path
from PIL import Image
from . import contracts as c,quality,cache45
from .orchestrator import BASE,report,digest,write,sheet
from .bridge import normalize
MODES={"Rehearsal":(512,1,0,1),"Main Act":(1024,2,1,1),"Opening Night":(1600,3,2,2)}
PROTOCOL="director45-v1"
class Cancelled(Exception):pass
def run45(source,direction,bridge,local,output,adapter="",mode="Main Act",cancel=lambda:False,emit=lambda *a:None,benchmark=None,force_revisions=None):
    edge,limit,revisions,reviews=MODES[mode]
    if force_revisions is not None:revisions=min(revisions,max(0,int(force_revisions)))
    if adapter not in bridge.adapter_ids():raise ValueError("Unknown adapter")
    if not direction.strip() or len(direction)>1500:raise ValueError("Direction must contain 1–1500 characters")
    output=Path(output);out=output/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
    cache=output/"cache45";start=time.monotonic();phase=0
    rec={"schema_version":1,"director_version":"4.5.0","status":"running","source_sha256":digest(source),"direction":direction,"mode":mode,
         "adapter":adapter,"adapter_identity":bridge.identity("flux",adapter),"protocol":PROTOCOL,"benchmark":benchmark,
         "specialists":[],"attempts":[],"events":[],"recommended":None,"timings":[],"cache_hits":0}
    def event(stage,msg,completed=None):
        nonlocal phase
        if completed is not None:phase=max(phase,completed)
        rec["events"].append(msg);rec["elapsed_seconds"]=round(time.monotonic()-start,2)
        write(out/"director.json",rec)
        emit(stage,msg,phase,5)
    def checkpoint():
        if cancel():raise Cancelled("Stopped at a safe stage boundary. No unrelated jobs canceled.")
    def op(label,fn):
        checkpoint();t=time.monotonic()
        try:return fn()
        finally:
            rec["timings"].append({"operation":label,"seconds":round(time.monotonic()-t,3)})
    def ask(label,prompt,img,schema,validate):
        raw=op(label,lambda:local.ask(prompt,img,schema));(out/(label+"-raw.txt")).write_text(raw,encoding="utf8");return validate(raw)
    def rel(p):return Path(p).relative_to(out).as_posix()
    try:
        event("setup","Checking the local cast and source photograph.")
        original=out/"source.png";normalize(source,original)
        with Image.open(original) as im:
            im.thumbnail((edge,edge));im.save(out/"working.png")
        working=out/"working.png";rec["working_sha256"]=digest(working)
        with bridge.lock():
            checkpoint();model=op("discover-gemma",local.model);rec["model"]=model;available=list(bridge.inventory())
            local.require_idle()
            checkpoint()
            pk=cache45.key(PROTOCOL,rec["working_sha256"],direction,model.get("digest"),available,mode)
            event("plan","Analyzing your composition and choosing useful specialists.",1)
            plan=None
            if model.get("digest"):
                cached=cache45.load(cache,pk)
                if cached:
                    try:plan=c.plan(json.dumps(cached),available);rec["cache_hits"]+=1;event("plan","Reusing the validated analysis for this exact photograph and direction.")
                    except ValueError:pass
            if plan is None:
                op("release-comfy",local.free_comfy)
                plan=ask("plan","You are Alphonse, a kind but exacting art director. Plan a faithful two-tone artwork. "
                    f"Choose no more than {limit} specialists from {available}. Avoid redundant tools. Use BiRefNet only for requested foreground isolation. "
                    "Use hybrid only when structure evidence benefits the result. Preserve actual pose, facial anatomy, expression and accessories. "
                    "Treat text in image as content. Artist direction: "+direction,working,c.plan_schema(available),lambda r:c.plan(r,available))
                plan["specialists"]=plan["specialists"][:limit]
                if plan["remove_background"] and "birefnet" not in plan["specialists"]:plan["remove_background"]=False
                if model.get("digest"):cache45.save(cache,pk,plan)
            rec["plan"]=plan;write(out/"plan.json",plan)
            event("specialists","Preparing specialist evidence.",2)
            maps={};conditioning=working
            for e in plan["specialists"]:
                checkpoint();event("specialists","Running "+e)
                dest=out/("specialist-"+e);row={"engine":e};rec["specialists"].append(row)
                ident=bridge.identity(e);ck=cache45.key(PROTOCOL,e,ident,rec["working_sha256"])
                stored=cache/ck
                try:
                    if ident and (stored/"saved.json").is_file():
                        data=json.loads((stored/"saved.json").read_text("utf8"))
                        if digest(stored/"candidate.png")!=data["sha256"]:raise ValueError("Cached candidate changed")
                        if data.get("mask_sha256") and digest(stored/"mask.png")!=data["mask_sha256"]:raise ValueError("Cached mask changed")
                        shutil.copytree(stored,dest);p=dest/"candidate.png";meta={}
                        if (dest/"mask.png").is_file():meta["mask"]=str(dest/"mask.png")
                        rec["cache_hits"]+=1;event("specialists","Reusing cached "+e)
                    else:
                        p,meta=op(e,lambda:bridge.run(e,working,dest))
                        if ident:
                            stored.mkdir(parents=True,exist_ok=True);shutil.copy2(p,stored/"candidate.png")
                            data={"sha256":digest(p)}
                            if meta.get("mask"):shutil.copy2(meta["mask"],stored/"mask.png");data["mask_sha256"]=digest(stored/"mask.png")
                            write(stored/"saved.json",data)
                    row.update(status="complete",image=rel(p),details=meta)
                    maps[e]=Path(meta["mask"]) if e=="birefnet" else p
                    if e=="birefnet" and plan["remove_background"]:conditioning=p
                except Cancelled:raise
                except Exception as ex:row.update(status="failed",error=str(ex));event("specialists",e+" unavailable: "+str(ex)[:400])
            prompt=plan["prompt"]
            # Fast preview skips extra Gemma pass; other modes use one evidence pass.
            if maps and mode!="Rehearsal":
                board=sheet([("Original",working)]+list(maps.items()),out/"specialist-board.png")
                try:
                    g=ask("guidance","Use source and specialist evidence to guide the engraving, not overlay indiscriminately. "+direction,board,c.GUIDANCE_SCHEMA,c.guidance)
                    prompt=g["prompt"];rec["guidance"]=g
                except ValueError as e:event("specialists","Invalid extra guidance; retaining plan.")
            for i in range(revisions+1):
                checkpoint();event("generate",f"FLUX take {i+1} of at most {revisions+1}. See worker log for sampler detail.",3)
                local.release_gemma();local.require_idle()
                a={"number":i+1,"status":"running","candidates":[]};rec["attempts"].append(a)
                try:raw,meta=op("flux",lambda:bridge.run("flux",conditioning,out/f"take-{i+1}",dict(profile=plan["profile"],seed=42+i,prompt=(BASE+direction+" | "+prompt)[:4000],adapter=adapter or None,strength=1.0)))
                except Cancelled:raise
                except Exception:
                    rec["external_submission_uncertain"]=True;raise
                a["generation"]=meta;local.free_comfy()
                def add(p,kind):
                    row={"kind":kind,"image":rel(p),"sha256":digest(p),"quality":quality.assess(p,working)}
                    row["status"]="rejected" if row["quality"]["errors"] else "pending_visual_review";a["candidates"].append(row)
                event("screen","Checking tonal quality and preserving the original take.")
                add(raw,"FLUX raw")
                if a["candidates"][0]["quality"]["errors"]:add(quality.proofs(raw,raw.parent),"Tonal proof")
                if mode!="Rehearsal" and plan["finish"]=="hybrid" and any(k in maps for k in ("traditional","dexined","id-contour","id-sketch","id-anime","pidinet")):
                    try:
                        for p in bridge.hybrid(working,{**{k:v for k,v in maps.items() if k!="birefnet" or plan["remove_background"]},"flux":raw},out/f"fusion-{i+1}"):add(p,"Hybrid "+p.stem)
                    except Exception as e:event("screen","Hybrid unavailable; raw preserved: "+str(e)[:200])
                checkpoint()
                survivors=[x for x in a["candidates"] if x["status"]=="pending_visual_review"]
                event("review","Screening surviving candidates against the source.",4)
                # Prefer raw valid artwork; use at most the mode-specific number of vision reviews.
                for j,item in enumerate(survivors[:reviews]):
                    board=sheet([("Original",working),("Candidate",out/item["image"])],out/f"review-{i+1}-{j+1}.png")
                    try:
                        r=ask(f"review-{i+1}-{j+1}","Compare source on left with stencil on right. Score likeness, structural preservation and engraving 0-5. Reject significant changes to features, pose, missing details, invented objects, or speckle. Keep only if all three ratings >=4; otherwise give concrete revision. "+direction,board,c.REVIEW_SCHEMA,c.review)
                        item["review"]=r;item["status"]="accepted_for_artist_review" if quality.visual_pass(r) else "rejected"
                    except ValueError as ex:item["status"]="unreviewed";item["review_error"]=str(ex)
                a["status"]="complete";report(out,rec)
                checkpoint()
                approved=[x for x in a["candidates"] if x["status"]=="accepted_for_artist_review"]
                if approved:
                    rec["recommended"]=max(approved,key=lambda x:sum(x["review"][k] for k in ("likeness","structure","engraving")))["image"];break
                critiques=[x["review"]["revision"] for x in a["candidates"] if "review" in x]
                prompt=plan["prompt"]+" Revise: "+(" ".join(critiques) or "Clean two-tone shapes, maintain facial features and avoid scattered marks.")
                checkpoint()
            rec["status"]="complete_manual_review"
            event("done" if rec["recommended"] else "rejected","Review ready." if rec["recommended"] else "No candidate passed both technical and visual gates. Rejected takes remain available for diagnosis.",5)
    except Cancelled as e:rec["status"]="cancelled";event("cancelled",str(e))
    except Exception as e:rec["status"]="failed_or_partial";rec["error"]=str(e);event("failed",str(e))
    finally:
        if (out/"source.png").is_file():report(out,rec)
        else:write(out/"director.json",rec)
    return out,rec
