"""Approved single-candidate execution using the already deployed Icon graph.
No provider billing actions. Remote job ID recorded before publishing READY.
"""
from pathlib import Path
from urllib.request import Request
import json, os, shutil, tempfile, time, uuid
from PIL import Image
from . import photo_core as photo, drive_worker as worker

DEFAULT={"edge":768,"seed":42,"steps":20,"denoise":.9,"cfg":1.5,"strength":1.0}
TERMINAL={"done","failed"}
PENDING={"prepared","publishing","queued","validating","rendering","uploading","unknown"}
ROOT_NAME="render-jobs"

def atomic(p,b):
    p=Path(p)
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:t=Path(f.name);f.write(b)
    try:os.replace(t,p)
    finally:t.unlink(missing_ok=True)
def state(folder,**values):
    f=Path(folder)/"receipt.json"
    old=json.loads(f.read_text()) if f.exists() else {}
    old.update(values);atomic(f,json.dumps(old,indent=2).encode());return old
def receipt(folder):
    return json.loads((Path(folder)/"receipt.json").read_text())
def job_root(backstage):return Path(backstage)/"output/director-greenroom"/ROOT_NAME
def jobs(backstage):
    root=job_root(backstage)
    if not root.is_dir():return []
    rows=[]
    for p in sorted(root.iterdir(),reverse=True):
        if p.is_dir() and (p/"receipt.json").is_file():
            try:rows.append((p,receipt(p)))
            except (ValueError,OSError):raise RuntimeError("An unreadable render receipt requires inspection: "+p.name)
    return rows
def active(backstage):
    return [(p,r) for p,r in jobs(backstage) if r.get("state") in PENDING]
def rclone():
    exe=shutil.which("rclone")
    if exe:return exe
    p=Path(os.environ.get("LOCALAPPDATA",""))/"Microsoft/WinGet/Links/rclone.exe"
    if p.is_file():return str(p)
    raise RuntimeError("rclone not found. Restart your shell after installation.")

def baseline(source,proof):
    """Only consider exact validated input workflow beside the selected matching proof."""
    if source is None or proof is None:return None
    src=Path(source).resolve();folder=Path(proof).resolve().parent
    if not src.is_file():return None
    for base in (folder,folder.parent):
        if base!=folder and not folder.name.startswith("cloud-"):continue
        try:
            if not any((base/n).is_file() and worker.digest((base/n).read_bytes())==worker.digest(src.read_bytes()) for n in ("source.png","prepared.png")):continue
            # The selected proof must belong to that baseline run, rather than an arbitrary PNG.
            if Path(proof).name!="proof.png":continue
            if not (folder/"raw.png").is_file():continue
            b=worker.bundle(base);g,ref,init=worker.unpack(b)
            x=g["14"]["inputs"]
            return {"folder":base,"bundle":b,"graph":g,"source_sha256":worker.digest(src.read_bytes()),"settings":{**{k:x[k] for k in ("seed","steps","denoise","cfg")},"edge":max(worker.png(ref)),"strength":g["60"]["inputs"]["strength"]}}
        except (ValueError,KeyError,OSError,TypeError):continue
    return None

def prepare(backstage,source,notes,threshold,mode,settings=None,base=None,raw=None):
    if mode not in ("cloud","local","proof"):raise ValueError("Invalid render mode")
    if not 1<=int(threshold)<=254:raise ValueError("Threshold must be 1–254")
    if not isinstance(notes,str) or len(notes)>10000:raise ValueError("Instructions exceed length limit")
    if source is None or not Path(source).is_file():raise ValueError("Choose an original photograph first.")
    if mode=="proof" and (raw is None or not Path(raw).is_file()):raise ValueError("Proof-only correction requires the raw artwork.")
    if mode!="proof" and active(backstage):raise RuntimeError("A previous Green Room render is unresolved. Refresh its receipt first; no duplicate submitted.")
    root=job_root(backstage);root.mkdir(parents=True,exist_ok=True)
    if mode=="proof":
        f=root/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:12]);f.mkdir()
        try:
            photo.read_photo(source).save(f/"source.png")
            # Preserve bytes of the raw artwork; CPU work changes proof only.
            shutil.copyfile(raw,f/"raw.png")
            photo.save_proof(f/"raw.png",threshold)
            state(f,state="done",mode=mode,threshold=int(threshold),notes=notes,raw_sha256=worker.digest((f/"raw.png").read_bytes()))
            return f
        except Exception:shutil.rmtree(f);raise
    if base:
        if worker.digest(Path(source).read_bytes())!=base["source_sha256"]:raise ValueError("Source changed after baseline inspection. Reattach before revising.")
        g,ref,init=worker.unpack(base["bundle"])
        if not notes.strip():raise ValueError("Write one specific revision instruction for the matched comparison.")
        g["4"]["inputs"]["text"] += "\nArtist-approved correction: "+notes.strip()
        worker.validate(g)
        f=root/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:12]);f.mkdir()
        try:
            photo.read_photo(source).save(f/"source.png")
            (f/"reference.png").write_bytes(ref);(f/"init.png").write_bytes(init)
            (f/"workflow.json").write_text(json.dumps(g,indent=2),encoding="utf8")
            worker.bundle(f)
        except Exception:shutil.rmtree(f);raise
    else:
        cfg=dict(DEFAULT if settings is None else settings)
        edge=int(cfg.pop("edge"))
        f=photo.stage(photo.read_photo(source),root,notes,edge,**cfg)
    j=uuid.uuid4().hex
    state(f,state="prepared",mode=mode,job_id=j,threshold=int(threshold),notes=notes,
          matched_baseline=str(base["folder"]) if base else None,
          settings=base["settings"] if base else (settings or DEFAULT))
    return f

def publish(folder,drive=None,emit=lambda _:None):
    f=Path(folder);r=receipt(f)
    if r["mode"]!="cloud" or r["state"]!="prepared":raise RuntimeError("Job already attempted. Refresh the recorded ID; do not resubmit.")
    j=r["job_id"];b=worker.bundle(f)
    # Drive protocol matches original worker. The receipt survives ambiguous failures.
    state(f,state="publishing")
    try:
        d=drive or worker.Drive(rclone())
        emit("Uploading request to private Google Drive…")
        d.put(j,"request.zip",b)
        if worker.digest(d.get(j,"request.zip"))!=worker.digest(b):raise RuntimeError("Upload hash mismatch")
        d.status(j,"queued");d.put(j,"READY",worker.digest(b).encode())
        state(f,state="queued")
    except Exception:
        state(f,state="unknown");raise
    return f

def refresh(folder,drive=None):
    f=Path(folder);r=receipt(f)
    if r["mode"]!="cloud":return r
    if r["state"]=="done" and (f/"proof.png").is_file():return r
    d=drive or worker.Drive(rclone());j=r["job_id"]
    s=json.loads(d.get(j,"status.json",16384));remote=s.get("state")
    if remote=="done":
        raw=worker.fetch(d,j,f);photo.save_proof(raw,r["threshold"])
        return state(f,state="done",raw_sha256=worker.digest(raw.read_bytes()))
    if remote=="failed":
        return state(f,state="failed",error=str(s.get("error","Worker failed"))[:250])
    if remote in ("queued","validating","rendering","uploading"):return state(f,state=remote)
    raise RuntimeError("Remote status unknown. No retry attempted.")

class LocalComfy(worker.Comfy):
    """Reuse the same validated graph and render logic, with a loopback-only endpoint."""
    def __init__(self,port):
        if port not in (8188,8189):raise ValueError("Choose the local ComfyUI port 8188 or 8189.")
        super().__init__();self.url="http://127.0.0.1:"+str(port)
    def call(self,p,b=None,raw=False):
        req=Request(self.url+p,data=json.dumps(b).encode() if b is not None else None,headers={"Content-Type":"application/json"})
        with self.op.open(req,timeout=30) as r:data=r.read(worker.MAX_IMAGE+1)
        if len(data)>worker.MAX_IMAGE:raise ValueError("Local ComfyUI response too large.")
        return data if raw else json.loads(data)

def local(folder,comfy_root,port=8188,emit=lambda _:None,client=None):
    f=Path(folder);r=receipt(f)
    if r["mode"]!="local" or r["state"]!="prepared":raise RuntimeError("Local job already attempted. Inspect its receipt before retrying.")
    root=Path(comfy_root)
    if not (root/"main.py").is_file() or not (root/"input").is_dir():raise ValueError("Choose the actual running local ComfyUI folder with main.py and input.")
    # Known model names and required nodes are verified by the existing worker logic before submit.
    g,ref,init=worker.unpack(worker.bundle(f));c=client or LocalComfy(port);j=r["job_id"]
    state(f,state="validating")
    def update(stage,**kw):state(f,state=stage,**kw);emit("Local ComfyUI · "+stage)
    try:
        raw,pid=c.render(j,g,ref,init,root,update,time.monotonic()+30*60)
        with (f/"raw.png").open("xb") as out:out.write(raw)
        photo.save_proof(f/"raw.png",r["threshold"])
        return state(f,state="done",prompt_id=pid,raw_sha256=worker.digest(raw))
    except Exception:
        state(f,state="unknown");raise

def abandon(folder):
    r=receipt(folder)
    if r["state"] in TERMINAL:return
    state(folder,state="failed",error="Artist marked unresolved job closed after manual review; this does not cancel a render.")
