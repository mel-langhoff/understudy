"""Deterministic, source-bound tonal analysis of artist-approved independent SAM masks."""
from dataclasses import dataclass
from pathlib import Path
import hashlib, json, re
from PIL import Image, ImageOps, ImageFilter
import numpy as np

TASK = "Intervention 1.0 · Tonal Intelligence"
MATERIALS = ("Unspecified", "Denim / fabric", "Straw / weave", "Hair / fur", "Skin", "Glass / reflective", "Metal", "Other")
INTENTS = ("Observe only", "Predominantly light", "Predominantly dark", "Balanced / mixed")
MASK_NOTE = re.compile(r"Approved (mask-[012]\.png) SHA256 ([0-9a-f]{64})")
ID = re.compile(r"[0-9a-f]{32}")

def sha(data): return hashlib.sha256(data).hexdigest()
def file_bytes(path, limit=16*1024*1024):
    if not path.is_file() or path.stat().st_size>limit: raise ValueError("Missing or oversized evidence: "+path.name)
    return path.read_bytes()

@dataclass(frozen=True)
class Region:
    rid: str
    origin: str
    role: str
    label: str
    query: str
    filename: str
    image_sha: str
    mask_sha: str
    image_size: tuple
    model: str
    box: tuple
    def public(self):
        return {"run_id":self.rid,"origin_run":self.origin,"role":self.role,"label":self.label,"query":self.query,
                "filename":self.filename,"image_sha256":self.image_sha,"mask_sha256":self.mask_sha,
                "dimensions":list(self.image_size),"model":self.model,"box":list(self.box)}
    def caption(self):
        return f"{self.query or self.label} · {self.filename} · {self.rid[:8]}"

def region(journal,rid):
    if not ID.fullmatch(rid): raise ValueError("Invalid run ID")
    d=journal.detail(rid); run=d["run"]; plan=json.loads(run["plan"])
    if plan.get("task")!="SAM 2.1 segmentation" or run["state"]!="done" or run["decision"]!="approved":
        raise ValueError("Select an approved, completed SAM segmentation")
    note=MASK_NOTE.fullmatch(run["note"])
    if not note: raise ValueError("No exact approved mask receipt")
    filename,mask_sha=note.groups()
    role=plan["role"]
    if role not in ("source","candidate"): raise ValueError("Invalid role")
    origin=plan["origin_run"]
    if not ID.fullmatch(origin): raise ValueError("Invalid Florence origin")
    fd=journal.detail(origin); fp=json.loads(fd["run"]["plan"])
    idx=0 if role=="source" else 1
    if not any(a["model"]=="Florence-2 Large FT" and a["state"]=="done" for a in fd["attempts"]):
        raise ValueError("Original Florence inspection missing")
    evidence=plan["evidence"][0]; inspected=fp["evidence"][idx]
    if evidence["submitted_sha256"]!=inspected["submitted_sha256"] or evidence["dimensions"]!=inspected["dimensions"]:
        raise ValueError("Florence and SAM evidence mismatch")
    result=next((json.loads(a["output"]) for a in d["attempts"] if a["role"]=="Segmentation" and a["state"]=="done"),None)
    if not result or not any(r["filename"]==filename and r["sha256"]==mask_sha for r in result["candidates"]):
        raise ValueError("Approved mask absent from model result")
    return Region(rid,origin,role,str(plan["label"]),str(fp.get("query","")) if fp.get("florence_task")=="Locate named feature" else "",filename,evidence["submitted_sha256"],mask_sha,tuple(evidence["dimensions"]),plan["models"][0],tuple(plan["box"]))

def load(journal,r):
    from io import BytesIO
    if region(journal,r.rid)!=r: raise ValueError("Artist approval or recorded evidence changed; refresh")
    root=(journal.path.parent/"segmentation").resolve()
    folder=(root/r.rid).resolve()
    if folder.parent!=root: raise ValueError("Unsafe evidence location")
    image_path=(folder/"prepared-source.jpg").resolve(); mask_path=(folder/r.filename).resolve()
    if image_path.parent!=folder or mask_path.parent!=folder: raise ValueError("Evidence path outside run")
    ib=file_bytes(image_path); mb=file_bytes(mask_path)
    if sha(ib)!=r.image_sha or sha(mb)!=r.mask_sha: raise ValueError("Evidence bytes changed; rerun segmentation")
    with Image.open(BytesIO(ib)) as img:
        if img.size!=r.image_size or img.width*img.height>1024**2: raise ValueError("Invalid prepared image dimensions")
        im=img.convert("RGB")
    with Image.open(BytesIO(mb)) as mask:
        if mask.size!=im.size or mask.mode!="L" or set(mask.getdata())!={0,255}: raise ValueError("Invalid binary mask")
        m=mask.copy()
    return im,m

def catalog(journal):
    rows=[]; skipped=0
    for run in journal.list():
        if run["state"]!="done" or run["decision"]!="approved":continue
        try:
            if json.loads(run["plan"]).get("task")!="SAM 2.1 segmentation":continue
            rows.append(region(journal,run["id"]))
        except (ValueError,KeyError,IndexError,TypeError,RuntimeError): skipped+=1
    return rows,skipped

@dataclass(frozen=True)
class Plan:
    source: Region
    candidate: Region
    feature: str
    material: str
    intent: str
    confirmed: bool
    def public(self):
        return {"task":TASK,"location":"Local CPU","models":["Deterministic grayscale analysis"],
                "feature":self.feature,"material_artist_declared":self.material,"intent_artist_declared":self.intent,
                "correspondence_confirmed":self.confirmed,"source":self.source.public(),"candidate":self.candidate.public(),
                "thresholds":{"near_black_max":32,"near_white_min":223,"review_delta_points":20,"candidate_majority_pct":55},
                "measurement":"Pillow L (encoded RGB luminance proxy); independently masked prepared JPEGs; not physical reflectance"}
    def digest(self):return sha(json.dumps(self.public(),sort_keys=True,ensure_ascii=False).encode())

def propose(source,candidate,feature,material,intent,confirmed):
    if source.role!="source" or candidate.role!="candidate" or source.origin!=candidate.origin or source.rid==candidate.rid:
        raise ValueError("Select independent source and candidate masks from the same Florence inspection")
    if not confirmed: raise ValueError("Confirm the masks depict the same feature")
    if not 1<=len(feature.strip())<=120 or material not in MATERIALS or intent not in INTENTS:raise ValueError("Choose feature, material and tonal intent")
    return Plan(source,candidate,feature.strip(),material,intent,True)

def measure(im,mask):
    gray=np.asarray(im.convert("L"),dtype=np.uint8)
    m=np.asarray(mask)==255
    def stats(sel):
        a=gray[sel]
        if a.size<16:raise ValueError("Region has fewer than 16 selected pixels")
        q=np.percentile(a,[10,50,90]); hist=np.bincount(a,minlength=256)
        return {"pixels":int(a.size),"mean":round(float(a.mean()),2),"std":round(float(a.std()),2),
                "p10":round(float(q[0]),2),"median":round(float(q[1]),2),"p90":round(float(q[2]),2),
                "near_black_pct":round(float((a<=32).mean()*100),2),"near_white_pct":round(float((a>=223).mean()*100),2),
                "midtone_pct":round(float(((a>32)&(a<223)).mean()*100),2),
                "histogram_16":hist.reshape(16,16).sum(axis=1).tolist()}
    out=stats(m);out["coverage_pct"]=round(float(m.mean()*100),2)
    inner=np.asarray(mask.filter(ImageFilter.MinFilter(5)))==255
    out["interior"]=stats(inner) if inner.sum()>=16 else None
    return out

MATERIAL_GUIDANCE={
    "Unspecified":"Review whether the intended black/white masses support the actual form.",
    "Denim / fabric":"Preserve the garment's broad lit planes and use observed tapered fold shadows; retain seams selectively.",
    "Straw / weave":"Keep lit hat planes and brim separation; simplify weave rather than inventing texture.",
    "Hair / fur":"Retain observed flow and separated locks; preserve light masses where intended.",
    "Skin":"Preserve landmarks and lit facial planes; avoid uniform darkening or loss of expression.",
    "Glass / reflective":"Retain rim, silhouette and selected reflections; luminance alone cannot represent transparency.",
    "Metal":"Retain shape-defining highlights and dark reflections; material may require strong contrast.",
    "Other":"Use source-supported shape boundaries and selective tone changes."
}

def compare(plan,src,cand):
    d={k:round(cand[k]-src[k],2) for k in ("mean","median","near_black_pct","near_white_pct","midtone_pct","coverage_pct")}
    issue="No automatic tonal verdict"; severity="review"
    if plan.intent=="Predominantly light":
        if cand["near_black_pct"]>=55 and (d["near_black_pct"]>=20 or src["median"]>=150):
            issue="Possible light-to-dark exaggeration";severity="flag"
        elif cand["near_white_pct"]>=55:issue="Candidate predominantly near-white; inspect retained details"
        else:issue="Mixed candidate values; inspect intended white masses"
    elif plan.intent=="Predominantly dark":
        if cand["near_white_pct"]>=55 and (d["near_white_pct"]>=20 or src["median"]<=105):
            issue="Possible dark-to-light exaggeration";severity="flag"
        elif cand["near_black_pct"]>=55:issue="Candidate predominantly near-black; inspect internal openings"
        else:issue="Mixed candidate values; inspect intended dark masses"
    elif plan.intent=="Balanced / mixed":issue="Mixed treatment requested; review value distribution and forms"
    else:issue="Observe only; choose tonal intent before proposing a tonal correction"
    caveats=["Photo midtones and binary artwork are not directly equivalent. A mean shift alone is not a failure.",
             "No pixelwise registration: each mask uses its own image coordinates. Mask coverage is not a geometry or likeness score.",
             "Material and tonal intent are artist declarations, not model classifications. Review mask boundaries and image polarity.",
             "Source and candidate prepared JPEGs have maximum side 1024; percentages describe the measured region, not original-resolution pixels."]
    if abs(d["coverage_pct"])>15:caveats.append("Mask coverage differs by more than 15 percentage points; inspect crops/region correspondence.")
    for title,st in (("Source",src),("Candidate",cand)):
        inn=st["interior"]
        if inn is None:caveats.append(title+" region has little measurable interior after 2px erosion.")
        elif abs(st["near_black_pct"]-inn["near_black_pct"])>10 or abs(st["near_white_pct"]-inn["near_white_pct"])>10:
            caveats.append(title+" boundary exclusion changes near-black/white coverage by >10 points; inspect leakage.")
    action=MATERIAL_GUIDANCE[plan.material]
    if severity=="flag":
        action=("Review and lighten the selected candidate region; retain source-supported black contours and shadows. " if plan.intent=="Predominantly light" else
                "Review and restore selected dark masses; retain necessary white cuts and highlights. ")+action
    elif plan.intent=="Observe only":action="No requested correction. "+action
    else:action="Inspect the masks and value structure before choosing any correction. "+action
    return {"source":src,"candidate":cand,"delta_candidate_minus_source":d,"finding":issue,"severity":severity,
            "proposal":action,"caveats":caveats,"decision":"Advisory only; no art modified","polarity":"Black ink/dark artwork on white"}

def overlay(im,mask,color):
    # Tinted region, not a pixelwise disagreement map.
    return Image.composite(Image.blend(im,Image.new("RGB",im.size,color),.45),im,mask)

def execute(plan,approval,journal):
    if approval!=plan.digest():raise PermissionError("Approval missing or changed")
    if propose(plan.source,plan.candidate,plan.feature,plan.material,plan.intent,plan.confirmed)!=plan:raise ValueError("Invalid plan")
    source,sm=load(journal,plan.source);candidate,cm=load(journal,plan.candidate)
    rid=journal.begin(plan,approval);aid=journal.attempt(rid,"Tonal comparison","Deterministic grayscale analysis")
    try:
        report=compare(plan,measure(source,sm),measure(candidate,cm))
        report.update({"plan":plan.public(),"run_id":rid})
        dest=journal.path.parent/"intervention"/rid;dest.mkdir(parents=True,exist_ok=False)
        overlay(source,sm,"#8D45B5").save(dest/"source-overlay.png")
        overlay(candidate,cm,"#C4204C").save(dest/"candidate-overlay.png")
        report["artifacts"]={n:sha((dest/n).read_bytes()) for n in ("source-overlay.png","candidate-overlay.png")}
        report["artifact_folder"]=str(dest)
        (dest/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
        journal.result(aid,"done",json.dumps(report,ensure_ascii=False),metrics={"runtime":"CPU","source_pixels":report["source"]["pixels"],"candidate_pixels":report["candidate"]["pixels"]})
        journal.finish(rid,"done")
        return rid,report
    except Exception as e:
        journal.result(aid,"failed",error=str(e));journal.finish(rid,"failed");raise

def review(journal,plan,rid,report,decision):
    if decision not in ("approved","revise","rejected"):raise ValueError("Invalid artist decision")
    load(journal,plan.source);load(journal,plan.candidate)
    d=journal.detail(rid)
    if d["run"]["digest"]!=plan.digest() or d["run"]["state"]!="done" or not any(
        a["state"]=="done" and json.loads(a["output"])==report for a in d["attempts"]):raise ValueError("Report differs from journal")
    journal.decide(rid,decision,"Tonal comparison and correction proposal reviewed; no artwork edited.")
