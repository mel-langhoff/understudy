"""Host bridge: keep raw output and use existing optional CPU likeness mapper."""
from pathlib import Path
import json
from PIL import Image
from .engine import generate,proof

def run(source,root,settings,emit,cancel,face_lock=True,ink_mode="Original",*,generate_fn=generate,lock_fn=None,face_detail=70,proof_threshold=128,crop_analysis=None,manual_mask=None):
    from .progress16 import Meter
    meter=Meter(emit,face_lock and getattr(settings,"auto_detail",False))
    meter.send("Preparing photo",1)
    kwargs={"cancel":cancel}
    if crop_analysis is not None:kwargs["crop_analysis"]=crop_analysis
    if manual_mask is not None:kwargs["manual_mask"]=manual_mask
    folder=generate_fn(root,source,settings,meter.main,**kwargs)
    folder=Path(folder)
    report=json.loads((folder/"report.json").read_text("utf8"))
    raw=folder/"raw.png"
    if report.get("status")!="review":raise ValueError("Generated proof is blank or unusable; original Studio stencil unchanged.")
    selected=raw;face_report={"status":"disabled"}
    if cancel():raise InterruptedError("Cancelled; source and raw retained.")
    if face_lock:
        stage=folder/"face-check";stage.mkdir()
        # Compare the exact model-sized framed source, not the original
        # unframed photograph (which would misalign the landmarks).
        with Image.open(folder/"reference.png") as im:im.convert("RGB").save(stage/"source.png")
        try:
            if lock_fn is None:
                from ..likeness import lock as lock_fn
            candidate,face_report=lock_fn(root,stage,raw,meter.faces,cancel,True)
            candidate=Path(candidate)
            if face_report.get("status") in ("accepted","partial_review") and candidate.is_file():
                with Image.open(candidate) as im,Image.open(raw) as base:
                    if im.size!=base.size:raise ValueError("Correction canvas changed")
                selected=candidate
        except Exception as exc:
            if cancel() or isinstance(exc,InterruptedError):raise
            face_report={"status":"skipped","reason":str(exc)}
    if cancel():raise InterruptedError("Cancelled; no Studio changes.")
    if settings.portrait:
        from .expression202 import check_initial
        report["mouth_check"]=check_initial(folder,raw,face_report,settings.mouth_mode)
    detail={"status":"disabled"}
    if getattr(settings,"auto_detail",False) and face_lock:
        from .quality11 import attempt
        try:
            selected,detail=attempt(root,folder,selected,report,face_report,settings,meter.extra,cancel)
        except InterruptedError:raise
        except Exception as e:
            if cancel():raise InterruptedError("Cancelled")
            detail={"status":"skipped","reason":str(e)}
    if cancel():raise InterruptedError("Cancelled")
    report["correction"]=detail
    report["version"]="29.1" if settings.portrait29 else "27.0"
    report["face_detail27"]=face_detail
    report["face_lock27"]=face_lock
    report["art_pipeline"]="29.1 original Icon prompt + source-first portrait preparation" if settings.portrait29 else "25.0 prompts"
    with Image.open(selected) as im:
        meter.send("Finishing ink on CPU",95)
        if ink_mode=="Portrait fidelity":
            from .ink26 import finish
            report["ink26"]={}
            binary=finish(im,proof_threshold,settings.portrait,dict(report,folder=str(folder)),face_detail,report["ink26"])
        elif ink_mode=="Adaptive ink":
            from .ink23 import finish
            report["ink23"]={}
            binary=finish(im,proof_threshold,settings.portrait,dict(report,folder=str(folder)),face_detail,report["ink23"])
        elif ink_mode=="Intelligent ink":
            from .ink22 import finish
            report["ink22"]={}
            binary=finish(im,proof_threshold,settings.portrait,dict(report,folder=str(folder)),report["ink22"])
        else:
            from .finish20 import render
            binary=render(im,proof_threshold,ink_mode,settings.portrait,record=report,face_detail=face_detail)
        report["ink_finish"]=ink_mode
        binary.save(folder/"proof.png")
        if (folder/"prepared.png").is_file() and (folder/"source.png").is_file():
            from .engine import sheet
            with Image.open(folder/"source.png") as src,Image.open(folder/"prepared.png") as prep:
                sheet(src,im,binary,folder/"comparison.png",prep)
        count=binary.convert("L").histogram()[0]/(binary.width*binary.height)
    if not .005<count<.995:raise ValueError("Invalid finished proof; original Studio stencil unchanged.")
    report.update(status="complete",folder=str(folder),initial_raw=str(raw),raw=str(selected),proof=str(folder/"proof.png"),proof_ink=count,threshold=proof_threshold,likeness=face_report,likeness_review_required=True,preparation=report.get("foreground",{}),source_guidance=report.get("visual_style",{}))
    (folder/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    meter.send("Loading finished preview",99)
    return report
