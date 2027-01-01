"""Prepare a new photograph for the existing Icon worker, without local inference."""
import copy, json, time, uuid, os, shutil
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter
from . import drive_worker as worker

PROMPT = (
    "Understudy Icon black and white engraving of the supplied photograph. "
    "Draw intentional solid black shapes and white openings, not a photograph. "
    "Faithful likeness, expression, anatomy, proportions, pose and observed overlaps. "
    "Preserve source-relative material values: light surfaces predominantly white with selective "
    "black structural contours and observed shadows; retain darker materials. "
    "Smooth tapered contours and selective solid shadows, white background. "
    "Pure black and white; no gray, gradients, hatching, stippling or invented details."
)
def read_photo(path):
    with Image.open(path) as im:
        return normalize(im)
def normalize(im):
    if im.width*im.height>60_000_000:raise ValueError("Photo exceeds 60 megapixels. Resize it first.")
    a=ImageOps.exif_transpose(im).convert("RGBA")
    p=Image.new("RGBA",a.size,"white");p.alpha_composite(a)
    return p.convert("RGB")
def prepare(photo,edge=768):
    # Same neutral initialization as the supplied Icon engine source.
    if edge not in (512,768,1024):raise ValueError("Choose 512, 768 or 1024 pixels.")
    scale=edge/max(photo.size)
    size=tuple(max(16,round(v*scale/16)*16) for v in photo.size)
    ref=photo.resize(size,Image.Resampling.LANCZOS)
    init=ImageOps.grayscale(ref).filter(ImageFilter.GaussianBlur(.8)).convert("RGB")
    return ref,init
def graph(size,notes="",seed=42,steps=20,denoise=.9,cfg=1.5,strength=1.):
    if len(notes)>10000:raise ValueError("Keep engraving instructions under 10,000 characters.")
    g={n:{"class_type":cls,"inputs":copy.deepcopy(worker.FIXED.get(n,{}))} for n,cls in worker.CLASSES.items()}
    for nid,(key,val) in worker.MODELS.items():g[nid]["inputs"][key]=val
    vals={"4":{"text":PROMPT+("\nArtist instructions: "+notes.strip() if notes.strip() else "")},
          "58":{"text":""},"14":{"seed":seed,"steps":steps,"cfg":cfg,"denoise":denoise},
          "16":{"filename_prefix":"icon-photo"},"17":{"resolution.megapixels":round(size[0]*size[1]/1e6,3)},
          "54":{"image":"reference.png"},"61":{"image":"init.png"},"60":{"strength":strength}}
    # Very thin images can be below the worker's supported conditioning area.
    for n,v in vals.items():g[n]["inputs"].update(v)
    return worker.validate(g)
def stage(photo,root,notes="",edge=768,**settings):
    ref,init=prepare(photo,edge);g=graph(ref.size,notes,**settings)
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    folder=root/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:12]);folder.mkdir()
    try:
        photo.save(folder/"source.png");ref.save(folder/"reference.png");init.save(folder/"init.png")
        (folder/"workflow.json").write_text(json.dumps(g,indent=2),encoding="utf-8")
        (folder/"photo-job.json").write_text(json.dumps({"style":"Icon","edge":edge,"notes":notes,"settings":settings,
            "method":"original photo reference + grayscale blurred VAE start; no background removal or local generation"}),encoding="utf-8")
        # Validate the request before trying any network action.
        worker.bundle(folder)
    except Exception:
        shutil.rmtree(folder);raise
    return folder
def proof(raw,threshold=128):
    # Equivalent to original Icon proof: median-filter only ambiguous grays.
    threshold=int(threshold)
    if not 1<=threshold<=254:raise ValueError("Invalid proof threshold.")
    gray=raw.convert("L");med=gray.filter(ImageFilter.MedianFilter(3))
    ambiguous=gray.point([255 if 55<i<220 else 0 for i in range(256)])
    tone=Image.composite(med,gray,ambiguous)
    return tone.point([0 if i<threshold else 255 for i in range(256)]).convert("RGB")
def save_proof(raw_path,threshold):
    raw_path=Path(raw_path);dest=raw_path.parent/"proof.png"
    with Image.open(raw_path) as raw:result=proof(raw,threshold)
    tmp=dest.with_name(".proof-"+uuid.uuid4().hex+".png")
    try:result.save(tmp);os.replace(tmp,dest)
    finally:tmp.unlink(missing_ok=True)
    return dest
