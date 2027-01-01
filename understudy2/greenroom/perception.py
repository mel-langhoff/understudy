"""Approved perception plans; local Florence subprocess + verified vision endpoints."""
from __future__ import annotations
from . import orchestration as orch
from . import orchestration_registry as reg
from . import web_research as web
from pathlib import Path
from dataclasses import dataclass
from contextlib import closing
import base64,hashlib,http.client,json,os,subprocess,sys,tempfile,time,threading,ctypes

TASKS={"Detailed caption":"<MORE_DETAILED_CAPTION>","Object detection":"<OD>","OCR with regions":"<OCR_WITH_REGION>","Locate named feature":"<OPEN_VOCABULARY_DETECTION>"}
MODES=("Florence-2","Qwen3-VL","Both independently")
ROUTES=("Local Ollama","RunPod Ollama","Local llama.cpp","RunPod llama.cpp")
DEFAULT_DIR=reg.DEFAULT_STAGE
FLORENCE_FILES=("model.safetensors","config.json","tokenizer.json","preprocessor_config.json","processor_config.json","merges.txt","vocab.json")
LLAMA_PORTS={"Local llama.cpp":8080,"RunPod llama.cpp":8081}
ROSTER=reg.BY_ID["qwen_vl"].tags

def local_mem():
    if os.name=="nt":
        class M(ctypes.Structure):
            _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[(x,ctypes.c_ulonglong) for x in ("total","available","page","pageavail","virt","virtavail","extended")]
        m=M();m.length=ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):return m.available
    else:
        try:
            info=Path("/proc/meminfo").read_text()
            return int(next(line.split()[1] for line in info.splitlines() if line.startswith("MemAvailable:")))*1024
        except Exception:pass
    return None

def file_state(folder):
    p=Path(folder)/"florence2/large-ft"
    missing=[n for n in FLORENCE_FILES if not (p/n).is_file() or (p/n).stat().st_size==0]
    return p,missing

def llama_api(port,path,body=None,timeout=5,cancel=None):
    if port not in LLAMA_PORTS.values():raise ValueError("Invalid llama endpoint")
    cancel=cancel or threading.Event()
    with closing(http.client.HTTPConnection("127.0.0.1",port,timeout=timeout)) as c:
        with web.interruptible(c,cancel,360):
            c.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body).encode(),{"Content-Type":"application/json"})
            r=c.getresponse()
            if r.status!=200:raise RuntimeError(f"{path}: HTTP {r.status}")
            data=r.read(4*1024*1024+1)
            if len(data)>4*1024*1024:raise RuntimeError("Oversize reply")
            result=json.loads(data)
            if not isinstance(result,dict):raise RuntimeError("Invalid llama response")
            return result

def qwen_verify(route,tag,api=orch.json_api,la=llama_api):
    if route not in ROUTES:raise ValueError("Invalid route")
    if "ollama" in route.casefold():
        if tag not in ROSTER:raise ValueError("Select an exact supported Qwen3-VL Ollama tag")
        return orch.verify_model("Local" if route.startswith("Local") else "RunPod",tag,True,api)
    port=LLAMA_PORTS[route];rows=la(port,"/v1/models")
    if tag!="qwen3-vl-8b":raise ValueError("Start llama-server with --alias qwen3-vl-8b")
    match=next((r for r in rows.get("data",[]) if isinstance(r,dict) and r.get("id")==tag),None)
    if not match:raise RuntimeError("Approved alias not listed; start compatible llama-server manually")
    props=la(port,"/props")
    # The server must identify the actual Qwen checkpoint and explicitly advertise multimodal input.
    name=str(props.get("model_path","")).replace("\\","/").rsplit("/",1)[-1]
    if name!="Qwen3VL-8B-Instruct-Q4_K_M.gguf":raise RuntimeError("llama-server does not identify the downloaded Qwen3-VL checkpoint in /props")
    extra=next((r for r in rows.get("models",[]) if isinstance(r,dict) and (r.get("name")==tag or r.get("model")==tag)),{})
    caps=match.get("capabilities",[]) or extra.get("capabilities",[]) or props.get("capabilities",[])
    modalities=props.get("modalities",{})
    if not ((isinstance(caps,list) and "multimodal" in caps) or (isinstance(modalities,dict) and modalities.get("vision") is True)):
        raise RuntimeError("Server does not advertise multimodal/vision capability; update llama.cpp, use --mmproj, or use registered Ollama")
    return {"advertised_model_path":name,"capabilities":caps,"modalities":modalities}

@dataclass(frozen=True)
class PerceptionPlan:
    mode:str
    folder:str
    interpreter:str
    florence_task:str
    query:str
    route:str
    tag:str
    prompt:str
    evidence:tuple
    def public(self):
        return {"task":"Perception · "+self.mode,"mode":self.mode,"location":self.route if self.mode!="Florence-2" else "Local CPU","models":(["Florence-2 Large FT"] if self.mode!="Qwen3-VL" else [])+([self.tag] if self.mode!="Florence-2" else []),"prompt":self.prompt,"florence_task":self.florence_task,"query":self.query,"florence_folder":self.folder,"interpreter":self.interpreter,"tag":self.tag,"evidence":[{"name":e.name,"sha256":e.sha256,"submitted_sha256":e.submitted_sha256,"dimensions":e.dimensions} for e in self.evidence]}
    def digest(self):return hashlib.sha256(json.dumps(self.public(),sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def propose(mode,folder,interpreter,task,query,route,tag,prompt,evidence):
    if mode not in MODES or task not in TASKS or route not in ROUTES:raise ValueError("Invalid assignment")
    if not 1<=len(evidence)<=2:raise ValueError("Choose source photo and optional candidate")
    if not 1<=len(prompt.strip())<=2500:raise ValueError("Enter 1–2,500 characters in instructions")
    if len(query)>200 or (task=="Locate named feature" and not query.strip()):raise ValueError("Enter a feature name (1–200 characters)")
    if mode!="Qwen3-VL":
        _,missing=file_state(folder)
        if missing:raise ValueError("Florence missing: "+", ".join(missing))
        if not Path(interpreter).is_file():raise ValueError("Choose Florence Python executable")
    if mode!="Florence-2":
        if (route.endswith("Ollama") and tag not in ROSTER) or (route.endswith("llama.cpp") and tag!="qwen3-vl-8b"):raise ValueError("Choose Qwen tag matching endpoint")
    return PerceptionPlan(mode,str(Path(folder).resolve()),str(Path(interpreter).resolve()),task,query.strip(),route,tag,prompt.strip(),tuple(evidence))

def florence(plan,cancel,emit):
    folder,missing=file_state(plan.folder)
    if missing:raise RuntimeError("Missing model files: "+", ".join(missing))
    free=local_mem()
    if free is not None and free<5*1024**3:raise RuntimeError("Less than 5 GiB RAM free. Close loaded Gemma/other apps, then retry Florence CPU.")
    with tempfile.TemporaryDirectory(prefix="alphonse-perception-") as t:
        tmp=Path(t);req={"model":str(folder),"task":TASKS[plan.florence_task],"query":plan.query,"images":[]}
        for j,e in enumerate(plan.evidence):
            p=tmp/f"image{j}.jpg";p.write_bytes(e.data);req["images"].append({"path":str(p),"role":"source" if j==0 else "candidate"})
        request=tmp/"request.json";result=tmp/"result.json";log=tmp/"error.txt";request.write_text(json.dumps(req),encoding="utf-8")
        env=os.environ.copy();env.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",CUDA_VISIBLE_DEVICES="")
        emit("Loading downloaded Florence-2 on CPU (may take several minutes)")
        with log.open("wb") as f:
            proc=subprocess.Popen([plan.interpreter,str(Path(__file__).with_name("perception_worker.py")),str(request),str(result)],stdout=f,stderr=f,stdin=subprocess.DEVNULL,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            deadline=time.monotonic()+600
            try:
                while proc.poll() is None:
                    if cancel.wait(.15):raise web.Stopped("Cancelled Florence")
                    if time.monotonic()>deadline:raise TimeoutError("Florence exceeded 10-minute budget")
                if proc.returncode!=0:raise RuntimeError("Florence failed. Install compatible torch + transformers>=4.56 in chosen Python; if installed, check checkpoint compatibility.\n"+log.read_text(encoding="utf-8",errors="replace")[-1600:])
            finally:
                if proc.poll() is None:
                    proc.kill();proc.wait()
        if not result.is_file() or result.stat().st_size>1024*1024:raise RuntimeError("Missing/oversize Florence result")
        data=json.loads(result.read_text(encoding="utf-8"))
        if len(data.get("results",[]))!=len(plan.evidence):raise RuntimeError("Incomplete Florence result")
        return json.dumps(data,ensure_ascii=False,indent=2),{"runtime":data["runtime"],"torch":data["torch"]}

def qwen(plan,cancel,emit,api=orch.json_api,la=llama_api,model_call=orch.request_model):
    verified=qwen_verify(plan.route,plan.tag,api,la)
    instruction="Inspect provided artwork as independent visual evidence. First image is source. Second, if present, is candidate. Describe observed features and uncertainty, compare visible relative tones, placement and likeness. Separate observations from correction proposals. Do not claim tool use, exact pixel measurements, or missing details."
    if plan.route.endswith("Ollama"):
        body={"model":plan.tag,"messages":[{"role":"system","content":instruction},{"role":"user","content":plan.prompt,"images":[base64.b64encode(e.data).decode() for e in plan.evidence]}],"stream":True,"keep_alive":"0","options":{"num_ctx":4096,"num_predict":768,"temperature":0.2}}
        output,meta=model_call("Local" if plan.route.startswith("Local") else "RunPod",plan.tag,body,cancel,emit)
        return output,{**meta,**verified}
    content=[{"type":"text","text":instruction+"\n"+plan.prompt}]+[{"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+base64.b64encode(e.data).decode()}} for e in plan.evidence]
    result=la(LLAMA_PORTS[plan.route],"/v1/chat/completions",{"model":plan.tag,"messages":[{"role":"user","content":content}],"max_tokens":768,"temperature":0.2,"stream":False},timeout=120,cancel=cancel)
    if result.get("model")!=plan.tag:raise RuntimeError("Response model identity differs from approval")
    choice=result["choices"][0];output=choice["message"].get("content")
    if not isinstance(output,str) or not output.strip() or len(output)>24000:raise RuntimeError("No usable Qwen result")
    return output,{**verified,"done_reason":choice.get("finish_reason"),"usage":result.get("usage")}

def execute(plan,approved,journal,brain,backstage,cancel,emit=lambda *_:None,florence_call=florence,qwen_call=qwen):
    if approved!=plan.digest():raise PermissionError("Approval changed")
    if cancel.is_set():raise RuntimeError("Cancelled before work")
    if propose(plan.mode,plan.folder,plan.interpreter,plan.florence_task,plan.query,plan.route,plan.tag,plan.prompt,plan.evidence)!=plan:raise ValueError("Invalid plan")
    for e in plan.evidence:
        if hashlib.sha256(e.data).hexdigest()!=e.submitted_sha256:raise PermissionError("Image changed")
    id=journal.begin(plan,approved);count=0;failed=False
    def say(m):journal.event(id,m);emit(m)
    try:
        with brain.job_guard(backstage):
            jobs=[]
            if plan.mode!="Qwen3-VL":jobs.append(("Florence-2 Large FT",florence_call))
            if plan.mode!="Florence-2":jobs.append((plan.tag,qwen_call))
            for model,fn in jobs:
                if cancel.is_set():break
                a=journal.attempt(id,"Perception",model)
                try:
                    say("Running "+model);out,meta=fn(plan,cancel,say)
                    if cancel.is_set():raise web.Stopped("Cancelled")
                    if not out.strip():raise RuntimeError("Empty result")
                    truncated=meta.get("done_reason") in ("length","max_tokens")
                    journal.result(a,"truncated" if truncated else "done",out,metrics=meta);count+=1
                    failed=failed or truncated
                except Exception as e:
                    failed=True;journal.result(a,"cancelled" if cancel.is_set() else "failed",error=str(e));say(str(e)[:700]);break
    except Exception as e:failed=True;say(str(e))
    finally:journal.finish(id,"cancelled" if cancel.is_set() else "partial" if count and failed else "failed" if failed or not count else "done")
    return id
