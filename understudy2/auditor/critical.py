"""Conservative pixel checks and blind second-pass adjudication.
No coordinate-based identity claims; no automatic generation.
"""
from collections import Counter
import copy,re
from PIL import Image
import numpy as np
from . import evaluate,VERSION

def gray(image):
    rgba=image.convert("RGBA")
    white=Image.new("RGBA",rgba.size,"white")
    white.alpha_composite(rgba)
    return white.convert("L")

def fraction(mask):return round(float(np.mean(mask)),4) if mask.size else 0.0
def edges(a):
    # Finite differences in a common coordinate grid, not a learned feature metric.
    x=np.zeros(a.shape,bool);y=x.copy()
    x[:,1:]=np.abs(np.diff(a.astype("int16"),axis=1))>=24
    y[1:,:]=np.abs(np.diff(a.astype("int16"),axis=0))>=24
    return x|y
def nearby(a):
    z=np.pad(a,1);h,w=a.shape
    return np.logical_or.reduce([z[i:i+h,j:j+w] for i in range(3) for j in range(3)])
def image_metrics(source,raw,proof,box=None):
    """Inspect matching normalized windows. Grid alignment is not registration."""
    ims=[gray(i) for i in (source,raw,proof)]
    sizes=[i.size for i in ims]
    ratios=[w/h for w,h in sizes]
    if max(ratios)/min(ratios)>1.025:
        return {"status":"unavailable","reason":"Different image aspect ratios; positional comparisons withheld.","sizes":sizes}
    w,h=sizes[1]
    scale=min(1,768/max(w,h));w,h=max(1,round(w*scale)),max(1,round(h*scale))
    # Resample gray photo and raw; retain proof's binary edges with nearest.
    s,r,p=[np.asarray(im.resize((w,h),Image.Resampling.NEAREST if j==2 else Image.Resampling.BILINEAR)) for j,im in enumerate(ims)]
    if box is not None:
        if len(box)!=4 or not all(np.isfinite(v) for v in box) or not (0<=box[0]<box[2]<=1 and 0<=box[1]<box[3]<=1):raise ValueError("ROI must be four normalized coordinates x0 y0 x1 y1.")
        x0,y0,x1,y1=[round(v*(w if i%2==0 else h)) for i,v in enumerate(box)]
        if x1-x0<8 or y1-y0<8:raise ValueError("ROI too small; choose a larger region.")
        s,r,p=[a[y0:y1,x0:x1] for a in (s,r,p)]
    re_=edges(r);pe=edges(p)
    support=fraction(nearby(pe)[re_]) if re_.sum()>=20 else None
    # A possible loss is evidence of altered raster structure, not lost identity.
    flags=[]
    if support is not None and support<.65:flags.append("raw_to_proof_edge_support_low")
    source_fg=s<245
    def window(a,b,c):
        fg=a<245;coverage=fraction(fg)
        if coverage<.50:return None
        light=fraction(a[fg]>=140);dark=fraction(b[fg]<=70);proof_dark=fraction(c[fg]<=70)
        if light>=.65 and np.median(a[fg])>=153 and dark>=.48:
            return {"source_light_fraction":light,"source_light_cutoff":140,"source_median":round(float(np.median(a[fg])),1),"raw_dark_fraction":dark,"proof_dark_fraction":proof_dark,
                    "source_nonwhite_fraction":coverage,"kind":"possible_light_to_dark_shift"}
        return None
    tiles=[]
    if box:
        hit=window(s,r,p)
        if hit:tiles.append(dict(hit,box=list(box)))
    else:
        for j in range(8):
            for i in range(6):
                x0,x1=i*s.shape[1]//6,(i+1)*s.shape[1]//6
                y0,y1=j*s.shape[0]//8,(j+1)*s.shape[0]//8
                if x1-x0<8 or y1-y0<8:continue
                hit=window(s[y0:y1,x0:x1],r[y0:y1,x0:x1],p[y0:y1,x0:x1])
                if hit:tiles.append(dict(hit,box=[round(i/6,3),round(j/8,3),round((i+1)/6,3),round((j+1)/8,3)]))
    if tiles:flags.append("possible_light_to_dark_shift")
    return {"status":"measured","sizes":sizes,"window":list(box) if box else None,
            "source_dark_fraction":fraction(s<=70),"raw_dark_fraction":fraction(r<=70),
            "proof_dark_fraction":fraction(p<=70),"raw_edge_count":int(re_.sum()),"raw_edge_supported_by_proof":support,
            "proof_nonbinary_fraction":fraction((p!=0)&(p!=255)),"tonal_windows":tiles[:12],"tonal_window_count":len(tiles),"flags":flags,
            "limitation":"Normalized spatial windows only; no landmark registration or semantic segmentation. Flags are prompts for visual inspection, not verdicts."}

CHALLENGE=("Perform an independent skeptical audit. You are not told the previous verdicts. "
 "Compare the actual source, raw and proof pixels, not the requested direction. "
 "For light clothing explicitly inspect if broad areas are black instead of white; white mustaches must remain light. "
 "Check visible glass transparency, facial landmark placement, feature shapes and raw-to-proof loss. "
 "Black-and-white output cannot literally reproduce hair, eye or hat colors. "
 "Evidence must distinguish the images: use 'Raw: ...; Proof: ...' with concrete localized visible features, "
 "not a restatement of the inventory or generic praise. Mark uncertain if you cannot localize or compare. "
 "Pixel flags are spatial hypotheses only; they do not identify anatomical parts.")

def weak(row):
    e=str(row.get("evidence","")).lower()
    # Generic praise or repetition is insufficient for an affirmative pass.
    if not re.search(r"\braw\s*:",e) or not re.search(r"\bproof\s*:",e):return True
    clauses=re.split(r"\b(?:raw|proof)\s*:",e)[1:]
    if len(clauses)!=2 or any(len(re.findall(r"\b\w+\b",c))<4 for c in clauses):return True
    cues=r"\b(?:left|right|upper|lower|above|below|edge|rim|brim|crown|fold|shadow|silhouette|white|black|light|dark|curve|nose|eye|mouth|cheek|chin|hand|gap|opening|reflection|base|contour|ice|line|mass|shape|outline)\b"
    return any(not re.search(cues,c) for c in clauses)

def summarize_rows(rows):
    issues=[{"item":r["item"],"stage":r["cause"] if r["status"] in ("partial","fail") else "uncertain",
             "evidence":r["evidence"],"confidence":"high" if r["status"] in ("partial","fail") else "low"}
            for r in rows if r["status"]!="pass" and r["scope"]!="omitted_uncertain"]
    return {"version":VERSION,"kind":"provisional_ai_assessment","rows":rows,"issues":issues,
            "counts":dict(Counter(r["status"] for r in rows)),
            "coverage":sum(r["status"] in ("pass","partial","fail") for r in rows),"total":len(rows)}

def reconcile(first,second,metrics):
    """Agreement is still provisional. Disagreement/weak proof -> unresolved."""
    rows=[];b={r["item"]:r for r in second["rows"]} if second else {}
    for original in first["rows"]:
        r=copy.deepcopy(original);other=b.get(r["item"])
        if r["scope"]=="omitted_uncertain":rows.append(r);continue
        r["first_assessment"]={k:r.get(k) for k in ("raw","proof","status","cause","evidence","confidence")}
        r["second_assessment"]={k:other.get(k) for k in ("raw","proof","status","cause","evidence","confidence")} if other else None
        same=other is not None and all(r.get(k)==other.get(k) for k in ("raw","proof","cause","status")) and r["status"] in ("pass","partial","fail")
        # Every pass must be independently supported, not just an echoed verdict.
        strong=bool(other and not weak(other))
        caution=(r["status"]=="pass" and r["region"]=="clothing" and
            re.search(r"\b(?:light|white|pale)\b",str(r.get("fact","")),re.I) and
            "possible_light_to_dark_shift" in metrics.get("flags",[]))
        if caution:
            r.update(status="uncertain",raw="uncertain",proof="uncertain",confidence="low",cause="uncertain",
                     evidence="Possible light-to-dark spatial shift; manually inspect the light garment. Grid cannot identify the garment by itself.")
        elif not same or not strong:
            reason="Independent assessments disagree or are missing." if not same else "Second pass did not distinguish raw and proof with localized evidence."
            detail=(other or {}).get("evidence","")
            r.update(status="uncertain",raw="uncertain",proof="uncertain",confidence="low",cause="uncertain",evidence=reason+(" Second pass: "+detail if detail else ""))
        else:
            r.update(evidence=other["evidence"],assessment_origin="two_pass_ai")
        rows.append(r)
    report=summarize_rows(rows)
    report.update(pixel_checks=metrics,critical_pass="completed" if second else "unavailable",
                  first_counts=first["counts"],second_counts=second["counts"] if second else {},
                  caution="Two AI passes are not independent human verification; artist can record a specific disagreement.")
    return report

def audit(items,first_response,compiled,directed,source,raw,proof,ask_again,context):
    first=evaluate(items,first_response,compiled,directed)
    try:metrics=image_metrics(source,raw,proof)
    except Exception as exc:metrics={"status":"unavailable","reason":type(exc).__name__}
    # Always recheck; raw prompt and draft response are not given to second model.
    # Send only approved facts/scope and concise spatial signals, not book scenarios.
    check={"items":[{k:x[k] for k in ("id","region","fact","scope")} for x in context["items"]],
           "material":context.get("material","general"),"critical_audit":CHALLENGE,
           "pixel_hypotheses":{"flags":metrics.get("flags",[]),"tonal_windows":metrics.get("tonal_windows",[])[:5],
                               "raw_edge_supported_by_proof":metrics.get("raw_edge_supported_by_proof")}}
    try:
        response=ask_again(check)
        second=evaluate(items,response,compiled,directed)
        return reconcile(first,second,metrics)
    except Exception as exc:
        result=reconcile(first,None,metrics)
        result["second_pass_error"]=type(exc).__name__
        return result
