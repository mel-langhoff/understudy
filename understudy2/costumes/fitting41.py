"""Additive fitting-room controls, exact region compositing, local artist preferences."""
import json, os, tempfile
from pathlib import Path
from PIL import Image,ImageChops,ImageDraw,ImageFilter

INTENSITY={
 "Subtle":"Use restrained changes to surface, color and marks. Keep the original geometry.",
 "Balanced":"Apply recognizable medium-specific marks and colors while retaining precise subject geometry.",
 "Dramatic":"Use strong stylistic marks and decorative rhythm; preserve actual identity and subject geometry."
}
FOCUS={
 "Whole image":"Style the entire composition.",
 "Background":"Concentrate the requested style on the background. Preserve foreground faces, bodies and clothing.",
 "Clothing":"Concentrate the style on clothing only. Preserve faces, hands, background and accessories.",
 "Subject":"Concentrate the style on the existing subject. Preserve the background composition."
}
PALETTES={
 "Style default":"","Original colors":"Match the original image's colors.",
 "Warm earth":"Use ochre, terracotta, warm brown and cream.",
 "Cool jewel":"Use teal, emerald, sapphire and ivory.",
 "Pastel":"Use muted rose, lavender, sage and cream.",
 "Monochrome":"Use a single neutral hue, contrasting lights and shadows.",
 "Custom":""
}
def directives(data):
    intensity=data.get("intensity")
    focus=data.get("focus","Whole image")
    palette=data.get("palette","Style default")
    if intensity is not None and intensity not in INTENSITY:raise ValueError("Unknown style intensity")
    if focus not in FOCUS or palette not in PALETTES:raise ValueError("Unknown focus or color palette")
    out=[]
    if intensity:out.append(INTENSITY[intensity])
    if focus!="Whole image":out.append(FOCUS[focus])
    if data["mode"]=="Artistic":
        color=PALETTES[palette]
        if palette=="Custom":
            x=data.get("palette_text","").strip()
            if not x or len(x)>200:raise ValueError("Enter a custom color palette (1–200 characters).")
            color="Use this palette: "+x
        if color:out.append(color)
    if data.get("region"):out.append("Keep the original framing and geometry. Make changes only in the artist-selected area; the unaffected pixels will be protected in the final composite.")
    if data.get("face_fidelity"):out.append("Preserve all existing distinguishing features exactly. Apply fidelity only to features actually present in the source. Do not invent anatomy, markings, textures or accessories.")
    return out

def box_for(box,size):
    if not isinstance(box,(list,tuple)) or len(box)!=4 or any(type(n)!=int for n in box):raise ValueError("Draw a region first.")
    x,y,w,h=box
    if min(x,y)<0 or min(w,h)<2 or x+w>size[0] or y+h>size[1]:raise ValueError("Region outside selected artwork.")
    return x,y,w,h

def region_composite(base,donor,box,feather=5):
    """Composite within a selected rectangle, preserving all outside pixels exactly."""
    base=base.convert("RGB");donor=donor.convert("RGB")
    x,y,w,h=box_for(box,base.size)
    if type(feather)!=int or not 0<=feather<=20:raise ValueError("Invalid blend width")
    if abs((donor.width/donor.height)/(base.width/base.height)-1)>.05:raise ValueError("Model changed aspect ratio; cannot align safely.")
    donor=donor.resize(base.size,Image.Resampling.LANCZOS)
    mask=Image.new("L",(w,h),255)
    if feather:
        r=min(max(1,round(min(w,h)*feather/100)),max(1,(min(w,h)-2)//3))
        if min(w,h)>2*r:
            mask=Image.new("L",(w,h),0);ImageDraw.Draw(mask).rectangle((r,r,w-r-1,h-r-1),fill=255)
            mask=mask.filter(ImageFilter.GaussianBlur(r/2))
    result=base.copy();result.paste(donor.crop((x,y,x+w,y+h)),(x,y),mask)
    return result

def read_prefs(path):
    p=Path(path)
    if not p.exists():return {}
    d=json.loads(p.read_text("utf8"))
    if not isinstance(d,dict):raise ValueError("Preference file is invalid.")
    return d

def pref_key(data):return str(data.get("base"))+"|"+data.get("mode","Artistic")

def remember(path,data):
    if data.get("engine") not in ("Mage-Flow-Edit Turbo","Klein 4B FP8"):raise ValueError("Choose a native Mage or Klein take.")
    p=Path(path);d=read_prefs(p)
    fields=("engine","edge","identity","freedom","intensity","focus","palette","palette_text","face_fidelity","threshold","id")
    d[pref_key(data)]={k:data[k] for k in fields if k in data}
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf8") as f:json.dump(d,f,ensure_ascii=False,indent=2)
        os.replace(tmp,p)
    finally:Path(tmp).unlink(missing_ok=True)
    return d[pref_key(data)]

def preferred(path,data):return read_prefs(path).get(pref_key(data),{})

def detect_makeup(root,source,base,folder,emit,cancel):
    """Run the existing Makeup landmark mapper in its installed environment."""
    import subprocess,time
    from ..director8.makeup_link import command,proposed_pairs
    from ..director8.legacy.bridge import OFFLINE
    from ..director8.native import check
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=False)
    source.save(folder/"source.png");base.save(folder/"base.png")
    args=command(root,"map",source=folder/"source.png",base=folder/"base.png",out=folder/"maps")
    check(cancel);emit("Makeup · mapping original and artwork",0,0)
    with (folder/"map.log").open("wb") as log:
        proc=subprocess.Popen(args,cwd=root,stdout=log,stderr=subprocess.STDOUT,env={**os.environ,**OFFLINE},creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            while proc.poll() is None:check(cancel);time.sleep(.15)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
    check(cancel)
    if proc.returncode:raise RuntimeError("Makeup mapping failed: "+(folder/"map.log").read_text("utf8",errors="replace")[-1000:])
    return proposed_pairs(folder/"maps")

def repair_makeup(root,folder,source,base,pair,data,archive,backstage,emit,cancel,
                  native_factory=None,local_factory=None,lock_factory=None,aligner=None):
    """Artist-confirmed Makeup geometry and original-photo crop, with color donor."""
    from ..director8.native import Native,check
    from ..director8.ensemble import shared_lock
    from ..director8.legacy.local import Local
    from ..director8.makeup_link import proposed_pairs,align_face
    from ..director8.portrait import face_reference,validate_pairs
    from .wardrobe4 import prompt_for,choose
    root,folder,backstage=Path(root),Path(folder),Path(backstage)
    if data.get("mode")!="Artistic":raise ValueError("Use Director for stencil face repair.")
    validate_pairs([pair],source.size,base.size)
    available=proposed_pairs(folder/"maps")["pairs"]
    if not any(all(p[k]==pair[k] for k in ("source","target","source_index","base_index")) for p in available):
        raise ValueError("Face pair was not proposed by this mapping.")
    for name,im in (("source",source),("base",base)):
        with Image.open(folder/(name+".png")) as f:
            if f.size!=im.size or ImageChops.difference(f.convert("RGB"),im.convert("RGB")).getbbox():raise ValueError("Mapped artwork changed.")
    crop,facebox=face_reference(source,pair["source"])
    crop.save(folder/"crop.png")
    style_data={**data,"focus":"Whole image","region":None,"face_fidelity":True,"custom":False}
    prompt=prompt_for(dict(style_data,visual_style=False),False)+" This is an original photograph face crop. Match the existing art medium while preserving the exact crop framing, face geometry, visible facial hair or absence of it, head direction and expression. No invented facial features or decoration on the face. No zoom or repositioning."
    if len(prompt)>4000:raise ValueError("Face prompt is too long.")
    with (lock_factory or shared_lock)(backstage):
        check(cancel)
        native=(native_factory or Native)(backstage.parent/"ComfyUI_windows_portable/ComfyUI")
        local=(local_factory or Local)();local.require_idle()
        engine=choose(data["engine"],[e for e in ("Mage-Flow-Edit Turbo","Klein 4B FP8") if native.available(e)])[0]
        if data["engine"]=="Compare Mage + Klein":raise ValueError("Choose one engine for face repair.")
        emit("Makeup · generating color face donor",0,0)
        path,meta=native.run(engine,crop,prompt,data["seed"],data["edge"],folder/"native",cancel,lambda stage,msg,v=0,t=0:emit(msg,v,t),None)
        check(cancel);emit("Makeup · aligning face landmarks",0,0)
        result,mask,alignment=(aligner or align_face)(root,folder/"maps",folder/"source.png",folder/"base.png",path,folder/"crop.png",facebox,pair,folder/"base.png",folder/"aligned",8,False,data.get("threshold",128),cancel)
        check(cancel)
        if result.size!=base.size or mask.size!=base.size or not mask.getbbox():raise ValueError("Invalid aligned result.")
        outside=mask.convert("L").point(lambda n:0 if n else 255)
        delta=ImageChops.difference(base.convert("RGB"),result.convert("RGB"))
        if Image.composite(delta,Image.new("RGB",base.size),outside).getbbox():raise ValueError("Makeup touched protected pixels.")
        detail={**data,"engine":engine,"operation":"Fitting Room Makeup color face repair","prompt":prompt,"workflow":meta,"alignment":alignment,"run_folder":str(folder),"region":None}
        record=archive.add(source,result,None,detail)
        emit("Saved Makeup take",1,1)
        return [record],{"status":"complete"}
