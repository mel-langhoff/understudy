"""Single-user, single-worker Drive transport for the verified Icon graph."""
import argparse, hashlib, io, json, math, os, re, shutil, struct, subprocess, tempfile, time, uuid, zipfile
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
from urllib.parse import urlencode
ROOT="alphonse:Alphonse-Empire/CloudWorker/Jobs"
URL="http://127.0.0.1:8189"
ID=re.compile(r"[a-f0-9]{32}\Z")
HASH=re.compile(r"[a-f0-9]{64}\Z")
MAX_IMAGE=16*1024*1024
MAX_ZIP=34*1024*1024
CLASSES={"2":"CLIPLoader","3":"VAELoader","4":"CLIPTextEncode","14":"KSampler","8":"VAEDecode","16":"SaveImage","17":"ReferenceMultiLatent","54":"LoadImage","58":"CLIPTextEncode","59":"UNETLoader","60":"UnderstudyStrictLoraV2","61":"LoadImage","62":"VAEEncode"}
MODELS={"2":("clip_name","qwen3vl_4b_int8_convrot.safetensors"),"3":("vae_name","flux2-vae.safetensors"),"59":("unet_name","flux3-image-klein-base-int8-convrot.safetensors"),"60":("lora_name","understudy-icon-native-4c93a5c31840987e.safetensors")}
FIXED={"2":{"type":"flux3","device":"default"},"4":{"clip":["2",0]},"14":{"sampler_name":"euler","scheduler":"simple","model":["60",0],"positive":["17",0],"negative":["17",1],"latent_image":["62",0]},"8":{"samples":["14",0],"vae":["3",0]},"16":{"images":["8",0]},"17":{"resolution":"resize","positive":["4",0],"negative":["58",0],"vae":["3",0],"images.image0":["54",0]},"58":{"clip":["2",0]},"59":{"weight_dtype":"default"},"60":{"model":["59",0]},"62":{"pixels":["61",0],"vae":["3",0]}}
VARIABLE={"4":{"text"},"58":{"text"},"14":{"seed","steps","cfg","denoise"},"16":{"filename_prefix"},"17":{"resolution.megapixels"},"54":{"image"},"61":{"image"},"60":{"strength"}}
def digest(b):return hashlib.sha256(b).hexdigest()
def number(x,a,b):
    if type(x) not in (float,int) or not math.isfinite(x) or not a<=x<=b:raise ValueError("Graph control outside permitted range.")
def validate(g):
    if not isinstance(g,dict) or set(g)!=set(CLASSES):raise ValueError("Only the verified two-image Icon graph is supported in this release.")
    for n,cls in CLASSES.items():
        obj=g[n]
        if not isinstance(obj,dict) or obj.get("class_type")!=cls or not isinstance(obj.get("inputs"),dict):raise ValueError("Unexpected Icon node "+n)
        x=obj["inputs"];expected=dict(FIXED.get(n,{}))
        if n in MODELS:k,v=MODELS[n];expected[k]=v
        if set(x)!=set(expected)|VARIABLE.get(n,set()) or any(x.get(k)!=v for k,v in expected.items()):raise ValueError("Unexpected model or connection at node "+n)
    for n in ("4","58"):
        p=g[n]["inputs"]["text"]
        if not isinstance(p,str) or len(p)>12000:raise ValueError("Invalid prompt.")
    x=g["14"]["inputs"];number(x["seed"],0,2**63-1);number(x["steps"],1,40);number(x["cfg"],1,5);number(x["denoise"],0.1,1)
    if type(x["seed"])!=int or type(x["steps"])!=int:raise ValueError("Seed and steps must be integers.")
    number(g["60"]["inputs"]["strength"],0,1.5);number(g["17"]["inputs"]["resolution.megapixels"],0.1,1.5)
    return g
def png(data):
    if not 24<=len(data)<=MAX_IMAGE or data[:8]!=b"\x89PNG\r\n\x1a\n" or data[12:16]!=b"IHDR":raise ValueError("Expected a bounded PNG input.")
    w,h=struct.unpack(">II",data[16:24])
    if not 16<=w<=1536 or not 16<=h<=1536 or w*h>1536*1536:raise ValueError("PNG dimensions unsupported.")
    return w,h
def bundle(folder):
    folder=Path(folder)
    files={n:(folder/n).read_bytes() for n in ("workflow.json","reference.png","init.png")}
    validate(json.loads(files["workflow.json"]))
    if png(files["reference.png"])!=png(files["init.png"]):raise ValueError("Reference/initial image dimensions differ.")
    if len(files["workflow.json"])>64000:raise ValueError("Workflow too large.")
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in files.items():z.writestr(n,b)
    return buf.getvalue()
def unpack(data):
    if len(data)>MAX_ZIP:raise ValueError("Job archive too large.")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sorted(z.namelist())!=["init.png","reference.png","workflow.json"]:raise ValueError("Invalid job archive members.")
        if any(i.file_size>(MAX_IMAGE if i.filename.endswith(".png") else 64000) for i in z.infolist()):raise ValueError("Archive entries too large.")
        g=validate(json.loads(z.read("workflow.json")));a=z.read("reference.png");b=z.read("init.png")
        if png(a)!=png(b):raise ValueError("Reference/initial canvas differs.")
        return g,a,b
class Drive:
    def __init__(self,exe="rclone",root=ROOT):
        self.exe=exe;self.root=root
    def run(self,*args,timeout=180):
        p=subprocess.run([self.exe,*args],capture_output=True,timeout=timeout,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if p.returncode:raise RuntimeError("Drive operation failed: "+args[0]+" (exit "+str(p.returncode)+"). No automatic job retry.")
        return p.stdout
    def path(self,j,n=""):
        if not ID.fullmatch(j):raise ValueError("Invalid job ID.")
        return self.root+"/"+j+("/"+n if n else "")
    def list_jobs(self):
        self.run("mkdir",self.root)
        return sorted(x.rstrip("/") for x in self.run("lsf",self.root,"--dirs-only").decode().splitlines() if ID.fullmatch(x.rstrip("/")))
    def files(self,j):
        return set(self.run("lsf",self.path(j),"--files-only").decode().splitlines())
    def get(self,j,n,limit=MAX_ZIP):
        # Stat before downloading to enforce size bound.
        s=json.loads(self.run("lsjson",self.path(j,n),"--stat"))
        if not isinstance(s,dict) or not 0<=s.get("Size",-1)<=limit:raise ValueError("Remote file size outside bound.")
        b=self.run("cat",self.path(j,n))
        if len(b)>limit:raise ValueError("Remote file too large.")
        return b
    def put(self,j,n,b,immutable=True):
        with tempfile.NamedTemporaryFile(delete=False) as f:p=Path(f.name);f.write(b)
        try:self.run("copyto",str(p),self.path(j,n),*(["--immutable"] if immutable else []))
        finally:p.unlink(missing_ok=True)
    def status(self,j,state,**kw):
        self.put(j,"status.json",json.dumps({"state":state,"updated":time.time(),**kw}).encode(),False)
def submit(d,folder):
    b=bundle(folder);j=uuid.uuid4().hex
    d.put(j,"request.zip",b)
    # Publish READY last, only after verifying uploaded bytes.
    if digest(d.get(j,"request.zip"))!=digest(b):raise RuntimeError("Job upload not verified.")
    d.status(j,"queued")
    d.put(j,"READY",digest(b).encode())
    return j
def fetch(d,j,target):
    s=json.loads(d.get(j,"status.json",16384))
    if s.get("state")!="done":raise RuntimeError("Job not complete: "+str(s.get("state")))
    b=d.get(j,"raw.png",MAX_IMAGE)
    if digest(b)!=s.get("sha256"):raise RuntimeError("Result hash mismatch.")
    png(b);target=Path(target);target.mkdir(parents=True,exist_ok=True)
    f=target/"raw.png"
    if f.exists():
        if digest(f.read_bytes())!=digest(b):raise RuntimeError("Existing different result; not overwritten.")
    else:
        with f.open("xb") as out:out.write(b)
    return f
class Comfy:
    def __init__(self):self.op=build_opener(ProxyHandler({}))
    def call(self,p,b=None,raw=False):
        req=Request(URL+p,data=json.dumps(b).encode() if b is not None else None,headers={"Content-Type":"application/json"})
        with self.op.open(req,timeout=30) as r:data=r.read(MAX_IMAGE+1)
        if len(data)>MAX_IMAGE:raise ValueError("ComfyUI response too large.")
        return data if raw else json.loads(data)
    def idle(self):
        q=self.call("/queue");return not any(q.get(k) for k in ("queue_pending","queue_running"))
    def render(self,j,g,a,b,root,emit,deadline):
        if not self.idle():raise RuntimeError("ComfyUI is busy; no submission.")
        schema=self.call("/object_info")
        if not set(CLASSES.values())<=set(schema):raise RuntimeError("Required Icon nodes unavailable.")
        for nid,(k,v) in MODELS.items():
            spec=schema[CLASSES[nid]].get("input",{}).get("required",{}).get(k,[])
            if spec and isinstance(spec[0],list) and v not in spec[0]:raise RuntimeError("Missing model: "+v)
        inputs=Path(root)/"input";inputs.mkdir(exist_ok=True)
        for n,name,data in (("54","reference",a),("61","init",b)):
            file="drive-"+j+"-"+name+".png";f=inputs/file
            with f.open("xb") as out:out.write(data)
            g[n]["inputs"]["image"]=file
        g["16"]["inputs"]["filename_prefix"]="drive-"+j
        response=self.call("/prompt",{"prompt":g})
        pid=response["prompt_id"]
        if not isinstance(pid,str) or not re.fullmatch(r"[a-zA-Z0-9-]{8,80}",pid):raise RuntimeError("Unexpected submission response.")
        emit("rendering",prompt_id=pid)
        while time.monotonic()<deadline:
            h=self.call("/history/"+pid).get(pid)
            if h:
                images=h.get("outputs",{}).get("16",{}).get("images",[])
                if len(images)!=1:raise RuntimeError("ComfyUI returned no single saved result. Inspect local log.")
                item=images[0]
                if item.get("type")!="output" or not item.get("filename","").startswith("drive-"+j):raise RuntimeError("Unexpected output identity.")
                raw=self.call("/view?"+urlencode({k:item.get(k,"") for k in ("filename","subfolder","type")}),raw=True)
                if png(raw)!=png(a):raise RuntimeError("Output dimensions differ.")
                return raw,pid
            time.sleep(2)
        raise TimeoutError("Render outcome uncertain. Inspect ComfyUI before retrying.")
def process(d,j,comfy,root,deadline):
    files=d.files(j)
    if "READY" not in files or "STARTED" in files:return False
    # Single worker only. Drive markers are not an atomic cross-machine lock.
    if not comfy.idle():return False
    d.put(j,"STARTED",json.dumps({"at":time.time()}).encode())
    try:
        d.status(j,"validating")
        b=d.get(j,"request.zip")
        if digest(b)!=d.get(j,"READY",128).decode():raise ValueError("Request hash mismatch.")
        g,a,b=unpack(b)
        def emit(state,**kw):d.status(j,state,**kw);print(j,state,flush=True)
        raw,pid=comfy.render(j,g,a,b,root,emit,deadline)
        d.status(j,"uploading",prompt_id=pid)
        d.put(j,"raw.png",raw)
        if digest(d.get(j,"raw.png",MAX_IMAGE))!=digest(raw):raise RuntimeError("Result upload not verified.")
        d.status(j,"done",sha256=digest(raw),prompt_id=pid);print(j,"done",flush=True)
    except Exception as e:
        d.status(j,"failed",error=str(e)[:240]);print(j,"failed:",str(e)[:240],flush=True)
        raise
    return True
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--minutes",type=int,default=15);p.add_argument("--once",action="store_true");a=p.parse_args()
    if not 1<=a.minutes<=120:raise SystemExit("Choose 1–120 minutes.")
    if not (a.root/"main.py").is_file():raise SystemExit("Invalid ComfyUI runtime.")
    import fcntl
    lock=open(a.root/".drive-worker.lock","a")
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise SystemExit("Worker already running in this runtime.")
    d=Drive();c=Comfy();end=time.monotonic()+a.minutes*60
    print("Drive worker online. One worker only; closing worker does NOT stop GPU.",flush=True)
    idle=time.monotonic()
    while time.monotonic()<end:
        did=False
        for j in d.list_jobs():
            if time.monotonic()>=end:break
            if process(d,j,c,a.root,end):
                did=True;idle=time.monotonic()
                if a.once:return
        if a.once:return
        if not did and time.monotonic()-idle>300:print("Idle timeout; stop Pod if done.",flush=True);return
        time.sleep(5)
if __name__=="__main__":main()
