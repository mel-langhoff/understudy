"""Artist-selected multi-face repairs using the unchanged native winner graphs."""
import time
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageFilter, ImageChops
import numpy as np
from .ensemble import load_image, write, digest, shared_lock
from .native import Native, Cancelled, check, png, hash_bytes
from .mage_core import MAGE, KLEIN
from .legacy import quality
from .legacy.local import Local
from .refinement import box_for

GROUP_PROMPT = (
    "Create a refined pure black and white glass engraving stencil of the selected group. "
    "Preserve each person's individual facial geometry, natural asymmetry, age, expression, "
    "eye shapes, nose, jaw, cheek fullness, smile and teeth. Keep the exact relative positions, "
    "body proportions, poses, hands and overlapping silhouettes. Do not merge or duplicate people. "
    "Use delicate variable-width facial contours, open white facial planes and restrained black shadows. "
    "Simplify clothing and distracting surroundings; omit unrelated background people. "
    "Preserve actual accessories and readable lettering. No caricature or beautification, "
    "no gray washes, invented features or new objects."
)
FACE_PROMPT = (
    "Convert this photograph crop into pure black and white engraving artwork. "
    "This crop will be aligned back into a larger group stencil. Preserve exactly the original crop framing, "
    "head orientation, individual face geometry, age, eyes, nose, jaw, cheek fullness, "
    "natural asymmetry, smile and visible teeth. Do not zoom, reposition or reshape the face. "
    "Use delicate variable-width contours with restrained black shadow masses and open white facial planes. "
    "Do not caricature, beautify, add accessories, invent teeth or change expression. "
    "Keep the crop composition and aspect ratio. "
)

def intersects(a,b):
    x,y,w,h=a; X,Y,W,H=b
    return x<X+W and X<x+w and y<Y+H and Y<y+h

def validate_pairs(pairs,photo_size,base_size):
    if not isinstance(pairs,list) or not pairs:raise ValueError("Add at least one matched face pair.")
    result=[]
    for pair in pairs:
        if not isinstance(pair,dict):raise ValueError("Invalid face pair")
        s=box_for(pair.get("source"),photo_size); b=box_for(pair.get("target"),base_size)
        if min(*s[2:],*b[2:])<12:raise ValueError("Select the entire face, not a tiny feature.")
        ratio=(s[2]/s[3])/(b[2]/b[3])
        if not .8<=ratio<=1.25:raise ValueError("Face boxes have very different proportions. Redraw the target box to match the source face shape; avoiding facial stretching.")
        if any(intersects(b,p["target"]) for p in result):raise ValueError("Target face boxes overlap. Select smaller non-overlapping faces.")
        if any(intersects(s,p["source"]) for p in result):raise ValueError("Source face boxes overlap. Select each face once.")
        result.append({"source":s,"target":b})
    return result

def face_reference(photo,box,padding=.22):
    """Context outside the selected face with white padding at image edges.
    Return the exact selected-face coordinates within the crop."""
    x,y,w,h=box
    dx=max(1,round(w*padding));dy=max(1,round(h*padding))
    left,top,right,bottom=x-dx,y-dy,x+w+dx,y+h+dy
    crop=Image.new("RGB",(right-left,bottom-top),"white")
    bounds=(max(0,left),max(0,top),min(photo.width,right),min(photo.height,bottom))
    crop.paste(photo.crop(bounds),(bounds[0]-left,bounds[1]-top))
    return crop,(dx,dy,w,h)

def donor_face(donor,working_size,face_box):
    if abs((donor.width/donor.height)/(working_size[0]/working_size[1])-1)>.06:
        raise ValueError("Generated face crop changed aspect ratio; cannot align safely.")
    x,y,w,h=face_box
    # Scale the crop coordinates from the exact original crop, allowing node size rounding.
    sx=donor.width/working_size[0];sy=donor.height/working_size[1]
    return donor.crop((round(x*sx),round(y*sy),round((x+w)*sx),round((y+h)*sy)))

def patch_mask(size,feather):
    w,h=size
    if not 0<=feather<=25:raise ValueError("Feather must be 0–25 percent.")
    # Elliptical support bounds the repair. Blur is clipped to that support.
    support=Image.new("L",size,0);ImageDraw.Draw(support).ellipse((0,0,w-1,h-1),fill=255)
    if not feather:return support
    r=max(1,round(min(w,h)*feather/100))
    core=Image.new("L",size,0)
    inset=min(r,max(1,(min(w,h)-2)//4))
    ImageDraw.Draw(core).ellipse((inset,inset,w-1-inset,h-1-inset),fill=255)
    from PIL import ImageChops
    return ImageChops.multiply(core.filter(ImageFilter.GaussianBlur(r/2)),support)

def composite_face(base,donor,target,feather=8,binary=False,threshold=128):
    x,y,w,h=box_for(target,base.size)
    if not 0<=threshold<=255:raise ValueError("Invalid threshold")
    donor=donor.convert("RGB").resize((w,h),Image.Resampling.LANCZOS)
    mask=patch_mask((w,h),feather)
    if binary:
        # A hard two-tone mask prevents feathering from creating gray pixels.
        mask=mask.point(lambda p:255 if p>=128 else 0)
        donor=ImageOps.grayscale(donor).point(lambda p:0 if p<threshold else 255).convert("RGB")
    result=base.convert("RGB").copy()
    result.paste(donor,(x,y),mask)
    return result,mask

def run_portraits(r,out,emit=lambda *a:None,cancel=lambda:False,native_factory=Native,local_factory=Local,lock_factory=shared_lock,aligner=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);start=time.monotonic()
    rec={"version":"8.3.0","status":"running","request":r,"candidates":[],"faces":[],"events":[]}
    def log(stage,msg,value=0,total=0):
        rec["events"].append({"stage":stage,"message":msg})
        rec["elapsed_seconds"]=round(time.monotonic()-start,3);write(out/"report.json",rec);emit(stage,msg,value,total)
    def add(path,kind,meta=None):
        row=dict(path=path.relative_to(out).as_posix(),kind=kind,engine=r["engine"],
                 sha256=digest(path),quality=quality.assess(path,out/"reference.png"),
                 seconds=round(time.monotonic()-start,3),metadata=meta or {})
        # Latest successful repair first; earlier cumulative takes remain selectable.
        rec["candidates"].insert(0,row)
        write(out/"report.json",rec)
    try:
        log("setup","Checking the selected photograph and stencil.")
        if r.get("engine") not in (MAGE,KLEIN):raise ValueError("Choose Mage or Klein for face repair.")
        if type(r.get("seed")) is not int or not 0<=r["seed"]<2**63:raise ValueError("Invalid seed")
        if r.get("face_edge") not in (512,640,768,1024):raise ValueError("Unsupported face resolution")
        note=r.get("direction","")
        if not isinstance(note,str) or len(note)>1500:raise ValueError("Face direction must be at most 1500 characters.")
        feather=r.get("feather",8);threshold=r.get("threshold",128)
        if type(feather) is not int or not 0<=feather<=25 or type(threshold) is not int or not 0<=threshold<=255:raise ValueError("Invalid patch settings")
        photo=load_image(r["source"]);base=load_image(r["base"])
        pairs=validate_pairs(r["portrait_pairs"],photo.size,base.size)
        landmark=bool(r.get("landmark_root"))
        if landmark:
            from .makeup_link import proposed_pairs,command,align_face
            maps=out/"makeup-maps";proposals=proposed_pairs(maps)["pairs"]
            # Confirm selected pairs came from this specific mapping, not stale positions.
            for i,(selected,validated) in enumerate(zip(r["portrait_pairs"],pairs)):
                if not any(all(selected.get(k)==p[k] for k in ("source","target","source_index","base_index")) for p in proposals):
                    raise ValueError("Face pair is not a confirmed Makeup proposal.")
                validated.update(source_index=selected["source_index"],base_index=selected["base_index"])
            for im,name in ((photo,"source"),(base,"base")):
                mapped=load_image(maps/name/"source.png")
                if im.size!=mapped.size or ImageChops.difference(im,mapped).getbbox():raise ValueError("Photo or stencil changed since mapping.")
            if aligner is None:
                command(r["landmark_root"],"align")
                aligner=align_face
            used=Image.new("L",base.size,0)
        photo.save(out/"original.png");base.save(out/"reference.png")
        rec["source_sha256"]=hash_bytes(png(photo));rec["reference_sha256"]=hash_bytes(png(base))
        rec["contract"]=hash_bytes(b"director83-landmark-face-repair-v1" if landmark else b"director82-manual-face-repair-v1")
        root=Path(r["backstage"]);comfy=root.parent/"ComfyUI_windows_portable/ComfyUI"
        result=base.copy()
        with lock_factory(root):
            check(cancel);native=native_factory(comfy);local=local_factory()
            if not native.available(r["engine"]):raise RuntimeError("Selected native face engine unavailable. Start the existing ComfyUI.")
            for i,pair in enumerate(pairs):
                check(cancel);local.require_idle()
                n=i+1;log("face",f"Face {n}/{len(pairs)}: generating from original photo crop",i,len(pairs))
                folder=out/f"face-{n}";folder.mkdir()
                crop,face_box=face_reference(photo,pair["source"]);crop.save(folder/"source-crop.png")
                prompt=FACE_PROMPT+("Artist direction: "+note if note.strip() else "")
                def face_emit(stage,msg,value,total):
                    log(stage,f"Face {n}/{len(pairs)} · {msg}",value,total)
                path,meta=native.run(r["engine"],crop,prompt,r["seed"],r["face_edge"],folder/"native",cancel,face_emit,
                    root/"output/director8-cache" if r.get("cache") else None)
                check(cancel)
                donor=donor_face(load_image(path),crop.size,face_box);donor.save(folder/"donor-face.png")
                ink=float((np.asarray(donor.convert("L"))<128).mean())
                if not .005<ink<.995:raise ValueError(f"Face {n} donor is blank or nearly solid; previous repairs preserved.")
                if landmark:
                    log("makeup",f"Face {n}/{len(pairs)} · fitting donor landmarks to original photograph",i,len(pairs))
                    current=folder/"before.png";result.save(current)
                    candidate,mask,alignment=aligner(r["landmark_root"],maps,out/"original.png",out/"reference.png",path,
                        folder/"source-crop.png",face_box,pair,current,folder/"makeup",feather,r.get("binary",False),threshold,cancel)
                    check(cancel)
                    if ImageChops.multiply(mask,used).getbbox():raise ValueError("Face repair masks overlap. Earlier repairs preserved.")
                    used=ImageChops.lighter(used,mask);result=candidate
                else:
                    result,mask=composite_face(result,donor,pair["target"],feather,r.get("binary",False),threshold)
                    alignment="artist-matched rectangles; no automatic identity verification"
                mask.save(folder/"mask.png")
                saved=folder/"group-preview.png";result.save(saved)
                rec["faces"].append({"number":n,"source":pair["source"],"target":pair["target"],"crop_face":face_box,"native":meta,"donor_ink":ink,"alignment":alignment})
                add(saved,f"{'Makeup Chair' if landmark else 'Portrait repair'} {n}/{len(pairs)} · cumulative")
                log("face",f"Face {n}/{len(pairs)} saved. Artist review required.",n,len(pairs))
        rec["status"]="complete_manual_review";log("done","Group repairs ready. Review each take; apply only if satisfied.",1,1)
    except Cancelled as e:rec.update(status="cancelled",error=str(e));log("cancelled",str(e))
    except Exception as e:rec.update(status="failed_or_partial",error=str(e));log("error",str(e))
    finally:rec["elapsed_seconds"]=round(time.monotonic()-start,3);write(out/"report.json",rec)
    return rec
