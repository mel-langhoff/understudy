"""Use existing Makeup positional geometry and at most one Mage donor.
No automatic matching across multiple people; no model downloads."""
import json, subprocess, os, time, math
from pathlib import Path
from PIL import Image

def single_pair(data):
    if data.get("source_count")!=1 or data.get("base_count")!=1 or data.get("rejected") or data.get("unmatched_source") or data.get("unmatched_base"):
        return None
    pairs=data.get("pairs",[])
    if len(pairs)!=1:return None
    p=pairs[0]
    if p.get("source_index")!=0 or p.get("base_index")!=0:return None
    geometry=p.get("geometry",{})
    try:
        rms=float(geometry["geometry_rms_face_width"])
        if not math.isfinite(rms) or rms<0:return None
    except (KeyError,ValueError,TypeError):return None
    return p

def improved(before,after):
    a=single_pair(before);b=single_pair(after)
    if not a or not b:return False
    g=a["geometry"];h=b["geometry"]
    old=float(g["geometry_rms_face_width"]);new=float(h["geometry_rms_face_width"])
    x=g.get("feature_rms_face_width",{});y=h.get("feature_rms_face_width",{})
    return bool(x) and x.keys()==y.keys() and new<=old-.015 and all(float(y[k])<=float(x[k])+.02 for k in x)

def locate(root):
    for p in [root]+sorted(p for p in root.iterdir() if p.is_dir()):
        if all((p/f).is_file() for f in (".venv/Scripts/python.exe","models/face_landmarker.task","makeup_department/face_workflow.py","makeup_department/landmarks/face_map.py")):return p
    raise FileNotFoundError("Existing Makeup Department landmark environment not found.")

def mapping(link,root,source,base,out,cancel):
    args=link.command(root,"map",source=source,base=base,out=out)
    with (out.parent/(out.name+".log")).open("wb") as log:
        p=subprocess.Popen(args,cwd=root,stdout=log,stderr=subprocess.STDOUT,env={**os.environ,"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1"},creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            deadline=time.monotonic()+180
            while p.poll() is None:
                if cancel():raise InterruptedError("Cancelled during landmark mapping.")
                if time.monotonic()>deadline:raise TimeoutError("Landmark mapping timed out.")
                time.sleep(.15)
        finally:
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired:p.kill();p.wait()
        if p.returncode:raise RuntimeError("Makeup mapping failed; see mapping log.")
    return link.proposed_pairs(out)

def repair(root,folder,raw,source,seed,edge,emit,cancel,enabled):
    report={"status":"disabled","note":"Likeness requires artist review."}
    if not enabled:return raw,report
    try:
        from ..director8 import makeup_link as link
        from ..director8.portrait import face_reference,validate_pairs,FACE_PROMPT
        from ..director8.native import Native
        from ..director8.legacy.local import Local
        root=Path(root);folder=Path(folder);makeup=locate(root)
        emit("Checking facial geometry with existing Makeup Department",0,0)
        maps=folder/"maps-before";before=mapping(link,makeup,folder/"source.png",raw,maps,cancel);report["before"]=before
        pair=single_pair(before)
        if not pair:return raw,{**report,"status":"skipped","reason":"No unique single-human-face match. Groups, animals and ambiguous faces are not automatically repaired."}
        if pair["geometry"].get("heuristic_status")!="review":return raw,{**report,"status":"not_needed","reason":"Landmark geometry within existing heuristic; not identity verification."}
        with Image.open(raw) as im:base_size=im.size
        validate_pairs([pair],source.size,base_size)
        native=Native(root/"ComfyUI_windows_portable/ComfyUI");engine="Mage-Flow-Edit Turbo"
        if not native.available(engine):return raw,{**report,"status":"skipped","reason":"Existing Mage engine unavailable."}
        if cancel():raise InterruptedError("Cancelled before repair.")
        local=Local();local.require_idle();local.free_comfy()
        crop,box=face_reference(source,pair["source"]);crop_path=folder/"face-crop.png";crop.save(crop_path)
        prompt=FACE_PROMPT+" Understudy Icon: tapered smooth contours, selective solid black shadows, white highlights, pure black and white, no hatching."
        donor,meta=native.run(engine,crop,prompt,seed,min(edge,512),folder/"mage",cancel,lambda stage,msg,n=0,t=0:emit("Face repair · "+msg,n,t))
        report["mage"]=meta
        if cancel():raise InterruptedError("Cancelled after repair generation.")
        repaired,mask,alignment=link.align_face(makeup,maps,folder/"source.png",raw,donor,crop_path,box,pair,raw,folder/"alignment",8,False,128,cancel)
        candidate=folder/"corrected.png";repaired.save(candidate)
        after=mapping(link,makeup,folder/"source.png",candidate,folder/"maps-after",cancel);report["after"]=after
        ink=repaired.convert("L").point(lambda x:255 if x<128 else 0).histogram()[255]/(repaired.width*repaired.height)
        if not .005<ink<.995 or not improved(before,after):
            return raw,{**report,"status":"rejected","reason":"Repair did not pass measurable geometry/ink safeguards."}
        return candidate,{**report,"status":"accepted","alignment":alignment,"note":"Geometry improved; artist approval still required."}
    except Exception as e:
        if cancel() or isinstance(e,InterruptedError):raise
        return raw,{**report,"status":"skipped","reason":str(e)}
