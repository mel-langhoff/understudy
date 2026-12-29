"""Host bridge: keep raw output and use existing optional CPU likeness mapper."""
from pathlib import Path
import json
from PIL import Image
from .engine import generate,proof

def run(source,root,settings,emit,cancel,face_lock=True,*,generate_fn=generate,lock_fn=None):
    folder=generate_fn(root,source,settings,lambda msg:emit(msg,0,0),cancel=cancel)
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
            candidate,face_report=lock_fn(root,stage,raw,emit,cancel,True)
            candidate=Path(candidate)
            if face_report.get("status") in ("accepted","partial_review") and candidate.is_file():
                with Image.open(candidate) as im,Image.open(raw) as base:
                    if im.size!=base.size:raise ValueError("Correction canvas changed")
                selected=candidate
        except Exception as exc:
            if cancel() or isinstance(exc,InterruptedError):raise
            face_report={"status":"skipped","reason":str(exc)}
    if cancel():raise InterruptedError("Cancelled; no Studio changes.")
    with Image.open(selected) as im:
        if getattr(settings,"portrait",False):
            from .portrait import finish
            binary=finish(im)
        else:binary=proof(im)
        binary.save(folder/"proof.png")
        if (folder/"prepared.png").is_file() and (folder/"source.png").is_file():
            from .engine import sheet
            with Image.open(folder/"source.png") as src,Image.open(folder/"prepared.png") as prepared:
                sheet(src,im,binary,folder/"comparison.png",prepared)
        count=binary.convert("L").histogram()[0]/(binary.width*binary.height)
    if not .005<count<.995:raise ValueError("Invalid finished proof; original Studio stencil unchanged.")
    report.update(status="complete",folder=str(folder),initial_raw=str(raw),raw=str(selected),proof=str(folder/"proof.png"),proof_ink=count,threshold=128,likeness=face_report,likeness_review_required=True,preparation=report.get("foreground",{}),source_guidance=report.get("visual_style",{}))
    (folder/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    emit("Ready for artist review",1,1)
    return report
