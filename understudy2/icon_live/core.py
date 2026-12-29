"""Thin, testable adapter of the previously verified 57 Babies inference workflow."""
from pathlib import Path
import hashlib,json,time,uuid,os,tempfile,math
from .background import prepare
from .correction import repair
from .likeness import lock as likeness_lock,prepare_guide
from .guide_slot import supports_guide
from PIL import Image,ImageOps

PROMPT="Transform the supplied photograph into an Understudy Icon hand-engraving stencil. Preserve the actual subjects, individual likeness, anatomy, expression, pose, proportions, accessories and visible lettering. Use smooth tapered contours, selective solid black shadows, sculpted white highlights and clean white negative space. Pure black ink on white. No grayscale, photographic texture, crosshatching, invented features or background."
SOURCE_SHA="36ed2e53097153815ced98c7fe7b5e6a41f7f78c811a2188b3c33e3d6eab8baf"
NATIVE_SHA="5d72d5f32665cc0577d179344effa1b6e6fe8578d6b3edfb8d0c2769f2109dc6"
BASE_HEADER="f5241a7a375be3c37a949f1bf76f8fba8ff0ac5882b8c4ae20dd9f547d8244cb"
ADAPTER="understudy-57babies-native-36ed2e5309715381.safetensors"
MODEL="flux3-image-klein-base-int8-convrot.safetensors"
ROOT=Path(__file__).resolve().parents[3]
EDGES=(384,512,640,768)
def digest(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def fingerprint(im):
    if im is None:return None
    im=im.convert("RGB");return hashlib.sha256(str(im.size).encode()+im.tobytes()).hexdigest()
def rgb(image):
    a=ImageOps.exif_transpose(image).convert("RGBA");b=Image.new("RGBA",a.size,"white");b.alpha_composite(a);return b.convert("RGB")
def proof(image,threshold=128):
    if not 1<=threshold<=254:raise ValueError("Threshold must be 1–254.")
    return rgb(image).convert("L").point(lambda x:0 if x<threshold else 255,mode="1").convert("RGB")
def prepared_photo(studio):
    p=studio.project
    photo=p.generation_photo() if callable(getattr(p,"generation_photo",None)) else getattr(p,"photo",None)
    return rgb(photo) if photo is not None else None
def commit(studio,image,source_hash,before_hash):
    p=studio.project
    if fingerprint(prepared_photo(studio))!=source_hash:raise ValueError("Studio's photograph changed. Save this result and import manually.")
    if fingerprint(getattr(p,"stencil",None))!=before_hash:raise ValueError("Studio's current stencil changed. Save this result and import manually.")
    p.change(image.copy());studio.dirty=True;studio.reset_controls();studio.sync()
def write_json(path,data):
    fd,t=tempfile.mkstemp(dir=path.parent);os.close(fd)
    try:Path(t).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf8");os.replace(t,path)
    finally:Path(t).unlink(missing_ok=True)
def verify_adapter(root,trained):
    comfy=Path(root)/"ComfyUI_windows_portable/ComfyUI"
    base=comfy/"models/diffusion_models"/MODEL
    if trained.MODEL!=MODEL:raise ValueError("The installed trained workflow uses a different FLUX.3 base.")
    if not base.is_file():raise FileNotFoundError("Existing FLUX.3 base missing: "+str(base))
    if trained.conv.header(base)[2]!=BASE_HEADER:raise ValueError("FLUX.3 base header differs from the successful test. No model changed.")
    native=comfy/"models/loras"/ADAPTER
    if not native.is_file():
        folder=Path(root)/"rehearsal/training_runs/icon-specialist-01/adapter"
        matching=next((p for p in (folder/"pytorch_lora_weights.safetensors",folder/"checkpoint-600/pytorch_lora_weights.safetensors") if p.is_file() and digest(p)==SOURCE_SHA),None)
        if matching is None:raise FileNotFoundError("Approved Icon checkpoint and verified native adapter missing. Restore the original 600-step weights; no substitute is used.")
        info=trained.prepare_adapter(comfy,matching)
        if info["adapter"]!=ADAPTER or info["converted_sha256"]!=NATIVE_SHA:raise ValueError("Converted output differs from the verified successful test.")
    if digest(native)!=NATIVE_SHA:raise ValueError("Native adapter checksum mismatch; the existing file has been preserved.")
    return {"adapter":ADAPTER,"source_sha256":SOURCE_SHA,"converted_sha256":NATIVE_SHA,"base_header_sha256":BASE_HEADER,"base_name":MODEL,"checkpoint":"approved-final-600"}
def deps():
    from ..babies57 import bridge,trained
    from ..director8.klein_core import Client
    from ..director8.ensemble import shared_lock
    return bridge,trained,Client,shared_lock
def run(source,edge,seed,notes,emit,cancel,root=ROOT,dependencies=None,*,strength=.7,remove_background=False,face_repair=False,lock_faces=True,photo_first=True):
    if type(seed) is not int or not 0<=seed<2**63 or edge not in EDGES:raise ValueError("Invalid resolution or seed.")
    if not math.isfinite(strength) or not .5<=strength<=1.:raise ValueError("Icon strength must be 0.5–1.0.")
    if len(notes)>1000:raise ValueError("Keep optional artistic direction under 1000 characters.")
    root=Path(root);backstage=root/"backstage"
    if not backstage.is_dir():raise FileNotFoundError(str(backstage))
    folder=backstage/"output"/"icon-specialist"/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
    folder.mkdir(parents=True)
    source=rgb(source);source.save(folder/"source.png")
    prompt=PROMPT+(" Artist direction: "+notes.strip() if notes.strip() else "")
    record={"status":"running","engine":"Icon 3.0 · Photography First","seed":seed,"edge":edge,"strength":strength,"prompt":prompt,"folder":str(folder)}
    write_json(folder/"report.json",record)
    start=time.monotonic()
    try:
        bridge,trained,Client,shared_lock=dependencies or deps()
        with shared_lock(backstage):
            if cancel():raise InterruptedError("Cancelled before generation.")
            emit("Verifying approved Icon adapter",0,0);record["adapter"]=verify_adapter(root,trained);write_json(folder/"report.json",record)
            if not bridge.port_open():
                emit("Starting existing ComfyUI",0,0);bridge.start_comfy(root/"ComfyUI_windows_portable")
                deadline=time.monotonic()+180
                while not bridge.port_open():
                    if cancel():raise InterruptedError("Cancelled while waiting for ComfyUI.")
                    if time.monotonic()>deadline:raise RuntimeError("ComfyUI did not open its local port. Check its console, then retry.")
                    time.sleep(.5)
            if cancel():raise InterruptedError("Cancelled before generation.")
            emit("Preparing source photograph",0,0)
            prepared,prep=prepare(source,remove_background);prepared.save(folder/"prepared.png");record["preparation"]=prep
            if cancel():raise InterruptedError("Cancelled after preparation.")
            client=Client();schema=client.json("/object_info",timeout=45)
            # Inference itself verifies the dynamic graph, checks idle state,
            # submits exactly one job and cancels only that job.
            guide=None
            if photo_first:
                guide,guide_info=prepare_guide(root,folder,source,emit,cancel)
                if guide is not None and not supports_guide(schema):
                    guide_info.update(status="unsupported",reason="Installed ReferenceMultiLatent does not advertise a second image slot; only original photo submitted.")
                    guide=None
            else:guide_info={"status":"disabled"}
            record["source_guidance"]=guide_info
            kwargs={"strength":strength}
            if guide is not None:
                guide_info["status"]="ready"
                prompt+=" Reference image 1 is the only photograph and subject. Reference image 2 is a same-frame facial contour guide derived from that photograph, not a second subject. Preserve its spatial eye, eyebrow, nose, lip and jaw coordinates, without drawing schematic marks or adding objects."
                kwargs["guide"]=guide;record["prompt"]=prompt
            write_json(folder/"report.json",record)
            raw,meta=trained.infer(client,schema,prepared,prompt,seed,edge,ADAPTER,folder,cancel,emit,**kwargs)
            if guide is not None:guide_info["status"]="sent"
            if cancel():raise InterruptedError("Cancelled; raw output retained.")
            record["initial_raw"]=str(raw)
            raw,locked=likeness_lock(root,folder,raw,emit,cancel,lock_faces);record["likeness"]=locked
            if cancel():raise InterruptedError("Cancelled after likeness check.")
            # Optional previous single-face Mage workflow only if CPU lock did not apply.
            raw,correction=repair(root,folder,raw,source,seed,edge,emit,cancel,face_repair and locked["status"] not in ("accepted","partial_review"));record["correction"]=correction
            if cancel():raise InterruptedError("Cancelled after assessment.")
            with Image.open(raw) as im:proof(im).save(folder/"proof.png")
            try:
                from ..director8.legacy.quality import assess
                record["critic"]={"raw":assess(raw,folder/"prepared.png"),"proof":assess(folder/"proof.png",folder/"prepared.png")}
            except Exception as e:
                record["critic"]={"unavailable":str(e)}
            with Image.open(folder/"proof.png") as im:
                ink=im.convert("L").histogram()[0]/(im.width*im.height)
            record["proof_ink"]=ink
            if not .005<ink<.995:raise ValueError("Binary proof is blank or nearly solid; previous artwork unchanged. Raw output saved.")
            record["likeness_review_required"]=locked.get("status") in ("skipped","review_required","partial_review","rejected") or guide_info.get("status") in ("unavailable","unsupported")
            record.update(status="complete",raw=str(raw),proof=str(folder/"proof.png"),workflow=meta,threshold=128)
            emit("Ready for artist approval",1,1)
        return record
    except Exception as exc:
        record.update(status="cancelled" if cancel() or isinstance(exc,InterruptedError) else "failed",error=str(exc));return record
    finally:
        record["elapsed_seconds"]=round(time.monotonic()-start,2);write_json(folder/"report.json",record)

def save_approval(record,image,threshold,mode):
    if mode not in ("raw","binary"):raise ValueError("Unknown output mode.")
    folder=Path(record["folder"])
    image.save(folder/"approved.png","PNG")
    record.update(approved=True,approved_mode=mode,approved_threshold=threshold if mode=="binary" else None)
    write_json(folder/"report.json",record)
