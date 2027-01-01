"""CPU-only binary proof laboratory. Artist approval remains manual."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, math, re, uuid
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

VERSION="2.0"
THRESHOLDS=(64,80,96,112,128)
LIMIT=4096

def gray(im):
    rgba=im.convert("RGBA")
    white=Image.new("RGBA",im.size,"white")
    white.alpha_composite(rgba)
    return white.convert("L")

def read_image(path):
    with Image.open(path) as im:
        if min(im.size)<16 or max(im.size)>LIMIT:raise ValueError("Expected an image 16–4096 pixels per side.")
        return im.convert("RGB").copy()

def threshold_value(v):
    if type(v) is not int or not 1<=v<=254:raise ValueError("Threshold must be an integer 1–254.")
    return v

def tones(raw):
    im=gray(raw);a=np.asarray(im)
    med=np.asarray(im.filter(ImageFilter.MedianFilter(3)))
    return a,np.where((a>55)&(a<220),med,a)

def binary(mask):
    return Image.fromarray(np.where(mask,0,255).astype(np.uint8)).convert("RGB")

def global_proof(raw,threshold):
    _,t=tones(raw)
    return binary(t<threshold_value(threshold))

def adaptive_proof(raw,threshold=96,span=32,radius=12):
    """Bounded local threshold reduction, not generative reconstruction.
    White paper cannot acquire ink above the base threshold. Deep raw black
    may remain black; no recovered information is claimed where raw is flat.
    """
    threshold=threshold_value(threshold)
    if type(span) is not int or not 0<=span<=64 or type(radius) is not int or not 2<=radius<=40:
        raise ValueError("Invalid adaptive span/radius.")
    a,t=tones(raw)
    local=np.asarray(gray(raw).filter(ImageFilter.GaussianBlur(radius)),dtype=np.float32)
    # Lower cutoff in dark neighborhoods; never increase above the base cutoff.
    cutoff=np.maximum(1,threshold-span*np.clip((180-local)/140,0,1))
    return binary(t<cutoff)

def parse_region(values):
    if len(values)!=6:raise ValueError("Region: NAME X0 Y0 X1 Y1 THRESHOLD.")
    name,*coords,cut=values
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}",name):raise ValueError("Invalid region name.")
    box=tuple(float(v) for v in coords)
    if not all(math.isfinite(v) for v in box) or not(0<=box[0]<box[2]<=1 and 0<=box[1]<box[3]<=1):
        raise ValueError("Region must use normalized coordinates inside 0–1.")
    return {"name":name,"box":box,"threshold":threshold_value(int(cut))}

def region_pixels(box,size):
    w,h=size
    x,y,X,Y=[round(v*(w if i%2==0 else h)) for i,v in enumerate(box)]
    if X-x<8 or Y-y<8:raise ValueError("Region too small (minimum 8 pixels).")
    return x,y,X,Y

def validated_regions(regions,size):
    out=[];names=set()
    if len(regions)>12:raise ValueError("At most 12 regions.")
    for r in regions:
        q=parse_region([r["name"],*r["box"],r["threshold"]]);p=region_pixels(q["box"],size)
        if q["name"] in names:raise ValueError("Duplicate region name.")
        for old in out:
            a,b,A,B=old["pixels"];x,y,X,Y=p
            if max(a,x)<min(A,X) and max(b,y)<min(B,Y):raise ValueError("Regions overlap; use non-overlapping boxes.")
        names.add(q["name"]);out.append({**q,"pixels":p})
    return out

def regional_proof(raw,regions,base=96,feather=8):
    """Apply manual region thresholds, fading only inside each rectangle.
    Outside regions is pixel-identical to the same global base proof.
    """
    base=threshold_value(base)
    if type(feather) is not int or not 0<=feather<=64:raise ValueError("Invalid feather.")
    _,t=tones(raw);out=t<base
    for r in validated_regions(regions,raw.size):
        x,y,X,Y=r["pixels"];h,w=Y-y,X-x
        if feather:
            dx=np.minimum(np.arange(w)+.5,w-np.arange(w)-.5)
            dy=np.minimum(np.arange(h)+.5,h-np.arange(h)-.5)
            blend=np.minimum(1,np.minimum(dy[:,None],dx[None,:])/feather)
        else:blend=1.
        cutoff=base+(r["threshold"]-base)*blend
        out[y:Y,x:X]=t[y:Y,x:X]<cutoff
    return binary(out)

def resolve(root,run):
    base=(Path(root)/"backstage/output/icon-gold-studio").resolve()
    if not run or Path(run).name!=run or run in (".",".."):raise ValueError("Supply a saved Icon run ID, not a path.")
    p=(base/run).resolve()
    if p.parent!=base or not p.is_dir():raise ValueError("Saved Icon run not found: "+run)
    return p

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def load(run):
    paths={k:run/(k+".png") for k in ("reference","raw","proof")}
    for p in paths.values():
        if not p.is_file():raise ValueError("Missing saved artifact: "+p.name)
    hashes={k:digest(p) for k,p in paths.items()}
    ims={k:read_image(p) for k,p in paths.items()}
    if len({im.size for im in ims.values()})!=1:raise ValueError("Reference, raw and proof must have matching dimensions.")
    if np.any((np.asarray(ims["proof"])!=0)&(np.asarray(ims["proof"])!=255)) or not np.all(np.asarray(ims["proof"])==np.asarray(ims["proof"])[:,:,:1]):
        raise ValueError("Saved proof is not strictly black and white.")
    return paths,hashes,ims

def measure(source,raw,proof,original,regions):
    from ..auditor.critical import image_metrics
    p=np.asarray(proof.convert("L"));o=np.asarray(original.convert("L"))
    m=image_metrics(source,raw,proof)
    m["black_fraction_native"]=round(float((p==0).mean()),5)
    m["nonbinary_fraction_native"]=round(float(((p!=0)&(p!=255)).mean()),5)
    m["black_pixels_removed_vs_saved"]=int(((o==0)&(p==255)).sum())
    m["black_pixels_added_vs_saved"]=int(((o==255)&(p==0)).sum())
    # A raw dark pixel is not necessarily an artistic requirement; count for review.
    a=np.asarray(gray(raw));s=np.asarray(gray(source))
    m["raw_deep_dark_opened"]=int(((a<=35)&(p==255)&(o==0)).sum())
    m["source_nearwhite_black_pixels"]=int(((s>=245)&(p==0)).sum())
    m["regions"]=[]
    for r in regions:
        x,y,X,Y=r["pixels"]
        m["regions"].append({"name":r["name"],"box":list(r["box"]),
            "raw_dark_fraction":round(float((a[y:Y,x:X]<=70).mean()),4),
            "source_dark_fraction":round(float((s[y:Y,x:X]<=70).mean()),4),
            "proof_black_fraction":round(float((p[y:Y,x:X]==0).mean()),4),
            "saved_black_fraction":round(float((o[y:Y,x:X]==0).mean()),4)})
    return m

def contact(images,path):
    # All previews use exactly the same frame and scale; full PNG files retained.
    cols=3;tw,th=300,420
    canvas=Image.new("RGB",(cols*tw,math.ceil(len(images)/cols)*th),"#eeeeee")
    d=ImageDraw.Draw(canvas)
    for i,(label,im) in enumerate(images):
        x,y=i%cols*tw,i//cols*th
        d.text((x+10,y+8),label,fill="black")
        pic=ImageOps.contain(im,(tw-20,th-36),Image.Resampling.NEAREST)
        canvas.paste(pic,(x+(tw-pic.width)//2,y+26+(th-36-pic.height)//2))
    canvas.save(path)

def sweep(root,run,thresholds=THRESHOLDS,regions=(),base=96):
    if not 1<=len(thresholds)<=12 or len(set(thresholds))!=len(thresholds):raise ValueError("Use 1–12 distinct thresholds.")
    thresholds=[threshold_value(v) for v in thresholds];base=threshold_value(base)
    folder=resolve(root,run);paths,hashes,ims=load(folder)
    raw,source,original=(ims[k] for k in ("raw","reference","proof"))
    regions=validated_regions(regions,raw.size)
    choices=[("saved-proof",original,{"mode":"saved"})]
    choices.extend((f"global-{t}",global_proof(raw,t),{"mode":"global","threshold":t}) for t in thresholds)
    choices.append((f"adaptive-{base}",adaptive_proof(raw,base),{"mode":"adaptive","base":base,"span":32,"radius":12}))
    if regions:
        choices.append((f"regional-{base}",regional_proof(raw,regions,base),{"mode":"regional","base":base,"feather":8,"regions":regions}))
    report={"version":VERSION,"run":run,"input_files":{k:str(p) for k,p in paths.items()},"input_sha256":hashes,
        "automatic_gpu_jobs":0,"approval":"not_reviewed","regions":regions,"candidates":{},
        "limitations":"Manual rectangles are not anatomical segmentation. Metrics are raster measures, not likeness or printability approval. Source is an aligned-frame reference, not a registered landmark map. No invented detail or automatic selection."}
    for name,im,params in choices:
        report["candidates"][name]={"parameters":params,"measurements":measure(source,raw,im,original,regions)}
    if any(digest(p)!=hashes[k] for k,p in paths.items()):raise ValueError("Input changed during experiment; stop.")
    out=folder/"printmaker"/(datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
    if not out.parent.resolve().is_relative_to(folder):raise ValueError("Output location is outside the saved run.")
    out.mkdir(parents=True,exist_ok=False)
    for name,im,_ in choices:im.save(out/(name+".png"))
    contact([("Source reference",source),("Raw illustration",raw)]+[(name,im) for name,im,_ in choices],out/"comparison.png")
    report["output"]=str(out);(out/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    return report
