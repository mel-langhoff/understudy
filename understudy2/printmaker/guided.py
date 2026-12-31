"""Source-guided proof experiments. Manual zones, no learned segmentation.

Correction is a bounded, subtractive operation on an existing binary proof.
The source may support opening an overdarkened region, never inventing ink
or reconstructing a missing feature. Registration is artist-confirmed.
"""
from pathlib import Path
from datetime import datetime,timezone
import math,uuid,re,json
import numpy as np
from PIL import Image,ImageFilter
from . import (VERSION,gray,binary,resolve,load,digest,region_pixels,global_proof,
               threshold_value,measure,contact,regional_proof,tones)

MODES=("light-fabric","light-hat","face","white-hair","protect")
LEVELS=(("gentle",.45),("balanced",.70),("strong",.95))
REGIONAL_CAPS={"face":72,"white-hair":72,"light-hat":88,"light-fabric":96}

def parse_zone(values):
    if len(values)!=6:raise ValueError("Zone requires NAME X0 Y0 X1 Y1 MODE.")
    name,*coords,mode=values
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}",name):raise ValueError("Invalid zone name.")
    box=tuple(float(v) for v in coords)
    if not all(math.isfinite(v) for v in box) or not(0<=box[0]<box[2]<=1 and 0<=box[1]<box[3]<=1):
        raise ValueError("Zone coordinates must lie within 0–1.")
    if mode not in MODES:raise ValueError("Unknown zone mode: "+mode)
    return {"name":name,"box":box,"mode":mode}

def validate_zones(zones,size):
    if not 1<=len(zones)<=12:raise ValueError("Specify 1–12 manual zones.")
    out=[];seen=set()
    for z in zones:
        q=parse_zone([z["name"],*z["box"],z["mode"]]);p=region_pixels(q["box"],size)
        if q["name"] in seen:raise ValueError("Duplicate zone.")
        for old in out:
            a,b,A,B=old["pixels"];x,y,X,Y=p
            if max(a,x)<min(A,X) and max(b,y)<min(B,Y):raise ValueError("Zones must not overlap.")
        seen.add(q["name"]);out.append({**q,"pixels":p})
    if all(z["mode"]=="protect" for z in out):raise ValueError("At least one correction zone is needed.")
    return out

def smooth(a,radius):
    return np.asarray(Image.fromarray(np.clip(a,0,255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius)),dtype=np.float32)

def fields(source,raw):
    if source.size!=raw.size:raise ValueError("Same-size source and illustration required.")
    s=np.asarray(gray(source),dtype=np.float32);r=np.asarray(gray(raw),dtype=np.float32)
    # Suppress photo microtexture; use source tonal masses and only strong ridges.
    ss=smooth(s,2);rs=smooth(r,3)
    sr=np.maximum(0,smooth(ss,4)-ss)
    rr=np.maximum(0,rs-r)
    # Avoid source paper / cutout boundaries (rectangles are not actual masks).
    source_inside=np.asarray(Image.fromarray((s<245).astype(np.uint8)*255).filter(ImageFilter.MinFilter(5)))>0
    raw_inside=np.asarray(Image.fromarray((r<240).astype(np.uint8)*255).filter(ImageFilter.MinFilter(5)))>0
    return s,r,ss,rs,sr,rr,source_inside&raw_inside

def correct(source,raw,baseline,zones,level=.70,base=112,regional=False):
    if baseline.size!=raw.size or not math.isfinite(level) or not 0<=level<=1:raise ValueError("Invalid baseline dimensions or correction strength.")
    base=threshold_value(base)
    zones=validate_zones(zones,raw.size)
    s,r,ss,rs,sr,rr,inside=fields(source,raw)
    _,processed=tones(raw)
    p=np.asarray(baseline.convert("L"))
    if not np.all((p==0)|(p==255)):raise ValueError("Baseline must be binary.")
    out=p==0;support=np.zeros(out.shape,bool);review=[]
    for z in zones:
        x,y,X,Y=z["pixels"];sl=np.s_[y:Y,x:X];mode=z["mode"]
        prior=out[sl].copy()
        if mode=="protect":
            review.append({"name":z["name"],"mode":mode,"opened":0,"status":"protected"});continue
        target=ss[sl];valid=inside[sl]
        values=target[valid]
        if values.size<32:
            review.append({"name":z["name"],"mode":mode,"opened":0,"status":"insufficient_interior"});continue
        low,high=np.percentile(values,[20,85]);spread=max(45.,float(high-low))
        rel=np.clip((target-low)/spread,0,1)
        # These are conservative artistic hypotheses, not material detectors.
        # For faces use both regional relative light and an absolute floor;
        # for light surfaces prefer source absolute brightness.
        if mode=="face":
            light=np.clip((target-65)/100,0,1)*np.clip((rel-.10)/.70,0,1)
            gain=145.
        elif mode=="light-hat":
            light=np.clip((target-95)/100,0,1)*(.55+.45*rel);gain=180.
        elif mode=="white-hair":
            light=np.clip((target-85)/105,0,1)*(.55+.45*rel);gain=185.
        else:
            light=np.clip((target-120)/90,0,1)*(.65+.35*rel);gain=185.
        # Source must actually be lighter than generated broad tones. Suppress
        # opening at raw ridges and source-dark ridges to retain structure.
        mismatch=np.clip((target-rs[sl]-12)/65,0,1)
        ridge=np.maximum(np.clip(rr[sl]/32,0,1),np.clip(sr[sl]/15,0,1))
        h,w=prior.shape
        dx=np.minimum(np.arange(w)+.5,w-np.arange(w)-.5)
        dy=np.minimum(np.arange(h)+.5,h-np.arange(h)-.5)
        feather=np.clip(np.minimum(dy[:,None],dx[None,:])/6,0,1)
        evidence=valid & (light>=.25) & (mismatch>=.15)
        lift=level*gain*light*mismatch*(1-.85*ridge)*feather
        # Require raw or source tonal evidence; raw true black can be opened
        # only where the source has a sufficiently light, spatially coherent mass.
        cut=base+(min(base,REGIONAL_CAPS.get(mode,base))-base)*feather if regional else base
        opened=prior & evidence & (lift>0) & ((processed[sl]+lift)>=cut)
        out[sl]=prior & ~opened
        support[sl]=evidence
        review.append({"name":z["name"],"mode":mode,"opened":int(opened.sum()),
            "source_supported_candidates":int((evidence&prior).sum()),
            "deep_raw_black_opened":int((opened&(r[sl]<=35)).sum()),"source_p20":round(float(low),2),
            "source_p85":round(float(high),2),"status":"manual_review"})
    return binary(out),review,support

def guided(root,run,zones,confirm=False,base=112,regional=False):
    if not confirm:raise ValueError("Visually check that source and raw feature locations agree, then pass --confirm-alignment.")
    folder=resolve(root,run);paths,hashes,ims=load(folder)
    source,raw,saved=(ims[k] for k in ("reference","raw","proof"))
    zones=validate_zones(zones,raw.size)
    base=threshold_value(base);global_control=global_proof(raw,base)
    choices=[("saved-proof",saved,{"mode":"saved"}),("global-"+str(base),global_control,{"mode":"global","threshold":base})]
    baseline=global_control;control_name="global-"+str(base)
    if regional:
        region_thresholds=[{"name":z["name"],"box":z["box"],"threshold":min(base,REGIONAL_CAPS.get(z["mode"],base))} for z in zones]
        baseline=regional_proof(raw,region_thresholds,base,feather=6)
        control_name="regional-control"
        choices.append((control_name,baseline,{"mode":"regional","base":base,"feather":6,"regions":region_thresholds}))
    summary={}
    for name,level in LEVELS:
        proof,details,_=correct(source,raw,baseline,zones,level,base,regional)
        key="guided-"+name;choices.append((key,proof,{"mode":"source_guided_subtractive","strength":level,"base":base,"regional_base":regional}))
        summary[key]=details
    report={"version":VERSION,"run":run,"input_sha256":hashes,"input_files":{k:str(v) for k,v in paths.items()},
        "zones":zones,"alignment":"artist_confirmed_not_registered","approval":"not_reviewed","automatic_gpu_jobs":0,
        "baseline":control_name,"candidates":{},
        "limitations":"Source-guided brightness hypotheses in manually selected rectangles, not segmentation or landmark reconstruction. Registration is not measured. Output only opens black from the control; does not add strokes. Visual acceptance required."}
    control=np.asarray(baseline.convert("L"))
    for name,im,params in choices:
        p=np.asarray(im.convert("L"))
        m=measure(source,raw,im,saved,zones)
        m.update(opened_vs_control=int(((control==0)&(p==255)).sum()),added_vs_control=int(((control==255)&(p==0)).sum()))
        report["candidates"][name]={"parameters":params,"measurements":m,"zone_corrections":summary.get(name,[])}
    if any(digest(p)!=hashes[k] for k,p in paths.items()):raise ValueError("Input changed during experiment.")
    out=folder/"printmaker"/(datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")+"-guided-"+uuid.uuid4().hex[:8])
    if not out.parent.resolve().is_relative_to(folder):raise ValueError("Unsafe output location.")
    out.mkdir(parents=True,exist_ok=False)
    for name,im,_ in choices:im.save(out/(name+".png"))
    contact([("Source reference",source),("Raw illustration",raw)]+[(name,im) for name,im,_ in choices],out/"comparison.png")
    report["output"]=str(out);(out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    return report
