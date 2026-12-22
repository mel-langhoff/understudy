"""Durable, serial generation queue. Sources and settings are immutable snapshots."""
import re, uuid, secrets, shutil
from pathlib import Path
from datetime import datetime, timezone
from .storage import home, read_json, write_json

def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

class Queue:
    def __init__(self, root=None):
        self.root = Path(root) if root is not None else home()/"generation-queue"
        self.root.mkdir(parents=True, exist_ok=True)

    def directory(self, job):
        if not isinstance(job,str) or not re.fullmatch(r"[a-f0-9]{32}",job):
            raise ValueError("Invalid job identifier.")
        return self.root/job

    def get(self, job):
        return read_json(self.directory(job)/"job.json")

    def save(self, job, **changes):
        record = dict(self.get(job), **changes, updated=now())
        write_json(self.directory(job)/"job.json", record)
        return record

    def add(self, image, name, request, worker="stencil"):
        if worker not in ("stencil","costume"):
            raise ValueError("Invalid queue options.")
        # Each take has its own seed, and reference files are copied into the job directory.
        job = uuid.uuid4().hex
        dest = self.directory(job)
        dest.mkdir()
        try:
            image.convert("RGB").save(dest/"source.png")
            req = dict(request)
            refs = []
            for i,path in enumerate(req.get("references",[])):
                from PIL import Image
                target = dest/f"reference_{i}.png"
                with Image.open(path) as im: im.convert("RGB").save(target)
                refs.append(str(target.resolve()))
            req["references"] = refs
            req["fixed_seed"] = int(req.get("fixed_seed",secrets.randbelow(2**31)))
            record = dict(id=job,name=name,request=req,worker=worker,status="queued",
                          created=now(),updated=now(),message="",prompt_id=None)
            write_json(dest/"job.json",record)
            return record
        except Exception:
            shutil.rmtree(dest,ignore_errors=True)
            raise

    def list(self):
        result=[]
        for p in self.root.glob("*/job.json"):
            try:
                r = self.get(p.parent.name)
                if r["id"] == p.parent.name: result.append(r)
            except (OSError,ValueError,KeyError,TypeError):
                continue
        return sorted(result,key=lambda r:(r["created"],r["id"]))

    def recover(self):
        # Do NOT re-submit unknown jobs after a crash: they may still be rendering.
        for r in self.list():
            if r["status"]=="running":
                status="complete" if (self.directory(r["id"])/"result.png").is_file() else "interrupted"
                self.save(r["id"],status=status,message="Recovered after restart; check ComfyUI history before retrying.")

    def retry(self, job):
        record=self.get(job)
        if record["status"] not in {"failed","cancelled","interrupted"}:
            raise ValueError("Only stopped jobs can be retried.")
        return self.save(job,status="queued",message="",prompt_id=None)

    def cancel(self, job):
        if self.get(job)["status"]!="queued":
            raise ValueError("Only pending queue jobs can be skipped here.")
        return self.save(job,status="cancelled",message="Skipped before submission.")

def recover_result(queue, job, comfy=None, fetch=None):
    """Retrieve an already-completed Comfy job without another GPU submission."""
    import urllib.request
    from urllib.parse import urlsplit, quote
    from PIL import Image
    from .models import COMFY
    from .review import evaluate
    row=queue.get(job)
    pid=row.get("prompt_id")
    if not pid or row["status"] not in ("interrupted","cancelled","failed"):
        raise ValueError("No recoverable submitted prompt for this job.")
    base=row.get("base_url") or "http://127.0.0.1:8188"
    u=urlsplit(base)
    if u.scheme!="http" or u.hostname not in ("127.0.0.1","localhost","::1") or u.username or u.password or u.query or u.fragment or u.path not in ("","/"):
        raise ValueError("Recovery supports the local ComfyUI server only.")
    def local_fetch(url):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs): return None
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(url,timeout=5) as f: return json.loads(f.read())
    data=(fetch or local_fetch)(base.rstrip("/")+"/history/"+quote(str(pid),safe=""))
    result=data.get(pid,{})
    if result.get("status",{}).get("status_str")!="success":
        raise ValueError("That prompt is not completed successfully in local history. It may still be running or have failed.")
    root=Path(comfy or COMFY)/"output"
    for info in result.get("outputs",{}).get("9",{}).get("images",[]):
        if info.get("type")!="output": continue
        candidate=(root/info.get("subfolder","")/info["filename"]).resolve()
        if not candidate.is_relative_to(root.resolve()) or not candidate.is_file():continue
        folder=queue.directory(job)
        with Image.open(candidate) as raw: image=raw.convert("RGB")
        temp=folder/"result.tmp.png";image.save(temp);temp.replace(folder/"result.png")
        with Image.open(folder/"source.png") as source: metrics=evaluate(image,source)
        return queue.save(job,status="complete",message="Recovered from existing ComfyUI history",review=metrics)
    raise ValueError("No local output was found for the completed prompt.")
