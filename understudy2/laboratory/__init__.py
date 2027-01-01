"""LoRA diagnostic: frozen-control experiments using existing Icon engine."""
from pathlib import Path
import hashlib,json,copy,math
from collections import Counter
from PIL import Image
import numpy as np
from ..auditor.critical import image_metrics
from ..examiner.style_gate import inspect as style_check

VERSION="1.2"
FILES=("source.png","prepared.png","reference.png","init.png","raw.png","proof.png")
PREP=FILES[:4]
ALLOWED=(.5,.6,.7,.75,.8,.9,1.0)

def read(path):return json.loads(Path(path).read_text(encoding="utf-8-sig"))
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def pixel_id(path):
    with Image.open(path) as im:
        rgb=im.convert("RGB")
        return hashlib.sha256(str(rgb.size).encode()+rgb.tobytes()).hexdigest()
def file_id(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def finite_strength(x):
    if type(x) not in (int,float) or not math.isfinite(x) or not .5<=x<=1.:raise ValueError("Existing engine permits LoRA strength 0.50–1.00 only.")
    return float(x)

def validate_control(control,value):
    if control=="strength":return finite_strength(value)
    if control=="prompt_text":
        if not isinstance(value,str) or not value.strip() or len(value)>12000:raise ValueError("Prompt must be nonempty and at most 12000 characters.")
        return value.strip()
    if control!="denoise":raise ValueError("Unsupported experiment control.")
    if type(value) not in (int,float) or not math.isfinite(value) or not .50<=value<=.95:
        raise ValueError("Existing engine permits denoise 0.50–0.95 only.")
    return float(value)

def trace(report,workflow,control="strength"):
    """Trace the actual sampler path, not a random LoRA or prompt node."""
    st=report["settings"];model=report["model"]
    if not isinstance(st,dict) or not isinstance(model,dict):raise ValueError("Invalid report.")
    nodes=[(k,v) for k,v in workflow.items() if v.get("class_type")=="KSampler"]
    if len(nodes)!=1:raise ValueError("Expected one KSampler.")
    sampler_id,node=nodes[0];sampler=node["inputs"]
    def linked(pointer,kind,index=0):
        if not isinstance(pointer,list) or len(pointer)!=2 or pointer[1]!=index:raise ValueError("Invalid "+kind+" connection.")
        key=str(pointer[0]);n=workflow.get(key,{})
        if n.get("class_type")!=kind:raise ValueError("Expected "+kind+" on sampler path.")
        return key,n["inputs"]
    adapter_id,lora=linked(sampler["model"],"UnderstudyStrictLoraV2")
    _,base=linked(lora["model"],"UNETLoader")
    ref_id,ref=linked(sampler["positive"],"ReferenceMultiLatent",0)
    neg_ref_id,_=linked(sampler["negative"],"ReferenceMultiLatent",1)
    if ref_id!=neg_ref_id:raise ValueError("Positive and negative use different references.")
    _,positive=linked(ref["positive"],"CLIPTextEncode")
    _,negative=linked(ref["negative"],"CLIPTextEncode")
    _,encoder=linked(positive["clip"],"CLIPLoader")
    if positive["clip"]!=negative["clip"]:raise ValueError("Different text encoders.")
    _,vae=linked(ref["vae"],"VAELoader")
    _,latent=linked(sampler["latent_image"],"VAEEncode")
    if latent["vae"]!=ref["vae"]:raise ValueError("Different latent/reference VAE.")
    ref_image_id,_=linked(ref["images.image0"],"LoadImage")
    init_image_id,_=linked(latent["pixels"],"LoadImage")
    if ref_image_id==init_image_id:raise ValueError("Reference and initial image must occupy separate inputs.")
    if len([k for k in ref if k.startswith("images.image")])!=1:raise ValueError("Multiple reference images not supported by this diagnostic.")
    if len([n for n in workflow.values() if n.get("class_type")=="UnderstudyStrictLoraV2"])!=1:raise ValueError("Unexpected additional adapter.")
    outputs=[n for n in workflow.values() if n.get("class_type")=="SaveImage"]
    if len(outputs)!=1:raise ValueError("Expected one saved output.")
    _,decoded=linked(outputs[0]["inputs"]["images"],"VAEDecode")
    if decoded.get("samples")!=[sampler_id,0] or decoded.get("vae")!=ref["vae"]:raise ValueError("Saved image is not decoded from the audited sampler and VAE.")
    if positive.get("text")!=st.get("prompt_text") or not st.get("prompt_text"):raise ValueError("Actual positive prompt differs from report or is empty.")
    if negative.get("text")!="":raise ValueError("Only the existing empty negative baseline is supported.")
    if any(sampler.get(k)!=st.get(k) for k in ("seed","steps","cfg","denoise")):raise ValueError("Sampler differs from report.")
    if lora.get("strength")!=st.get("strength") or lora.get("lora_name")!=model.get("adapter") or base.get("unet_name")!=model.get("base"):raise ValueError("Adapter/base differs from report.")
    finite_strength(lora["strength"])
    validate_control("denoise",sampler["denoise"])
    for k in ("base_header_sha256","adapter_sha256"):
        if not isinstance(model.get(k),str) or len(model[k])!=64 or any(ch not in "0123456789abcdef" for ch in model[k]):raise ValueError("Missing or invalid model identity hash: "+k)
    # Permit only output names and uploaded filenames to be volatile; preserve all
    # node classes, node wiring, conditioning options, sampler and decoder.
    canonical=copy.deepcopy(workflow)
    if control=="strength":canonical[adapter_id]["inputs"]["strength"]="<controlled strength>"
    elif control=="denoise":canonical[sampler_id]["inputs"]["denoise"]="<controlled denoise>"
    elif control=="prompt_text":
        pos_id=str(ref["positive"][0]);canonical[pos_id]["inputs"]["text"]="<controlled prompt>"
    else:raise ValueError("Unsupported experiment control.")
    canonical[ref_image_id]["inputs"]["image"]="<reference>"
    canonical[init_image_id]["inputs"]["image"]="<initial latent image>"
    for n in canonical.values():
        if n.get("class_type")=="SaveImage":n["inputs"]["filename_prefix"]="<output prefix>"
    return {"strength":float(lora["strength"]),"seed":sampler["seed"],"steps":sampler["steps"],"denoise":sampler["denoise"],"cfg":sampler["cfg"],
            "sampler":sampler["sampler_name"],"scheduler":sampler["scheduler"],"base":base["unet_name"],"adapter":lora["lora_name"],
            "encoder":encoder["clip_name"],"vae":vae["vae_name"],"positive_matches":True,"adapter_matches":True,
            "locked_graph":digest(canonical),"prompt_text":positive["text"],"prompt_sha256":hashlib.sha256(positive["text"].encode()).hexdigest(),
            "note":"Saved graph/configuration confirms the requested route, not learned artistic quality or on-device model bytes."}

def inspect(folder,box=None,control="strength"):
    folder=Path(folder).resolve()
    r=read(folder/"report.json");w=read(folder/"workflow.json")
    t=trace(r,w,control)
    if r.get("status") not in ("review","complete","review_failed_blank_or_solid"):raise ValueError("Run did not finish with a saved candidate.")
    for file in FILES:
        if not (folder/file).is_file():raise ValueError("Missing run artifact: "+file)
    hashes={file:pixel_id(folder/file) for file in FILES}
    with Image.open(folder/"reference.png") as ref,Image.open(folder/"raw.png") as raw,Image.open(folder/"proof.png") as proof:
        if ref.size!=raw.size or raw.size!=proof.size:raise ValueError("Reference/raw/proof dimensions differ.")
        # Reference rather than original-sized photo: it is the actual input frame.
        metrics=image_metrics(ref,raw,proof,box)
        style_gate=style_check(ref,raw)
    settings=copy.deepcopy(r["settings"]);settings.pop(control,None)
    return {"folder":str(folder),"status":r["status"],"trace":t,"model":r["model"],"locked_settings":digest(settings),
            "pixel_ids":hashes,"metrics":metrics,"style_gate":style_gate,"baseline_receipt":digest([r["model"],t,settings,hashes]),
            "scope":"Existing saved artifact inspection; raw and engine-default proof only."}

def compare(baseline,candidate,box=None,control="strength"):
    a=inspect(baseline,box,control);b=inspect(candidate,box,control)
    changed=[]
    if a["model"]!=b["model"]:changed.append("checkpoint identity")
    if a["locked_settings"]!=b["locked_settings"]:changed.append("settings other than "+control)
    if a["trace"]["locked_graph"]!=b["trace"]["locked_graph"]:changed.append("workflow/conditioning other than "+control)
    for name in PREP:
        if a["pixel_ids"][name]!=b["pixel_ids"][name]:changed.append(name+" pixels")
    same_value=a["trace"][control]==b["trace"][control]
    def metrics(m):
        return {k:m.get(k) for k in ("raw_dark_fraction","proof_dark_fraction","raw_edge_supported_by_proof","tonal_window_count","flags")}
    if changed:status="not_comparable"
    elif same_value:status="same_"+control+"_repeat"
    else:status="controlled_"+control+"_comparison"
    return {"status":status,"changed_other_controls":changed,"baseline":a["folder"],"candidate":b["folder"],
            "control":control,"baseline_"+control:a["trace"][control],"candidate_"+control:b["trace"][control],
            "same_raw_pixels":a["pixel_ids"]["raw.png"]==b["pixel_ids"]["raw.png"],"baseline_metrics":metrics(a["metrics"]),"candidate_metrics":metrics(b["metrics"]),
            "baseline_style_gate":a["style_gate"],"candidate_style_gate":b["style_gate"],"artist_approved":False,
            "review_disposition":"hold_for_style_review" if b["style_gate"]["decision"]=="hold_for_style_review" else "manual_review_required",
            "note":"Raw metrics are descriptive, not likeness or style scores. Artist must compare the same visible features; a matched seed does not guarantee deterministic execution. Same-setting repeats can estimate variation."}

def runs(root,limit=15):
    base=Path(root)/"backstage"/"output"/"icon-gold-studio"
    if not base.is_dir():return []
    out=[]
    for p in sorted(base.iterdir(),key=lambda p:p.name,reverse=True):
        if not p.is_dir() or not (p/"report.json").is_file():continue
        try:
            r=read(p/"report.json")
            if not all((p/f).is_file() for f in ("raw.png","workflow.json","source.png")):continue
            out.append({"id":p.name,"path":str(p),"strength":r["settings"]["strength"],"status":r.get("status")})
        except (ValueError,KeyError,OSError):continue
        if len(out)>=limit:break
    return out
def resolve(root,folder):
    p=Path(folder)
    if p.is_dir():return p.resolve()
    if p.name==folder:
        target=Path(root)/"backstage"/"output"/"icon-gold-studio"/folder
        if target.is_dir():return target.resolve()
    raise ValueError("Run folder not found. Use runs to list IDs.")

def plan(folder):
    a=inspect(folder)
    return {"baseline":a["folder"],"receipt":a["baseline_receipt"],"baseline_strength":a["trace"]["strength"],
            "suggested_strengths":[x for x in (.5,.75,1.) if x!=a["trace"]["strength"]],
            "optional_repeat":a["trace"]["strength"],"allowed_range":[.5,1.],
            "locked":["source","prepared/reference/init pixels","prompt","seed","denoise","CFG","steps","resolution","checkpoint","encoder","VAE","all graph controls except strength"],
            "automatic_jobs":0,"notes":"The installed engine does not support 0.0; this is an adapter sensitivity test, not a no-adapter ablation."}

def run_candidate(root,folder,strength=None,confirm=False,emit=print,*,denoise=None,prompt_text=None):
    """One explicitly authorized render using normal existing engine checks."""
    controls={k:v for k,v in (("strength",strength),("denoise",denoise),("prompt_text",prompt_text)) if v is not None}
    if len(controls)!=1:raise ValueError("Specify exactly one experiment control.")
    control,value=next(iter(controls.items()));value=validate_control(control,value)
    if not confirm:raise ValueError("Add --confirm to authorize one GPU job.")
    root=Path(root).resolve();folder=Path(folder).resolve()
    if folder.parent!=(root/"backstage"/"output"/"icon-gold-studio").resolve():raise ValueError("Render requires a baseline in the active Icon run folder.")
    baseline=inspect(folder,control=control)
    report=read(folder/"report.json");st=copy.deepcopy(report["settings"]);st[control]=value
    # Narrow scope: exact neutral source-latent path used by the supplied run.
    if any(st.get(k) for k in ("remove_background","auto_frame","visual_style","portrait","portrait_guide","auto_detail","all_six","art17","landscape","subject18","manual_mask_sha","portrait29")) or st.get("crop_mode","legacy")!="legacy" or st.get("crop_box") is not None:
        raise ValueError("Only plain same-frame Icon runs are supported; no masks, style guides, or alternate crops.")
    from ..icon_live.gold import engine, direction33 as d
    settings=engine.Settings(**st);settings.validate()
    if d.expected()!=report["model"]:raise ValueError("Installed Icon model identity differs from baseline; no generation submitted.")
    import threading,signal
    cancel=threading.Event()
    previous=signal.signal(signal.SIGINT,lambda *_:cancel.set())
    try:
        with Image.open(folder/"source.png") as source:
            photo=source.convert("RGB").copy()
        # Verify reconstructed preparation before any GPU submission.
        ref,init=engine.prepare(photo,settings.edge)
        def pid(im):
            a=im.convert("RGB");return hashlib.sha256(str(a.size).encode()+a.tobytes()).hexdigest()
        if pid(photo)!=baseline["pixel_ids"]["prepared.png"] or pid(ref)!=baseline["pixel_ids"]["reference.png"] or pid(init)!=baseline["pixel_ids"]["init.png"]:
            raise ValueError("Current engine preparation differs from saved baseline; no generation submitted.")
        with d.icon_adapter():
            if engine.verify(root)!=report["model"]:raise ValueError("Local model hash check failed; no generation submitted.")
            # Preview the exact current graph with the existing local runtime
            # before rendering. No ComfyUI submit/upload here.
            Client,validate,_,_=engine.dependencies(root)
            client=Client();engine.ensure_idle(client)
            schema=client.json("/object_info",timeout=45)
            preview=engine.graph("doctor-ref.png","doctor-init.png",ref.size,settings,"doctor",schema,validate)
            preview_trace=trace({"settings":st,"model":report["model"]},preview,control)
            if preview_trace["locked_graph"]!=baseline["trace"]["locked_graph"]:
                raise ValueError("Current execution graph differs from saved baseline; no generation submitted.")
            if cancel.is_set():raise InterruptedError("Cancelled before generation.")
            candidate=Path(engine.generate(root,photo,settings,emit,cancel=cancel.is_set)).resolve()
        if candidate.parent!=folder.parent:raise ValueError("Unexpected candidate output location.")
        result=compare(folder,candidate,control=control)
        emit("Examiner 3.0 · "+result["review_disposition"]+"; no artwork automatically approved.")
        # New receipt only; do not change report, audit, source, model or original.
        record=candidate/"laboratory.json"
        with record.open("x",encoding="utf8") as f:json.dump({"version":VERSION,"control":control,"baseline_receipt":baseline["baseline_receipt"],"comparison":result},f,indent=2)
        return result
    finally:signal.signal(signal.SIGINT,previous)

def dataset(folder,limit=500):
    root=Path(folder)
    if not root.is_dir():raise ValueError("Dataset directory not found.")
    pairs=[];errors=[];srcids=[];targetids=[]
    for f in sorted(root.rglob("source.png")):
        if len(pairs)+len(errors)>=limit:break
        t=f.with_name("target.png")
        if not t.is_file():errors.append(str(f.parent)+": missing target.png");continue
        try:
            with Image.open(f) as s,Image.open(t) as target:
                m=image_metrics(s,target,target)
                if m["status"]!="measured":raise ValueError(m["reason"])
                # Binary test at native size; no resampling invents grayscale.
                rgb=np.asarray(target.convert("RGB"))
                nonbinary=float(np.mean(~(np.all(rgb==0,axis=2)|np.all(rgb==255,axis=2))))
                srcids.append(pixel_id(f));targetids.append(pixel_id(t))
                pairs.append({"pair":str(f.parent),"target_nonbinary_fraction":round(nonbinary,5),"target_dark_fraction":m["raw_dark_fraction"],
                              "possible_tonal_shifts":m["tonal_window_count"]})
        except (OSError,ValueError) as e:errors.append(str(f.parent)+": "+str(e))
    return {"pairs":len(pairs),"duplicate_source_instances":sum(n-1 for n in Counter(srcids).values()),"duplicate_target_instances":sum(n-1 for n in Counter(targetids).values()),
            "nonbinary_targets":sum(p["target_nonbinary_fraction"]>0 for p in pairs),
            "pairs_with_possible_light_to_dark_shifts":sum(p["possible_tonal_shifts"]>0 for p in pairs),"errors":errors,"results":pairs,
            "note":"Read-only exact-pixel duplicates and spatial tonal clues. Does not prove training membership, semantic bias or quality."}
