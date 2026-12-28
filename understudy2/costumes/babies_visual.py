"""Verified archive import + subject-free mark samples for actual image conditioning."""
from pathlib import Path, PurePosixPath
from PIL import Image, ImageChops, ImageOps
from collections import defaultdict
import hashlib, io, json, zipfile, re, random, os, tempfile

CATEGORIES=("portrait","animal","architecture","botanical","still-life","group-portrait")
SAFE=("architecture","botanical","still-life")
LIB=Path(__file__).resolve().with_name("babies_visual_library")
VERSION=1

def digest(b):return hashlib.sha256(b).hexdigest()

def atomic(p,raw):
    fd,name=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(raw)
        os.replace(name,p)
    finally:Path(name).unlink(missing_ok=True)

def archive_paths(folder):
    pattern=r"Understudy-57-Babies-(?:Style-Library|Vol-2-Part-0[1-6]-Styles-\d{2}-\d{2})(?:\s*\(\d+\))?\.zip"
    return sorted(p for p in Path(folder).glob("*.zip") if re.fullmatch(pattern,p.name,re.I))

def read_archives(paths,curriculum):
    """Never extract archives. Verify exact known file bytes + dimensions before using."""
    records={}
    for path in paths:
        with zipfile.ZipFile(path) as z:
            for member in z.infolist():
                if not member.filename.endswith("/metadata.json"): continue
                if member.file_size>1_000_000:raise ValueError("Oversized metadata: "+member.filename)
                root,sep,tail=member.filename.partition("/references/")
                if not sep:continue
                volume=2 if root.endswith("-Vol-2") else 1
                meta=json.loads(z.read(member))
                i=int(meta["style_id"])
                lesson=curriculum["styles"][str(i)]
                if meta["official_style_name"]!=lesson["name"]:raise ValueError("Style mismatch "+member.filename)
                for row in meta["references"]:
                    cat=row["category"]; expected=lesson[f"volume_{volume}"][cat]
                    relative=PurePosixPath(row["path"])
                    if relative.is_absolute() or ".." in relative.parts or relative.name!=cat+".png":raise ValueError("Invalid reference path")
                    full=root+"/"+str(relative); info=z.getinfo(full)
                    if info.file_size>20_000_000:raise ValueError("Oversized reference: "+full)
                    raw=z.read(info)
                    if digest(raw)!=expected["sha256"]:raise ValueError("Reference does not match Academy: "+full)
                    key=(i,volume,cat)
                    if key in records:continue # duplicate (1) archive: same SHA already verified
                    with Image.open(io.BytesIO(raw)) as img:
                        if list(img.size)!=expected["size"]:raise ValueError("Reference dimensions changed")
                        img.load(); rgb=img.convert("RGB"); gray=rgb.convert("L")
                        h=gray.histogram()
                        if sum(h[1:255]) or not h[0] or not h[255]:raise ValueError("Reference not binary")
                        if any(ImageChops.difference(rgb.getchannel(c),gray).getbbox() for c in "RGB"):raise ValueError("Reference not neutral binary")
                    records[key]={"sha256":expected["sha256"],"image":gray if cat in SAFE else None,"archive":path.name,"entry":full}
    return records

def crop_sample(im,seed,exclude=()):
    """Small, mixed-tone crops: no complete example silhouette or facial source."""
    rng=random.Random(seed)
    side=max(16,min(im.size)//5)
    if side>min(im.size):raise ValueError("Reference too small")
    candidates=[]
    # Choose patches with both tones, favour visible local edges but not only fine texture.
    for y in range(0,im.height-side+1,max(1,side//3)):
        for x in range(0,im.width-side+1,max(1,side//3)):
            box=(x,y,x+side,y+side)
            if box in exclude:continue
            patch=im.crop(box); density=patch.histogram()[0]/(side*side)
            if 0.035<density<0.965:
                a=patch.crop((0,0,side-1,side));b=patch.crop((1,0,side,side))
                edge=ImageChops.difference(a,b).histogram()[255]/((side-1)*side)
                a=patch.crop((0,0,side,side-1));b=patch.crop((0,1,side,side))
                edge+=ImageChops.difference(a,b).histogram()[255]/((side-1)*side)
                score=1-abs(density-.42)+min(.3,edge)+rng.random()*.12
                candidates.append((score,box))
    if not candidates:raise ValueError("No mixed-tone mark sample")
    box=max(candidates)[1]; rotation=rng.choice((0,90,180,270))
    patch=im.crop(box).rotate(rotation).resize((128,128),Image.Resampling.NEAREST)
    return patch,box,rotation

def make_board(i,records,volumes):
    # Both sets contribute three non-face subjects each. With just one complete set,
    # use two different crops per reference, in the same deterministic layout.
    seq=[(v,c) for v in volumes for c in SAFE]
    if len(seq)==3:seq*=2
    board=Image.new("L",(384,256),255); provenance=[]; used=defaultdict(list)
    for j,(v,c) in enumerate(seq):
        row=records[i,v,c]; im=row["image"]
        sample,box,rotation=crop_sample(im,i*10000+v*100+j,used[v,c]);used[v,c].append(box)
        board.paste(sample,((j%3)*128,(j//3)*128))
        provenance.append({k:row[k] for k in ("archive","entry","sha256")} | {"volume":v,"category":c,"crop":list(box),"rotation":rotation})
    buf=io.BytesIO();board.convert("RGB").save(buf,format="PNG")
    return buf.getvalue(),provenance

def import_library(paths,curriculum,dest):
    paths=list(paths)
    if not paths:raise ValueError("No full 57 Babies archives found in Downloads. Put the original ZIPs there; do not extract them.")
    records=read_archives(paths,curriculum)
    volumes=[v for v in (1,2) if all((i,v,c) in records for i in range(1,58) for c in CATEGORIES)]
    if not volumes:raise ValueError(f"Found {len(records)} verified images but neither volume is complete (342 each). Check all parts are in Downloads.")
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    manifest={"version":VERSION,"verified_images":len(records),"complete_volumes":volumes,"styles":{}}
    for i in range(1,58):
        raw,prov=make_board(i,records,volumes)
        name=f"{i:02}.png";(dest/name).write_bytes(raw)
        manifest["styles"][str(i)]={"name":curriculum["styles"][str(i)]["name"],"file":name,"sha256":digest(raw),"patches":prov}
    (dest/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf8")
    return manifest

def enabled(data,revision=False):
    return data.get("visual_style",False) and data.get("base",0)>0 and not data.get("custom") and not revision

def style_bytes(base,medium,library=None):
    library=Path(library or LIB); m=json.loads((library/"manifest.json").read_text("utf8"))
    if m.get("version")!=VERSION:raise ValueError("Visual style library needs reinstall.")
    row=m["styles"][str(base)]
    if row["name"]!=medium or row["file"]!=f"{base:02}.png":raise ValueError("Visual style ID mismatch")
    b=(library/row["file"]).read_bytes()
    if digest(b)!=row["sha256"]:raise ValueError("Visual style board changed. Reinstall library.")
    return b,{"name":medium,"style_id":base,"swatch_sha256":row["sha256"],"patches":row["patches"],"verified_images":m["verified_images"],"complete_volumes":m["complete_volumes"],"method":"cropped non-face visual samples; shared reference conditioning, not isolated style embedding"}

def neutral_identity(identity,freedom,extra=False):
    identity_text={
        "Strict":"Preserve exact visible geometry and identity: species, shapes, proportions, silhouettes, expressions, individual details, position and existing lettering.",
        "Natural":"Retain recognizable subjects, species, individual proportions and details.",
        "Loose":"Retain the subject, species and recognizable geometry."
    }.get(identity,"Retain the source subject and its geometry.")
    freedom_text={
        "Faithful":"Keep the composition and geometry fixed; change only artistic marks and tonal rendering.",
        "Illustrative":"Apply illustration marks to the existing surfaces; retain actual shape, scale, position and anatomy.",
        "Experimental":"Explore marks and contrast, not a redesign of the source's subjects, geometry or composition."
    }.get(freedom,"Change surface rendering only.")
    return [identity_text,freedom_text,"Nonhuman subjects retain their own anatomy. Never add human eyebrows, lips, facial hair, eyelashes or makeup to an animal. Preserve natural animal eye, nose, ear, muzzle and fur shapes." if extra else "Do not humanize nonhuman subjects."]

def role_prompt(mode):
    return ("IMAGE 1 is the supplied subject and sole authority for content, layout and identity. "
            "IMAGE 2 is an abstract mark-making swatch assembled from small crops. Borrow only the line edges, stroke patterns, shadow transitions and texture; do not reproduce its grid, fragments, objects or arrangement. "
            + ("Use black and white only; preserve original geometry." if mode=="Stencil" else "Interpret the neutral swatch contrast in the requested color palette; do not force monochrome unless requested."))
