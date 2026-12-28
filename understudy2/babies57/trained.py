"""Paired 57 Babies pilot; uses the recovered strict FLUX.3 native conversion.
Only the current photograph is uploaded. Never sends the Banjo atlas."""
from pathlib import Path
from copy import deepcopy
import hashlib, io, json, os, queue, tempfile, threading, time, uuid
from PIL import Image
from . import bridge, convert_native as conv

ENGINE="57 Babies · Trained FLUX.3"
MODEL="flux3-image-klein-base-int8-convrot.safetensors"
ENCODER="qwen3vl_4b_int8_convrot.safetensors"
VAE="flux2-vae.safetensors"
NODE="UnderstudyStrictLoraV2"
SUBJECTS=("General","Portrait","Animal","Architecture","Botanical","Group","Still life")
STYLES=json.loads(Path(__file__).with_name("trained_styles.json").read_text("utf8"))

def default_checkpoint():
    return bridge.ROOT.parent/"rehearsal/training_runs/57babies-v3/adapter/pytorch_lora_weights.safetensors"

def adapter_name(checkpoint):
    return "understudy-57babies-native-"+conv.digest(checkpoint)[:16]+".safetensors"

def prepare_adapter(comfy,checkpoint):
    """Verify and convert exactly, preserving original weights and other adapters."""
    comfy=Path(comfy);checkpoint=Path(checkpoint)
    if not checkpoint.is_file():
        raise FileNotFoundError("Final trained adapter not found: "+str(checkpoint))
    base=comfy/"models/diffusion_models"/MODEL
    if not base.is_file():raise FileNotFoundError("Existing FLUX.3 base missing: "+str(base))
    name=adapter_name(checkpoint)
    folder=comfy/"models/loras"
    if not folder.is_dir():raise FileNotFoundError(str(folder))
    dest=folder/name
    sha=conv.digest(checkpoint)
    tensors,meta=conv.load_adapter(checkpoint)
    h,_,base_header=conv.header(base)
    pairs,report=conv.convert(tensors,meta,conv.target_shapes(h))
    # Deterministic bytes, including alpha and exact original/module mapping.
    fd,tmp=tempfile.mkstemp(prefix=".57babies-",suffix=".tmp",dir=folder);os.close(fd)
    try:
        conv.save(tmp,pairs,{"format":"pt","source_sha256":sha,"base_header_sha256":base_header})
        converted=conv.digest(tmp)
        if dest.exists():
            if conv.digest(dest)!=converted:raise RuntimeError("Existing converted file differs; preserve it and inspect: "+str(dest))
        else:
            # Same-directory NTFS/POSIX hard link publishes complete bytes
            # atomically and refuses to overwrite an existing name.
            try:os.link(tmp,dest)
            except FileExistsError:
                if conv.digest(dest)!=converted:raise RuntimeError("Concurrent adapter differs: "+str(dest))
        return dict(report,adapter=name,source_sha256=sha,converted_sha256=converted,
                    base_header_sha256=base_header,base_name=MODEL)
    finally:Path(tmp).unlink(missing_ok=True)

def prompt(data):
    if data.get("parent"):raise ValueError("The trained pilot learned photo-to-stencil only. Choose Mage or Klein for revisions.")
    if data["mode"]!="Stencil":raise ValueError("The trained 57 Babies pilot learned black and white only. Choose Stencil, or Mage/Klein for color.")
    if type(data.get("base")) is not int or str(data["base"]) not in STYLES:raise ValueError("Select one of the 57 trained styles.")
    i=data["base"];name=STYLES[str(i)]
    expected=f"{i:02d}  {name}"
    if data["style"]!=expected:raise ValueError("Installed style name does not match training data: "+expected)
    subject=data.get("subject","General")
    if subject not in SUBJECTS:raise ValueError("Choose a subject.")
    descriptor={"General":"","Group":"group portrait ","Still life":"still life "}.get(subject,subject.lower()+" ")
    text=f"Transform the supplied {descriptor}photograph into an Understudy style {i:02d} {name} black and white stencil. Preserve subject likeness, anatomy, expression, pose, proportions, visible lettering and composition. Apply the rendering technique without inventing objects or features."
    if data.get("notes","").strip():text+=" Artist direction: "+data["notes"].strip()
    return text

def graph(image,text,seed,width,height,prefix,schema,adapter,strength=1.0,guide=None):
    import math
    if not math.isfinite(strength) or not .5<=strength<=1.:raise ValueError('Invalid adapter strength.')
    from ..director8.klein_core import validate_graph
    if not (0<=seed<2**63 and min(width,height)>0):raise ValueError("Invalid source dimensions or seed.")
    def n(kind,**inputs):return dict(class_type=kind,inputs=inputs)
    # The recovered successful Icon graph, with equivalent sampler/save IDs
    # shared by the existing Director client. 20 steps for this BASE model.
    g={
     "2":n("CLIPLoader",clip_name=ENCODER,type="flux3",device="default"),
     "3":n("VAELoader",vae_name=VAE),
     "4":n("CLIPTextEncode",text=text,clip=["2",0]),
     "14":n("KSampler",seed=seed,steps=20,cfg=1.0,sampler_name="euler",scheduler="simple",denoise=1.0,model=["60",0],positive=["17",0],negative=["17",1],latent_image=["17",2]),
     "8":n("VAEDecode",samples=["14",0],vae=["3",0]),
     "16":n("SaveImage",filename_prefix=prefix,images=["8",0]),
     "17":n("ReferenceMultiLatent",resolution="resize",**{"resolution.megapixels":round(width*height/1e6,3),"positive":["4",0],"negative":["58",0],"vae":["3",0],"images.image0":["54",0]}),
     "54":n("LoadImage",image=image),
     "58":n("CLIPTextEncode",text="",clip=["2",0]),
     "59":n("UNETLoader",unet_name=MODEL,weight_dtype="default"),
     "60":n(NODE,model=["59",0],lora_name=adapter,strength=strength),
    }
    if guide is not None:
        from ..icon_live.guide_slot import supports_guide
        if not supports_guide(schema):raise RuntimeError('Second reference input is not advertised.')
        g['61']=n('LoadImage',image=guide)
        g['17']['inputs']['images.image1']=['61',0]
    s=deepcopy(schema)
    # Native ReferenceMultiLatent has dynamic input groups in some builds.
    # The user's recorded working API graph supplies these exact flattened keys.
    # For that node only, use the documented output slots and input names for
    # local link checks; the running server validates actual dynamic ports.
    ref=s.get("ReferenceMultiLatent")
    if not ref:raise RuntimeError("ReferenceMultiLatent is not available in installed ComfyUI.")
    if ref.get("output",[])[:3]!=["CONDITIONING","CONDITIONING","LATENT"]:
        raise RuntimeError("ReferenceMultiLatent output contract changed.")
    ref["input"]={"required":{"resolution":[["resize"]],"resolution.megapixels":["FLOAT"],"positive":["CONDITIONING"],"negative":["CONDITIONING"],"vae":["VAE"],"images.image0":["IMAGE"]}}
    if guide is not None:ref['input']['required']['images.image1']=['IMAGE']
    validate_graph(g,s)
    return g

def infer(client,schema,image,prompt_text,seed,edge,adapter,folder,cancel,emit,websocket=True,strength=1.0,guide=None):
    from ..director8.klein_core import dimensions, result_entry, WebSocket
    from ..director8.native import check,Cancelled
    def idle():
        q=client.json("/queue")
        if any(q.get(k) for k in ("queue_running","queue_pending")):raise RuntimeError("ComfyUI has other work queued; wait before generating.")
    w,h=dimensions(image.width,image.height,edge)
    # The source is the only conditioning image. The graph handles resize.
    check(cancel);idle()
    graph("doctor.png",prompt_text,seed,w,h,"doctor",schema,adapter,strength,"guide-doctor.png" if guide is not None else None)
    data=io.BytesIO();image.convert("RGB").save(data,"PNG")
    upload=client.upload(data.getvalue())
    guide_upload=None
    if guide is not None:
        if guide.size!=image.size:raise ValueError("Source and guide framing differ.")
        check(cancel);data=io.BytesIO();guide.convert("RGB").save(data,"PNG");guide_upload=client.upload(data.getvalue())
    g=graph(upload,prompt_text,seed,w,h,"57babies/"+uuid.uuid4().hex,schema,adapter,strength,guide_upload)
    folder=Path(folder)
    (folder/"graph.json").write_text(json.dumps(g,indent=2),"utf8")
    events=queue.Queue();ws=None
    try:
        if websocket:
            try:
                ws=WebSocket(client.port,client.id)
                def listen():
                    try:
                        for m in ws.messages():events.put(m)
                    except Exception:pass
                threading.Thread(target=listen,daemon=True).start()
            except Exception:ws=None
        check(cancel);idle()
        try:pid=client.submit(g)
        except Exception as exc:raise RuntimeError("Submission uncertain; inspect the ComfyUI queue before retrying.") from exc
        (folder/"submission.json").write_text(json.dumps({"prompt_id":pid}),"utf8")
        emit("FLUX.3 base · loading model and generating",0,20)
        sent=False;missing=0;failures=0
        while True:
            while not events.empty():
                m=events.get();d=m.get("data",{})
                if m.get("type")=="progress" and d.get("prompt_id")==pid and str(d.get("node","14"))=="14":
                    emit("Trained FLUX.3 sampling",d.get("value",0),d.get("max",20))
            if cancel() and not sent:
                emit(client.cancel(pid),0,0);sent=True
            try:hist=client.history(pid);failures=0
            except Exception:
                failures+=1
                if failures>=5:raise RuntimeError("Lost connection to submitted job "+pid+"; inspect queue.")
                time.sleep(1);continue
            if hist:
                try:entry=result_entry(hist)
                except RuntimeError as exc:
                    if sent:raise Cancelled("Cancelled.") from exc
                    raise
                if entry:
                    raw=client.image(entry)
                    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):raise ValueError("Expected PNG result.")
                    with Image.open(io.BytesIO(raw)) as im:im.verify()
                    path=folder/"raw.png";path.write_bytes(raw)
                    if sent or cancel():raise Cancelled("Cancelled; uncommitted raw result preserved in run folder.")
                    return path,{"prompt_id":pid,"workflow":g,"cached":False}
            q=client.json("/queue")
            present=any(x[1]==pid for k in ("queue_running","queue_pending") for x in q.get(k,[]))
            missing=0 if present or hist else missing+1
            if missing>=5:
                if sent:raise Cancelled("Cancelled.")
                raise RuntimeError("Submitted job disappeared; inspect ComfyUI history.")
            time.sleep(.35)
    finally:
        if ws:ws.close()

def run(source,reference,data,archive,root,emit,cancel):
    from ..director8.native import check,Cancelled
    from ..director8.klein_core import Client
    from ..director8.ensemble import shared_lock
    from ..costumes.takes import finish
    from .studio import atomic_json
    p=prompt(data);folder=Path(root)/"output"/"57babies-trained"/uuid.uuid4().hex
    folder.mkdir(parents=True);source.save(folder/"source.png")
    rec={"status":"running","takes":[],"prompt":p}
    atomic_json(folder/"report.json",rec);records=[];start=time.monotonic()
    try:
        check(cancel)
        with shared_lock(root):
            emit("Verifying final trained checkpoint and FLUX.3 base",0,0)
            info=prepare_adapter(bridge.COMFY/"ComfyUI",default_checkpoint())
            client=Client();schema=client.json("/object_info",timeout=45)
            path,meta=infer(client,schema,reference,p,data["seed"],data["edge"],info["adapter"],folder,cancel,emit)
            check(cancel)
            with Image.open(path) as im:raw=im.convert("RGB")
            proof=finish(raw,data["threshold"]);ink=proof.convert("L").histogram()[0]/(proof.width*proof.height)
            detail=dict(data,prompt=p,engine=ENGINE,operation="Paired trained FLUX.3 pilot",workflow=meta,adapter=info,seconds=round(time.monotonic()-start,2),run_folder=str(folder),ink_fraction=ink,technical_warning="Check missing detail or heavy shadows." if not .01<=ink<=.65 else "")
            record=archive.add(source,raw,None,detail);records.append(record)
            rec["takes"].append({"id":record[1]["id"],"archive":str(record[0])})
            rec["status"]="complete";emit("Saved trained stencil",20,20)
    except Exception as exc:
        rec.update(status="cancelled" if isinstance(exc,Cancelled) else "failed",error=str(exc))
    finally:
        rec["elapsed_seconds"]=round(time.monotonic()-start,2);atomic_json(folder/"report.json",rec)
    return records,rec
