"""Subprocess integration with the installed Makeup v1.0 environment."""
import os,subprocess,time,json
from pathlib import Path
from PIL import Image,ImageChops
from .native import check
from .legacy.bridge import OFFLINE

def command(root,action,**kw):
    root=Path(root).resolve()
    exe=root/".venv/Scripts/python.exe"
    if not all(p.is_file() for p in (exe,root/"models/face_landmarker.task",root/"makeup_department/face_workflow.py",root/"makeup_department/landmarks/face_map.py")):
        raise ValueError("Select the installed Makeup Department repository (existing .venv and face_landmarker.task required).")
    args=[str(exe),"-B",str(Path(__file__).with_name("makeup_adapter.py").resolve()),"--root",str(root),action]
    for key,value in kw.items():
        if isinstance(value,bool):
            if value:args.append("--"+key.replace("_","-"))
            continue
        args.append("--"+key.replace("_","-"))
        args.extend(map(str,value)) if isinstance(value,(list,tuple)) else args.append(str(value))
    return args

def proposed_pairs(maps):
    data=json.loads((Path(maps)/"proposals.json").read_text("utf8"))
    return data

def align_face(root,maps,source,base,donor,crop,face_box,pair,current,out,feather,binary,threshold,cancel):
    out=Path(out)
    args=command(root,"align",maps=maps,source=source,base=base,donor=donor,crop=crop,face_box=face_box,
                 source_index=pair["source_index"],base_index=pair["base_index"],current=current,out=out,
                 feather=feather,binary=binary,threshold=threshold)
    check(cancel)
    with (out.parent/"makeup.log").open("wb") as log:
        process=subprocess.Popen(args,cwd=root,stdout=log,stderr=subprocess.STDOUT,
                                 env={**os.environ,**OFFLINE},creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            while process.poll() is None:
                check(cancel);time.sleep(.15)
        finally:
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:process.kill();process.wait()
    check(cancel)
    if process.returncode:raise RuntimeError("Makeup alignment failed: "+(out.parent/"makeup.log").read_text("utf8",errors="replace")[-1800:])
    with Image.open(out/"refined.png") as im:result=im.convert("RGB")
    with Image.open(out/"mask.png") as im:mask=im.convert("L")
    with Image.open(current) as im:base_im=im.convert("RGB")
    if result.size!=base_im.size or mask.size!=base_im.size or not mask.getbbox():raise ValueError("Invalid Makeup output.")
    # Independent exact protection verification before publishing.
    outside=mask.point(lambda n:0 if n else 255)
    black=Image.new("RGB",base_im.size)
    delta=ImageChops.difference(base_im,result)
    if Image.composite(delta,black,outside).getbbox():raise ValueError("Makeup modified protected pixels.")
    return result,mask,json.loads((out/"alignment.json").read_text("utf8"))
