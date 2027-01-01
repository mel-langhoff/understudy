"""One-job no-LoRA diagnostic, using exact saved input frames and workflow."""
from pathlib import Path
import copy,hashlib,io,json,struct,time,uuid,threading,signal
from PIL import Image
from ..laboratory import inspect,read,trace,pixel_id,file_id,digest
from ..auditor.critical import image_metrics

VERSION="1.0"
# Narrow allowlist of the known neutral same-frame Icon route. No arbitrary
# saved workflows, model loaders, custom execution nodes or adapter files.
NODES={"2":"CLIPLoader","3":"VAELoader","4":"CLIPTextEncode","14":"KSampler",
       "8":"VAEDecode","16":"SaveImage","17":"ReferenceMultiLatent","54":"LoadImage",
       "58":"CLIPTextEncode","59":"UNETLoader","60":"UnderstudyStrictLoraV2",
       "61":"LoadImage","62":"VAEEncode"}
FILES=("source.png","prepared.png","reference.png","init.png","raw.png","proof.png","workflow.json","report.json")
def bypass(report,workflow):
    trace(report,workflow)
    if {k:v.get("class_type") for k,v in workflow.items()}!=NODES:raise ValueError("Unsupported graph topology.")
    g=copy.deepcopy(workflow)
    if g["14"]["inputs"]["model"]!=["60",0] or g["60"]["inputs"]["model"]!=["59",0]:
        raise ValueError("Unexpected model path.")
    expected={"14":{"positive":["17",0],"negative":["17",1],"latent_image":["62",0]},
              "17":{"positive":["4",0],"negative":["58",0],"vae":["3",0],"images.image0":["54",0]},
              "62":{"pixels":["61",0],"vae":["3",0]},"4":{"clip":["2",0]},"58":{"clip":["2",0]},
              "8":{"samples":["14",0],"vae":["3",0]},"16":{"images":["8",0]}}
    for node,links in expected.items():
        if any(g[node]["inputs"].get(k)!=v for k,v in links.items()):raise ValueError("Unexpected graph links.")
    if g["17"]["inputs"].get("resolution")!="resize":raise ValueError("Only neutral resize route supported.")
    g["14"]["inputs"]["model"]=["59",0]
    del g["60"]
    return g

def validate_schema(g,schema,validate):
    s=copy.deepcopy(schema)
    if any(n["class_type"] not in s for n in g.values()):raise ValueError("Required ComfyUI node is unavailable.")
    r=s["ReferenceMultiLatent"]
    if r.get("output",[])[:3]!=["CONDITIONING","CONDITIONING","LATENT"]:raise ValueError("Reference node contract differs.")
    # Same flattened dynamic reference contract used by the existing engine.
    r["input"]={"required":{"resolution":[["resize"]],"resolution.megapixels":["FLOAT"],
        "positive":["CONDITIONING"],"negative":["CONDITIONING"],"vae":["VAE"],"images.image0":["IMAGE"]}}
    validate(g,s)

def verify_base(root,report,engine):
    model=report["model"]
    if model["base"]!=engine.MODEL or model["base_header_sha256"]!=engine.BASE_HEADER:
        raise ValueError("Baseline does not match the approved installed base identity.")
    path=Path(root)/"ComfyUI_windows_portable/ComfyUI/models/diffusion_models"/engine.MODEL
    with path.open("rb") as f:
        raw=f.read(8)
        if len(raw)!=8:raise ValueError("Truncated base header.")
        n=struct.unpack("<Q",raw)[0]
        if not 2<=n<=100_000_000:raise ValueError("Invalid base header size.")
        header=f.read(n)
        if len(header)!=n:raise ValueError("Truncated base header.")
    if hashlib.sha256(raw+header).hexdigest()!=engine.BASE_HEADER:raise ValueError("Base model header differs.")
    return {"base":engine.MODEL,"base_header_sha256":engine.BASE_HEADER,"adapter":None,"adapter_strength":None,
            "note":"Base header identity verified; full weight bytes not hashed. Adapter file not read or required."}

def prepare(root,run):
    parent=(Path(root)/"backstage/output/icon-gold-studio").resolve()
    if not run or Path(run).name!=run or run in (".",".."):raise ValueError("Use saved run ID.")
    folder=(parent/run).resolve()
    if folder.parent!=parent or not folder.is_dir():raise ValueError("Baseline run not found.")
    hashes={f:file_id(folder/f) for f in FILES}
    a=inspect(folder);report=read(folder/"report.json");workflow=read(folder/"workflow.json")
    graph=bypass(report,workflow)
    with Image.open(folder/"reference.png") as ref,Image.open(folder/"init.png") as init:
        if ref.size!=init.size or ref.size[0]%16 or ref.size[1]%16:raise ValueError("Input frames not aligned.")
        size=ref.size
    if graph["17"]["inputs"]["resolution.megapixels"]!=round(size[0]*size[1]/1e6,3):raise ValueError("Reference size differs from workflow.")
    if any(file_id(folder/f)!=v for f,v in hashes.items()):raise ValueError("Baseline changed during inspection.")
    return folder,report,graph,a,hashes,size

def plan(root,run):
    folder,report,graph,a,hashes,size=prepare(root,run)
    return {"baseline":str(folder),"canvas":size,"removed_node":"60","sampler_model_link":graph["14"]["inputs"]["model"],
            "baseline_strength":a["trace"]["strength"],"denoise":a["trace"]["denoise"],"seed":a["trace"]["seed"],"cfg":a["trace"]["cfg"],"steps":a["trace"]["steps"],
            "adapter_enabled":False,"automatic_gpu_jobs":0,"prompt_sha256":a["trace"]["prompt_sha256"],
            "note":"Plan only; one run requires --confirm. Saved reference and initial PNGs are reused without reconstruction."}

def run_once(root,run,confirm=False,emit=print,*,deps=None,engine_module=None,live_factory=None,clock=time.monotonic,sleep=time.sleep):
    if not confirm:raise ValueError("Add --confirm to authorize one GPU job.")
    root=Path(root).resolve()
    folder,report,graph,a,hashes,size=prepare(root,run)
    if engine_module is None:
        from ..icon_live.gold import engine as engine_module
    engine=engine_module
    if live_factory is None:
        from ..icon_live.gold.progress16 import Live as live_factory
    if graph["2"]["inputs"]["clip_name"]!=engine.ENCODER or graph["3"]["inputs"]["vae_name"]!=engine.VAE:
        raise ValueError("Encoder/VAE differs from approved route.")
    Client,validate,result_entry,shared_lock=deps or engine.dependencies(root)
    cancel=threading.Event()
    previous=signal.signal(signal.SIGINT,lambda *_:cancel.set())
    live=None;out=None;receipt=None
    try:
        with shared_lock(root/"backstage"):
            model=verify_base(root,report,engine)
            client=Client();engine.ensure_idle(client)
            schema=client.json("/object_info",timeout=45)
            validate_schema(graph,schema,validate)
            if cancel.is_set():raise InterruptedError("Cancelled before upload.")
            # Read and hash all inputs before upload. Exact baseline reference and
            # init PNG bytes are sent; no adapter validation/read/load whatsoever.
            ref_bytes=(folder/"reference.png").read_bytes();init_bytes=(folder/"init.png").read_bytes()
            if hashlib.sha256(ref_bytes).hexdigest()!=hashes["reference.png"] or hashlib.sha256(init_bytes).hexdigest()!=hashes["init.png"]:
                raise ValueError("Input changed before upload.")
            if any(file_id(folder/f)!=v for f,v in hashes.items()):raise ValueError("Baseline changed.")
            base_dir=root/"backstage/output/lora-bypass"
            if not base_dir.resolve().is_relative_to((root/"backstage").resolve()):raise ValueError("Unexpected output location.")
            out=base_dir/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]);out.mkdir(parents=True,exist_ok=False)
            receipt={"version":VERSION,"status":"preflight","baseline":str(folder),"baseline_receipt":a["baseline_receipt"],"input_sha256":hashes,
                "model":model,"adapter_enabled":False,"baseline_settings":report["settings"],"changed_controls":["remove adapter node 60 and connect sampler directly to base node 59"],
                "approval":"not_reviewed","automatic_gpu_jobs":0,"output":str(out)}
            def save(): (out/"report.json").write_text(json.dumps(receipt,indent=2),encoding="utf8")
            save()
            (out/"reference.png").write_bytes(ref_bytes);(out/"init.png").write_bytes(init_bytes)
            emit("Uploading exact saved reference and initial image; no LoRA.")
            g=copy.deepcopy(graph)
            g["54"]["inputs"]["image"]=client.upload(ref_bytes)
            g["61"]["inputs"]["image"]=client.upload(init_bytes)
            g["16"]["inputs"]["filename_prefix"]="icon-no-lora/"+out.name
            validate_schema(g,schema,validate)
            (out/"workflow.json").write_text(json.dumps(g,indent=2),encoding="utf8")
            engine.ensure_idle(client)
            if cancel.is_set():raise InterruptedError("Cancelled before submission.")
            receipt["status"]="submitting";save()
            live=live_factory(client,emit)
            try:pid=client.submit(g)
            except Exception as exc:raise RuntimeError("Submission outcome uncertain. Inspect ComfyUI before retrying.") from exc
            receipt.update(status="rendering",prompt_id=pid);save();live.start(pid)
            deadline=clock()+1800;missing=0;cancel_sent=False
            while clock()<deadline:
                if cancel.is_set() and not cancel_sent:
                    emit(client.cancel(pid));cancel_sent=True
                live.drain()
                hist=client.history(pid);entry=result_entry(hist) if hist else None
                if entry:
                    if cancel_sent or cancel.is_set():raise InterruptedError("Cancelled; do not retry automatically.")
                    data=client.image(entry)
                    with Image.open(io.BytesIO(data)) as im:
                        if im.format!="PNG" or im.size!=size:raise ValueError("Unexpected generated image format or size.")
                        raw=im.convert("RGB")
                    raw.save(out/"raw.png");proof=engine.proof(raw);proof.save(out/"proof.png")
                    with Image.open(out/"reference.png") as ref,Image.open(folder/"raw.png") as old,Image.open(folder/"proof.png") as oldproof:
                        if any(file_id(folder/f)!=v for f,v in hashes.items()):raise ValueError("Baseline changed during rendering; no comparison.")
                        baseline_metrics=image_metrics(ref,old,oldproof);candidate_metrics=image_metrics(ref,raw,proof)
                        # Three-column set for visual inspection with exact references.
                        from PIL import ImageDraw,ImageOps
                        canvas=Image.new("RGB",(1500,440),"#eeeeee");d=ImageDraw.Draw(canvas)
                        for i,(name,im) in enumerate([("Source",ref),("LoRA raw",old),("No-LoRA raw",raw),("LoRA proof",oldproof),("No-LoRA proof",proof)]):
                            d.text((i*300+10,8),name,fill="black")
                            pic=ImageOps.contain(im.convert("RGB"),(280,400));canvas.paste(pic,(i*300+(300-pic.width)//2,30))
                        canvas.save(out/"comparison.png")
                    receipt.update(status="review",baseline_metrics=baseline_metrics,candidate_metrics=candidate_metrics,
                        comparison=str(out/"comparison.png"),same_raw_pixels=pixel_id(out/"raw.png")==a["pixel_ids"]["raw.png"],
                        note="Raster metrics are descriptive; one matched-seed experiment is not proof of determinism or general model quality.")
                    save();emit("No-LoRA comparison saved.");return receipt
                q=client.json("/queue");present=any(x[1]==pid for k in ("queue_running","queue_pending") for x in q.get(k,[]))
                missing=0 if present else missing+1
                if missing>=5:raise RuntimeError("No result and job absent from queue. Inspect ComfyUI history.")
                sleep(1)
            raise TimeoutError("Job may still be running. Inspect ComfyUI before retrying.")
    except BaseException as exc:
        if receipt is not None:
            receipt.update(status="cancelled" if isinstance(exc,InterruptedError) else "failed",error=str(exc));save()
        raise
    finally:
        if live is not None:live.close()
        signal.signal(signal.SIGINT,previous)
