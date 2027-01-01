"""Experimental source-latent Icon rendering using the installed ComfyUI.
No model downloads, adapter conversion, training or Understudy modifications.
"""
from pathlib import Path
from copy import deepcopy
from dataclasses import dataclass
import hashlib, io, json, math, sys, time, uuid, struct, ast
from PIL import Image, ImageOps, ImageFilter, ImageDraw
import numpy as np
if __package__:
    from .foreground import isolate
    from .reference_slot import supports_guide
else:
    from foreground import isolate
    from reference_slot import supports_guide
STYLE_PATH=Path(__file__).resolve().parent/"assets/icon-style-swatches.png"
STYLE_INSTRUCTION=(" Reference image 1 is the only subject and composition. Reference image 2 is a small swatch of abstract black-and-white mark-making; use only its smooth tapered contours, bold solid black shapes and white highlights. Do not copy the swatch layout, patches, hair or clothing into the photograph. No panels, collage, extra subjects or decorative strokes. Preserve the individual anatomy and pose of image 1.")

MODEL="flux3-image-klein-base-int8-convrot.safetensors"
ENCODER="qwen3vl_4b_int8_convrot.safetensors"
VAE="flux2-vae.safetensors"
ADAPTER="understudy-57babies-native-36ed2e5309715381.safetensors"
ADAPTER_SHA="5d72d5f32665cc0577d179344effa1b6e6fe8578d6b3edfb8d0c2769f2109dc6"
# Opt-in worker-local selection; the original global default is unchanged.
from contextvars import ContextVar
_ADAPTER_OVERRIDE=ContextVar("gold_adapter_override",default=None)
def effective_adapter():
    return _ADAPTER_OVERRIDE.get() or (ADAPTER,ADAPTER_SHA)

BASE_HEADER="f5241a7a375be3c37a949f1bf76f8fba8ff0ac5882b8c4ae20dd9f547d8244cb"
PROMPT=("Transform the supplied photograph into an Understudy Icon hand-engraving stencil. "
"Preserve the same people or animals, expressions, pose, facial proportions and accessories. "
"Redraw only the rendering: bold smooth tapered black shapes, sculpted white highlights, "
"clean white skin and simplified natural eyes, nose and mouth. Hair in flowing solid black "
"masses with long clean white highlights. Clothing in a few deliberate shadow shapes. "
"Remove background; pure white negative space. Pure black ink on white. "
"No crosshatching, stippling, gradients, photographic texture, duplicate subjects or invented features.")

@dataclass(frozen=True)
class Settings:
    edge:int=768
    seed:int=42
    denoise:float=.88
    cfg:float=1.5
    strength:float=1.0
    steps:int=24
    remove_background:bool=True
    auto_frame:bool=True
    visual_style:bool=False
    prompt_text:str=""
    portrait:bool=False
    portrait_guide:str=""
    auto_detail:bool=False
    all_six:bool=False
    art17:str=""
    landscape:bool=False
    subject18:str=""
    mouth_mode:str="auto"
    crop_mode:str="legacy"
    crop_box:tuple|None=None
    manual_mask_sha:str=""
    portrait29:bool=False
    def validate(self):
        from .crop24 import validate as validate_crop
        validate_crop(self)
        if type(self.portrait29) is not bool or (self.portrait29 and not self.portrait):raise ValueError("Portrait 29 requires Portraits.")
        if self.manual_mask_sha and (not self.remove_background or len(self.manual_mask_sha)!=64
                                    or any(c not in "0123456789abcdef" for c in self.manual_mask_sha)):
            raise ValueError("Invalid edited foreground mask settings.")
        if self.mouth_mode not in ("auto","closed","preserve"):raise ValueError("Unknown mouth guidance")
        if self.subject18:
            from .subjects18 import validate
            validate(self)
        if self.landscape and (self.portrait or self.portrait_guide or self.auto_detail or self.visual_style or (self.remove_background and not self.manual_mask_sha) or self.auto_frame or getattr(self,"all_six",False)):
            raise ValueError("Landscape requires the full source without style examples or portrait processing.")
        if self.all_six and (not self.visual_style or self.portrait_guide):
            raise ValueError("Select either all six or a single style guide.")
        if self.edge not in (512,640,768) or type(self.seed)!=int or not 0<=self.seed<2**63:raise ValueError("Invalid size or seed")
        if not math.isfinite(self.denoise) or not .50<=self.denoise<=.95:raise ValueError("Denoise must be 0.50–0.95")
        if not math.isfinite(self.cfg) or not 1<=self.cfg<=3:raise ValueError("CFG must be 1–3")
        if not isinstance(self.prompt_text,str) or len(self.prompt_text)>12000:raise ValueError("Invalid prompt text")
        if not math.isfinite(self.strength) or not .5<=self.strength<=1.:raise ValueError("Strength must be 0.5–1")
        if type(self.steps)!=int or not 16<=self.steps<=32:raise ValueError("Steps must be 16–32")

def previous_prompt(path):
    """Read only literal PROMPT from a sibling Python file; never execute it."""
    try:
        tree=ast.parse(Path(path).read_text(encoding="utf-8-sig"))
        for node in tree.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="PROMPT" for t in node.targets):
                v=ast.literal_eval(node.value)
                if isinstance(v,str) and v.strip() and len(v)<=12000:return v
    except (OSError,SyntaxError,ValueError,TypeError):pass
    return None

def read_photo(path):
    with Image.open(path) as im:
        a=ImageOps.exif_transpose(im).convert("RGBA")
    p=Image.new("RGBA",a.size,"white");p.alpha_composite(a);return p.convert("RGB")

def prepare(photo,edge):
    """Same-frame source and neutral monochrome initialization. No edge tracing."""
    scale=edge/max(photo.size)
    size=tuple(max(16,round(v*scale/16)*16) for v in photo.size)
    ref=photo.resize(size,Image.Resampling.LANCZOS)
    # Mild low-pass neutral starting image removes fine color noise; the true
    # reference remains unchanged apart from sampling-size resize.
    init=ImageOps.grayscale(ref).filter(ImageFilter.GaussianBlur(.8)).convert("RGB")
    return ref,init

def frame_subject(photo,matte,margin_fraction=.04):
    """Crop to same-frame foreground extent; pad white without rescaling.
    Includes every mask pixel above a low alpha cutoff, including separate
    people, pets, hands and accessories. No face crop or invented pixels.
    """
    if photo.size!=matte.size:raise ValueError("Framing mask size differs")
    if not 0<=margin_fraction<=.25:raise ValueError("Invalid framing margin")
    box=matte.convert("L").point(lambda x:255 if x>=16 else 0).getbbox()
    if box is None:raise ValueError("No foreground to frame.")
    crop=photo.crop(box)
    pad=max(4,round(max(crop.size)*margin_fraction))
    framed=ImageOps.expand(crop,border=pad,fill="white")
    return framed,{"status":"applied","source_size":list(photo.size),"crop_box":list(box),"padding":pad,"framed_size":list(framed.size),"note":"Foreground mask estimate; source edge clipping cannot be recovered."}

def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def verify(root):
    models=Path(root)/"ComfyUI_windows_portable/ComfyUI/models"
    base=models/"diffusion_models"/MODEL
    adapter,adapter_sha=effective_adapter()
    native=models/"loras"/adapter
    if not base.is_file() or not native.is_file():raise FileNotFoundError("Missing existing approved base or native adapter. Restore files from successful Icon test; this program never downloads or converts.")
    with base.open("rb") as f:
        raw=f.read(8)
        if len(raw)!=8:raise ValueError("Truncated base header")
        n=struct.unpack("<Q",raw)[0]
        if not 2<=n<=100_000_000:raise ValueError("Invalid base header size")
        data=f.read(n)
        if len(data)!=n:raise ValueError("Truncated base header")
    h=hashlib.sha256(raw+data).hexdigest()
    if h!=BASE_HEADER or digest(native)!=adapter_sha:raise ValueError("Installed base or adapter differs from previously successful Icon checkpoint; nothing changed.")
    return {"base":MODEL,"base_header_sha256":h,"adapter":adapter,"adapter_sha256":adapter_sha}

def graph(ref,init,size,settings,prefix,schema,validate_graph,style=None,mouth=None):
    settings.validate()
    w,h=size
    if min(size)<16 or w%16 or h%16:raise ValueError("Expected aligned canvas")
    if settings.visual_style:
        if not style:raise ValueError("Style reference required")
        if not supports_guide(schema):raise RuntimeError("Installed ReferenceMultiLatent does not advertise a second IMAGE slot. Uncheck Visual Icon guide to run baseline; no GPU job submitted.")
    elif style is not None:raise ValueError("Style reference supplied with visual guide disabled")
    text=(settings.prompt_text.strip() or PROMPT)+(STYLE_INSTRUCTION if settings.visual_style else "")
    if settings.portrait:
        from .portrait import DIRECTION,GUIDE
        text=DIRECTION+(" "+settings.prompt_text.strip() if settings.prompt_text.strip() else "")+(GUIDE if settings.visual_style else "")
    if not settings.subject18 and settings.visual_style and settings.portrait_guide:
        from .guide_library import direction
        text=direction(settings,text,PROMPT)
    if settings.all_six:
        from .six_guides import prompt,preflight
        preflight(schema)
        if not isinstance(style,list) or len(style)!=6 or not all(isinstance(x,str) and x for x in style) or len(set(style))!=6:
            raise ValueError("Six distinct style uploads required")
        text=prompt(settings,PROMPT)
    if settings.landscape:
        text=("Render the exact outdoor landscape in the supplied photograph as one black ink engraving on white paper. "
              "Keep the entire view, the original horizon, terrain contours, scale and viewpoint. "
              "Follow the shapes and boundaries in the source. Group foliage into distinct masses and retain the open sky. "
              "No added subjects, figures, lettering or decoration. "+settings.prompt_text.strip())
    if settings.subject18:
        from .subjects18 import direction as subject_direction
        text=subject_direction(settings)
    if settings.art17 in ("Adaptive ink","Intelligent ink","Portrait fidelity"):
        from .ink22 import direction as region_direction
        text+=region_direction(settings)
    elif settings.art17:
        from .quality17 import direction as art_direction
        text+=art_direction(settings.art17,settings.portrait)
    # Portrait 29.1 retains the exact original Icon subject and ink direction.
    # Only the source preparation and reference-resolution improvements remain.
    if settings.portrait:
        from .expression202 import direction as mouth_direction
        text+=mouth_direction(settings.mouth_mode,mouth)
    def n(kind,**inputs):return {"class_type":kind,"inputs":inputs}
    g={
        "2":n("CLIPLoader",clip_name=ENCODER,type="flux3",device="default"),
        "3":n("VAELoader",vae_name=VAE),
        "4":n("CLIPTextEncode",text=text,clip=["2",0]),
        "14":n("KSampler",seed=settings.seed,steps=settings.steps,cfg=settings.cfg,sampler_name="euler",scheduler="simple",denoise=settings.denoise,model=["60",0],positive=["17",0],negative=["17",1],latent_image=["62",0]),
        "8":n("VAEDecode",samples=["14",0],vae=["3",0]),
        "16":n("SaveImage",filename_prefix=prefix,images=["8",0]),
        "17":n("ReferenceMultiLatent",resolution="resize",**{"resolution.megapixels":round(w*h/1e6,3),"positive":["4",0],"negative":["58",0],"vae":["3",0],"images.image0":["54",0]}),
        "54":n("LoadImage",image=ref),
        "58":n("CLIPTextEncode",text="",clip=["2",0]),
        "59":n("UNETLoader",unet_name=MODEL,weight_dtype="default"),
        "60":n("UnderstudyStrictLoraV2",model=["59",0],lora_name=effective_adapter()[0],strength=settings.strength),
        "61":n("LoadImage",image=init),
        "62":n("VAEEncode",pixels=["61",0],vae=["3",0]),
    }
    if settings.visual_style:
        for i,value in enumerate(style if settings.all_six else [style],1):
            node=str(62+i)
            g[node]=n("LoadImage",image=value)
            g["17"]["inputs"]["images.image"+str(i)]=[node,0]
    if settings.visual_style or settings.portrait29:
        res=schema.get("ReferenceMultiLatent",{}).get("input",{}).get("required",{}).get("resolution",[])
        if len(res)>1 and isinstance(res[1],dict) and any(x.get("key")=="keep resolution" for x in res[1].get("options",[])):
            g["17"]["inputs"]["resolution"]="keep resolution"
            g["17"]["inputs"].pop("resolution.megapixels",None)
    # Existing working graph uses flattened dynamic inputs. Validate output
    # contract before adapting its schema, and allow actual server validation.
    s=deepcopy(schema);r=s.get("ReferenceMultiLatent",{})
    if r.get("output",[])[:3]!=["CONDITIONING","CONDITIONING","LATENT"]:raise RuntimeError("Installed reference node contract differs")
    r["input"]={"required":{"resolution":[["resize"]],"resolution.megapixels":["FLOAT"],"positive":["CONDITIONING"],"negative":["CONDITIONING"],"vae":["VAE"],"images.image0":["IMAGE"]}}
    if settings.visual_style:
        for i in range(1,7 if settings.all_six else 2):
            r["input"]["required"]["images.image"+str(i)]=["IMAGE"]
    if g["17"]["inputs"]["resolution"]=="keep resolution":
        r["input"]["required"]["resolution"]=[["keep resolution"]]
        r["input"]["required"].pop("resolution.megapixels",None)
    validate_graph(g,s)
    return g

def proof(raw,threshold=128):
    if not 1<=threshold<=254:raise ValueError("Invalid threshold")
    gray=raw.convert("L")
    a=np.asarray(gray,dtype=np.uint8)
    med=np.asarray(gray.filter(ImageFilter.MedianFilter(3)),dtype=np.uint8)
    # Preserve definite black/white marks exactly; only regularize ambiguous
    # gray texture. No global blur of the eyes, lines or silhouette.
    tone=np.where((a>55)&(a<220),med,a)
    return Image.fromarray(np.where(tone<threshold,0,255).astype(np.uint8)).convert("RGB")

def png(im):
    f=io.BytesIO();im.save(f,format="PNG");return f.getvalue()

def sheet(source,raw,binary,path,prepared=None):
    canvas=Image.new("RGB",(1600 if prepared is not None else 1200,580),"#f8f3f5")
    draw=ImageDraw.Draw(canvas)
    items=[("Source",source)]
    if prepared is not None:items.append(("Prepared composition",prepared))
    items.extend([("AI illustration",raw),("Binary print proof",binary)])
    for i,(name,im) in enumerate(items):
        draw.text((400*i+12,10),name,fill="black")
        pic=ImageOps.contain(im.convert("RGB"),(380,540))
        canvas.paste(pic,(400*i+(400-pic.width)//2,30+(540-pic.height)//2))
    canvas.save(path)

def dependencies(root):
    sys.path.insert(0,str(Path(root)/"understudy"))
    from understudy2.director8.klein_core import Client,validate_graph,result_entry
    from understudy2.director8.ensemble import shared_lock
    return Client,validate_graph,result_entry,shared_lock

def ensure_idle(client):
    q=client.json("/queue")
    if any(q.get(k) for k in ("queue_running","queue_pending")):raise RuntimeError("ComfyUI is busy. No job submitted.")

def generate(root,source_path,settings=Settings(),emit=print,*,deps=None,verify_fn=verify,isolate_fn=isolate,clock=time.monotonic,sleep=time.sleep,cancel=lambda:False,detail_parent=None,crop_analysis=None,manual_mask=None):
    from .progress16 import Live,Update
    live=None
    root=Path(root);settings.validate()
    source=source_path.convert("RGB").copy() if isinstance(source_path,Image.Image) else read_photo(source_path)
    if bool(settings.manual_mask_sha)!=bool(manual_mask):
        raise ValueError("Edited background mask missing or not selected. Open the background editor again.")
    if manual_mask is not None:
        manual_mask.image(source,settings.manual_mask_sha)
    folder=(Path(detail_parent) if detail_parent is not None else root/"backstage/output/icon-gold-studio")/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
    if not (root/"backstage").is_dir():raise FileNotFoundError("Backstage not found in project root")
    folder.mkdir(parents=True)
    source.save(folder/"source.png")
    if isinstance(source_path,Image.Image):source_path=folder/"source.png"
    report={"status":"preflight","settings":settings.__dict__,"source":str(source_path),"method":"reference conditioning + photo VAE latent; no landmark warp","folder":str(folder)}
    def save(): (folder/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    save()
    try:
        Client,validate,result_entry,shared_lock=deps or dependencies(root)
        with shared_lock(root/"backstage"):
            if cancel():raise InterruptedError("Cancelled before generation.")
            emit("Checking installed Icon adapter and ComfyUI…")
            report["model"]=verify_fn(root)
            client=Client();schema=client.json("/object_info",timeout=45)
            ensure_idle(client)
            if settings.visual_style and not supports_guide(schema):
                raise RuntimeError("Installed ReferenceMultiLatent does not advertise a second IMAGE slot. Uncheck Visual Icon guide to use baseline. No GPU job submitted.")
            if settings.portrait29 or settings.crop_mode!="legacy" or crop_analysis is not None or manual_mask is not None:
                from .crop24 import analysis_key,analyze,compose,visible_guidance
                reused=crop_analysis is not None and crop_analysis.key==analysis_key(source,settings)
                analysis=crop_analysis if reused else analyze(root,source,source_path,folder,settings,emit,cancel,isolate_fn=isolate_fn,manual_mask=manual_mask)
                analysis.restore(folder)
                boxes=analysis.boxes
                matte=analysis.matte
                report["foreground"]=analysis.foreground
                if analysis.warning:report["portrait_detection_warning"]=analysis.warning
                prepared,report["framing"]=compose(analysis,settings)
                boxes=visible_guidance(analysis,report["framing"],folder)
                report["framing"]["preview_reused"]=reused
                if settings.portrait29 and analysis.map_bytes:
                    report["portrait29_search"]=json.loads(analysis.map_bytes).get("portrait29_search",{})
                emit("Framing · "+report["framing"].get("mode",settings.crop_mode))
                if cancel():raise InterruptedError("Cancelled before rendering.")
            else:
                matte=None
                boxes=[]
                if settings.portrait:
                    from .portrait import detect
                    emit("Locating faces in the original photograph on CPU…")
                    try:boxes=detect(root,folder,cancel)
                    except InterruptedError:raise
                    except Exception as exc:report["portrait_detection_warning"]=str(exc)
                    if cancel():raise InterruptedError("Cancelled before portrait rendering")
                if settings.remove_background:
                    emit("Removing background on CPU using existing local model…")
                    prepared,matte,report["foreground"]=isolate_fn(source_path,source,root)
                    matte.save(folder/"foreground-mask.png")
                    prepared.save(folder/"foreground.png")
                    if settings.auto_frame and not settings.portrait:
                        prepared,report["framing"]=frame_subject(prepared,matte)
                    else:report["framing"]={"status":"disabled"}
                else:
                    prepared=source.copy();report["foreground"]={"status":"disabled"}
                    report["framing"]={"status":"skipped","reason":"No foreground mask"}
                if settings.portrait and settings.auto_frame:
                    from .portrait import frame
                    prepared,report["framing"]=frame(prepared,matte,boxes)
                    emit("Portrait crop · "+str(report["framing"]["detected_faces"])+" faces found")
            prepared.save(folder/"prepared.png")
            ref,init=prepare(prepared,settings.edge)
            if settings.portrait:
                from .portrait import ink_start
                from .quality12 import prepare as quality_start
                from .quality14 import start as underlay
                geometry=dict(report["framing"],source_size=list(source.size))
                init=quality_start(ref,boxes,geometry,folder,report)
                init=underlay(ref,init,geometry,folder,report)
                report["quality_version"]="23.1"
                report["face_tone_regions"]=len(boxes)
                report["method"]="Portrait / original color reference and landmark-guided ink start"
            from .expression202 import guidance as mouth_guidance
            report["mouth_guidance"]=mouth_guidance(folder,settings,report["framing"],source.size)
            ref.save(folder/"reference.png");init.save(folder/"init.png")
            save()
            graph("doctor-ref.png","doctor-init.png",ref.size,settings,"doctor",schema,validate,style=[f"doctor-{i}.png" for i in range(6)] if settings.all_six else "doctor-style.png" if settings.visual_style else None)
            if settings.all_six:
                from .six_guides import prepare as six_prepare
                samples=six_prepare(folder)
            if cancel():raise InterruptedError("Cancelled before upload.")
            emit("Uploading same-frame photograph and monochrome starting image…")
            ref_id=client.upload(png(ref));init_id=client.upload(png(init))
            style_id=None
            if settings.all_six:
                style_id=[]
                report["visual_style"]={"mode":"all_six","status":"uploading","references":[info for _,info in samples]}
                for sample,info in samples:
                    if cancel():raise InterruptedError("Cancelled during guide upload.")
                    emit("Uploading guide "+info["name"])
                    value=client.upload(png(sample))
                    style_id.append(value)
                    info["upload"]=value
                report["visual_style"]["status"]="sent"
            elif settings.visual_style:
                if settings.portrait or settings.portrait_guide:
                    from .portrait import guide
                    sample=guide(settings.portrait_guide)
                else:sample=read_photo(STYLE_PATH)
                sample.save(folder/"style-reference.png")
                style_id=client.upload(png(sample))
                report["visual_style"]={"status":"sent","source":Path(settings.portrait_guide).name if settings.portrait_guide else ("full engraving example" if settings.portrait else "bundled abstract swatches"),"sha256":digest(folder/"style-reference.png"),"size":list(sample.size)}
            else:report["visual_style"]={"status":"disabled"}
            if settings.subject18:
                if settings.visual_style:
                    report["visual_style"].update(source=Path(settings.portrait_guide).name,sha256=digest(folder/"style-reference.png"))
                report["subject_selection"]={"subject":settings.subject18,"guide":Path(settings.portrait_guide).name if settings.visual_style else None,"style_count":int(settings.visual_style)}
            g=graph(ref_id,init_id,ref.size,settings,"icon-gold/"+folder.name,schema,validate,style=style_id,mouth=report["mouth_guidance"])
            (folder/"workflow.json").write_text(json.dumps(g,indent=2),encoding="utf8")
            ensure_idle(client)
            if cancel():raise InterruptedError("Cancelled before submission.")
            report["status"]="submitting";save()
            live=Live(client,emit)
            try:pid=client.submit(g)
            except Exception as exc:raise RuntimeError("Submission outcome uncertain. Check ComfyUI queue before retrying.") from exc
            report.update(status="rendering",prompt_id=pid);save()
            live.start(pid)
            deadline=clock()+1800;missing=0;cancel_sent=False
            while clock()<deadline:
                if cancel() and not cancel_sent:
                    emit(client.cancel(pid));cancel_sent=True
                live.drain()
                hist=client.history(pid)
                entry=result_entry(hist) if hist else None
                if entry:
                    live.drain();emit(Update("Loading generated image",97))
                    data=client.image(entry)
                    with Image.open(io.BytesIO(data)) as im:
                        if im.format!="PNG":raise ValueError("Expected PNG")
                        raw=im.convert("RGB")
                    raw.save(folder/"raw.png")
                    if cancel_sent or cancel():raise InterruptedError("Cancelled; raw candidate retained, Studio unchanged.")
                    if raw.size!=ref.size:raise RuntimeError("Unexpected canvas dimensions; raw saved for inspection.")
                    binary=proof(raw);binary.save(folder/"proof.png")
                    sheet(source,raw,binary,folder/"comparison.png",prepared)
                    ink=binary.convert("L").histogram()[0]/(binary.width*binary.height)
                    if settings.portrait29:
                        from .portrait29 import diagnostics
                        report["portrait29_review"]=diagnostics(raw,ref)
                    report.update(status="review" if .005<ink<.995 else "review_failed_blank_or_solid",ink_fraction=ink,likeness_verified=False,proof=str(folder/"proof.png"),raw=str(folder/"raw.png"))
                    save();emit("Artwork saved. Review likeness and engraving shapes.");return folder
                q=client.json("/queue")
                present=any(x[1]==pid for k in ("queue_running","queue_pending") for x in q.get(k,[]))
                missing=0 if present or hist else missing+1
                if missing>=5:raise RuntimeError("Job missing from queue/history; inspect ComfyUI.")
                sleep(1)
            raise TimeoutError("Job may still be running. Inspect ComfyUI before retrying; no job interrupted.")
    except Exception as exc:
        report.update(status="cancelled" if cancel() or isinstance(exc,InterruptedError) else "failed",error=str(exc));save();raise
    finally:
        if live is not None:live.close()
