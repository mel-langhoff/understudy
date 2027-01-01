"""Source-bound box extraction, approvals, isolated CPU runtime and journal."""
import hashlib, json, math, os, subprocess, tempfile, time, shutil
from dataclasses import dataclass
from pathlib import Path
from . import perception as core

MODELS = {"Base Plus": "sam2.1_hiera_base_plus.safetensors", "Large": "sam2.1_hiera_large.safetensors"}

def choices(output, images):
    rows = []
    if not isinstance(output, dict): return rows
    for entry in output.get("results", []):
        role = entry.get("role")
        idx = {"source": 0, "candidate": 1}.get(role)
        if idx is None or idx >= len(images) or images[idx] is None: continue
        w,h = images[idx].dimensions
        if entry.get("dimensions") != [w,h]: continue
        for part in entry.get("parsed", {}).values():
            if not isinstance(part, dict): continue
            labels = part.get("labels", [])
            for i, raw in enumerate(part.get("bboxes", [])):
                try:
                    if len(raw) != 4: continue
                    x1,y1,x2,y2 = map(float,raw)
                    if not all(map(math.isfinite,(x1,y1,x2,y2))): continue
                    box = (max(0,x1),max(0,y1),min(w,x2),min(h,y2))
                    if box[2]-box[0]<2 or box[3]-box[1]<2: continue
                    rows.append((role, str(labels[i])[:100] if i<len(labels) else "Detected feature", box, images[idx]))
                except (ValueError, TypeError): continue
    return rows

@dataclass(frozen=True)
class Plan:
    origin: str
    role: str
    label: str
    box: tuple
    evidence: object
    checkpoint: str
    python: str
    def public(self):
        return {"task":"SAM 2.1 segmentation","location":"Local CPU","models":[Path(self.checkpoint).name],
                "origin_run":self.origin,"role":self.role,"label":self.label,"box":self.box,
                "checkpoint":self.checkpoint,"interpreter":self.python,
                "evidence":[{"name":self.evidence.name,"submitted_sha256":self.evidence.submitted_sha256,"dimensions":self.evidence.dimensions}]}
    def digest(self):
        return hashlib.sha256(json.dumps(self.public(),sort_keys=True).encode()).hexdigest()

def run(plan, approval, journal, brain, backstage, cancel, emit):
    if approval != plan.digest() or hashlib.sha256(plan.evidence.data).hexdigest() != plan.evidence.submitted_sha256:
        raise PermissionError("Evidence or approval changed")
    if cancel.is_set(): raise RuntimeError("Cancelled")
    if not Path(plan.checkpoint).is_file() or Path(plan.checkpoint).name not in MODELS.values():
        raise FileNotFoundError("Choose the existing SAM 2.1 checkpoint folder")
    if not Path(plan.python).is_file(): raise FileNotFoundError("Select your working Florence Python interpreter")
    free = core.local_mem()
    needed = 5 if "base_plus" in plan.checkpoint else 8
    if free is not None and free < needed*1024**3:
        raise RuntimeError(f"Less than {needed} GiB free RAM. Close other loaded models or choose Base Plus.")
    origin = journal.detail(plan.origin)
    original = json.loads(origin["run"]["plan"])
    idx = 0 if plan.role=="source" else 1
    if original["evidence"][idx]["submitted_sha256"] != plan.evidence.submitted_sha256:
        raise PermissionError("Florence source hash differs")
    verified = False
    for a in origin["attempts"]:
        if a["state"]=="done" and a["model"]=="Florence-2 Large FT":
            for role,label,box,e in choices(json.loads(a["output"]), (plan.evidence,) if idx==0 else (None,plan.evidence)):
                if (role,label,box)==(plan.role,plan.label,plan.box): verified=True
    if not verified: raise PermissionError("Box not found in recorded Florence evidence")
    rid = journal.begin(plan,approval)
    aid = journal.attempt(rid,"Segmentation",Path(plan.checkpoint).name)
    dest = journal.path.parent / "segmentation" / rid
    try:
        with brain.job_guard(backstage):
            with tempfile.TemporaryDirectory(prefix="alphonse-sam-") as temp:
                t=Path(temp); (t/"image.jpg").write_bytes(plan.evidence.data)
                (t/"request.json").write_text(json.dumps({"checkpoint":plan.checkpoint,"image":str(t/"image.jpg"),"box":plan.box}),encoding="utf-8")
                env=os.environ.copy();env.update(CUDA_VISIBLE_DEVICES="",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")
                emit("SAM 2.1 loading on CPU. This may take several minutes.")
                with (t/"log.txt").open("wb") as log:
                    proc=subprocess.Popen([plan.python,str(Path(__file__).with_name("segmentation_worker.py")),str(t/"request.json"),str(t)],stdout=log,stderr=log,stdin=subprocess.DEVNULL,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                    deadline=time.monotonic()+900
                    try:
                        while proc.poll() is None:
                            if cancel.wait(.2): raise RuntimeError("Cancelled")
                            if time.monotonic()>deadline: raise TimeoutError("SAM exceeded 15-minute budget")
                        if proc.returncode:
                            raise RuntimeError("SAM worker failed; verify dependencies/checkpoint.\n"+(t/"log.txt").read_text(errors="replace")[-1800:])
                    finally:
                        if proc.poll() is None: proc.kill();proc.wait()
                if cancel.is_set(): raise RuntimeError("Cancelled")
                from PIL import Image
                result=json.loads((t/"result.json").read_text(encoding="utf-8"))
                if not 1<=len(result["candidates"])<=3: raise RuntimeError("Invalid candidate count")
                for row in result["candidates"]:
                    name=row["filename"]
                    if name not in ("mask-0.png","mask-1.png","mask-2.png"): raise RuntimeError("Invalid mask filename")
                    with Image.open(t/name) as im:
                        if im.size != tuple(plan.evidence.dimensions) or im.mode!="L" or set(im.getdata())!={0,255}: raise RuntimeError("Invalid binary mask")
                    row["sha256"]=hashlib.sha256((t/name).read_bytes()).hexdigest()
                dest.mkdir(parents=True,exist_ok=False)
                shutil.copy2(t/"image.jpg",dest/"prepared-source.jpg")
                for row in result["candidates"]: shutil.copy2(t/row["filename"],dest/row["filename"])
                result["folder"]=str(dest)
                (dest/"result.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
        journal.result(aid,"done",json.dumps(result),metrics={"runtime":"CPU","candidate_count":len(result["candidates"])})
        journal.finish(rid,"done")
        return rid,result
    except Exception as e:
        journal.result(aid,"cancelled" if cancel.is_set() else "failed",error=str(e))
        journal.finish(rid,"cancelled" if cancel.is_set() else "failed")
        raise
