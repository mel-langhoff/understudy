"""Runs exclusively in the existing Makeup interpreter, never installs packages.
The existing Makeup v1.0 supplies landmarks, spatial pairing, geometry and compositing.
"""
import argparse, json, sys
from pathlib import Path

def modules(root):
    if root is not None:
        sys.path.insert(0,str(Path(root).resolve()))
        from makeup_department.landmarks import face_map
        from makeup_department import face_workflow
        return face_map,face_workflow
    # Recovered original Makeup mapping geometry, used with installed local
    # MediaPipe and model if the full Makeup repo is absent.
    import landmark_geometry as fm
    return fm,fm

def box(face):
    x,y,X,Y=face.crop_box
    return [x,y,X-x,Y-y]

def dump(path,data):
    Path(path).write_text(json.dumps(data,indent=2,allow_nan=False),encoding="utf8")

def detect(root,source,base,out,mapper=None,model=None):
    from PIL import ImageChops
    fm,fw=modules(root);mapper=mapper or fm.map_image
    model=Path(model) if model is not None else Path(root)/"models/face_landmarker.task"
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    a=mapper(source,model,max_faces=20,padding=0);b=mapper(base,model,max_faces=20,padding=0)
    try:from .face_recovery import original_source_map,crop_mapper
    except ImportError:from face_recovery import original_source_map,crop_mapper
    a,source_recovery=original_source_map(fm,mapper,source,model,a)
    if source_recovery.get("status")=="projected":mapper=crop_mapper(fm,mapper)
    original_count=len(b.faces)
    try:from .crop_recovery import recover
    except ImportError:from crop_recovery import recover
    if len(a.faces)>len(b.faces):
        b,recovery=recover(fm,fw,a,b,mapper,model,out/"crops")
    else:recovery=[]
    fm.export(a,out/"source");fm.export(b,out/"base")
    pairs=[];rejected=[]
    for i,j in fw.positional_pairs(a,b):
        sf,bf=a.faces[i],b.faces[j]
        s,t=box(sf),box(bf)
        try:
            if abs((b.image.width/b.image.height)/(a.image.width/a.image.height)-1)>.02:raise ValueError("Source and stencil framing differ")
            ab,bb=fw.normalized_box(sf,a.image.size),fw.normalized_box(bf,b.image.size)
            import numpy as np
            if np.linalg.norm((ab[:2]+ab[2:]-bb[:2]-bb[2:])/2)>.06 or np.max(np.abs(ab-bb))>.15:raise ValueError("Placement differs")
            if min(s[2:]+t[2:])<12:raise ValueError("Face too small")
            if not .8<=(s[2]/s[3])/(t[2]/t[3])<=1.25:raise ValueError("Face proportions differ too much for safe pairing")
            pairs.append({"source":s,"target":t,"source_index":i,"base_index":j,"geometry":fw.geometry(sf,bf,a.image.size,b.image.size)})
        except ValueError as e:rejected.append({"source_index":i,"base_index":j,"reason":str(e)})
    data={"source_count":len(a.faces),"base_count":len(b.faces),"pairs":pairs,"rejected":rejected,
          "unmatched_source":[i+1 for i in range(len(a.faces)) if i not in {p["source_index"] for p in pairs}],
          "unmatched_base":[j+1 for j in range(len(b.faces)) if j not in {p["base_index"] for p in pairs}],
          "method":"positional proposals only; artist confirmation required","full_image_base_count":original_count,"crop_recovery":recovery,"source_recovery":source_recovery}
    dump(out/"proposals.json",data)
    return data

def source_only(root,source,out,model=None,portrait29=False):
    fm,fw=modules(root)
    model=Path(model) if model is not None else Path(root)/"models/face_landmarker.task"
    a=fm.map_image(source,model,max_faces=20,padding=0)
    if portrait29:
        try:from .face_recovery import source_search
        except ImportError:from face_recovery import source_search
        a,search=source_search(fm,fm.map_image,source,model,a)
    fm.export(a,out)
    if portrait29:
        path=Path(out)/"face_map.json"
        data=json.loads(path.read_text("utf8"))
        data["portrait29_search"]=search
        dump(path,data)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("source","out"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--root",type=Path);p.add_argument("--model",type=Path);p.add_argument("--base",type=Path)
    p.add_argument("--portrait29",action="store_true")
    args=vars(p.parse_args())
    if args["base"] is None:args.pop("base");source_only(**args)
    else:
        args.pop("portrait29")
        detect(**args)
