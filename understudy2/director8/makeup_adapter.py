"""Runs exclusively in the existing Makeup interpreter, never installs packages.
The existing Makeup v1.0 supplies landmarks, spatial pairing, geometry and compositing.
"""
import argparse, json, sys
from pathlib import Path

def modules(root):
    sys.path.insert(0,str(Path(root).resolve()))
    from makeup_department.landmarks import face_map
    from makeup_department import face_workflow
    return face_map,face_workflow

def box(face):
    x,y,X,Y=face.crop_box
    return [x,y,X-x,Y-y]

def dump(path,data):
    Path(path).write_text(json.dumps(data,indent=2,allow_nan=False),encoding="utf8")

def detect(root,source,base,out,mapper=None):
    from PIL import ImageChops
    fm,fw=modules(root);mapper=mapper or fm.map_image
    model=Path(root)/"models/face_landmarker.task"
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    a=mapper(source,model,max_faces=20,padding=0);b=mapper(base,model,max_faces=20,padding=0)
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
          "method":"positional proposals only; artist confirmation required"}
    dump(out/"proposals.json",data)
    return data

def aligned(root,maps,source,base,donor,crop,face_box,source_index,base_index,current,out,feather,binary,threshold,mapper=None):
    from PIL import Image,ImageDraw,ImageChops
    import numpy as np
    fm,fw=modules(root);mapper=mapper or fm.map_image
    maps=Path(maps);out=Path(out);out.mkdir(parents=True,exist_ok=False)
    a,b=fw.load_map(maps/"source"),fw.load_map(maps/"base")
    # Maps must describe these exact images. A later applied stencil cannot reuse stale maps.
    for m,path in ((a,source),(b,base)):
        im=fm.load_image(path)
        if m.image.size!=im.size or ImageChops.difference(m.image,im).getbbox():raise ValueError("Mapped image changed; detect faces again.")
    if not 0<=source_index<len(a.faces) or not 0<=base_index<len(b.faces):raise ValueError("Invalid confirmed pair.")
    if (source_index,base_index) not in fw.positional_pairs(a,b):raise ValueError("Pair is no longer a unique positional match.")
    cur=fm.load_image(current)
    if cur.size!=b.image.size:raise ValueError("Current stencil dimensions changed.")
    with Image.open(crop) as im: cw,ch=im.size
    x,y,w,h=face_box
    sf=a.faces[source_index]; sx,sy,sw,sh=box(sf)
    if (w,h)!=(sw,sh):raise ValueError("Source face crop does not match landmarks.")
    # Expected face location in the padded crop (from original photo landmarks).
    left,top=sx-x,sy-y
    raw=[fm.Landmark((p.x*a.image.width-left)/cw,(p.y*a.image.height-top)/ch,p.z) for p in sf.points]
    expected=fm.FaceMap(fm.load_image(crop),[fm.make_face(raw,(cw,ch),0)],a.model_sha256,(cw,ch))
    d=mapper(donor,Path(root)/"models/face_landmarker.task",max_faces=20,padding=0)
    fm.export(d,out/"donor")
    if d.model_sha256!=a.model_sha256 or b.model_sha256!=a.model_sha256:raise ValueError("Landmark model changed; map again.")
    matches=fw.positional_pairs(expected,d)
    if len(matches)!=1:raise ValueError("Generated crop has no unambiguous corresponding face. Try manual repair or regenerate.")
    _,k=matches[0]
    # Use the actual recovered Makeup workflow, fitting donor to original photo, not distorted stencil geometry.
    # Composite against current cumulative stencil, using original base landmarks.
    base_map=fm.FaceMap(cur,b.faces,b.model_sha256,b.inference_size)
    px=min(30,round(min(w,h)*min(b.image.width/a.image.width,b.image.height/a.image.height)*feather/100))
    result,mask,info=fw.composite(a,base_map,[(source_index,base_index,d,k)],feather=px,binary=False)
    # Refuse any contact with other detected facial ovals in base OR projected original.
    others=Image.new("L",cur.size,0);draw=ImageDraw.Draw(others)
    for mapped,skip in ((a,source_index),(b,base_index)):
        for j,f in enumerate(mapped.faces):
            if j!=skip:draw.polygon([fm.pixel(f.points[n],cur.size) for n in fm.OVAL],fill=255)
    if ImageChops.multiply(others,mask).getbbox():raise ValueError("Repair would touch another detected face; use manual repair.")
    if binary:
        mask=mask.point(lambda n:255 if n>=128 else 0)
        if not mask.getbbox():raise ValueError("Binary patch mask is empty.")
        bw=result.convert("L").point(lambda n:0 if n<threshold else 255).convert("RGB")
        result=Image.composite(bw,cur,mask)
    result.save(out/"refined.png");mask.save(out/"mask.png")
    info.update(method="Makeup v1.0 landmark similarity alignment",source_index=source_index,base_index=base_index,
                donor_index=k,binary_patch=bool(binary),threshold=threshold)
    dump(out/"alignment.json",info)
    return info

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",required=True,type=Path)
    sub=p.add_subparsers(dest="action",required=True)
    m=sub.add_parser("map")
    for n in ("source","base","out"):m.add_argument("--"+n,required=True,type=Path)
    a=sub.add_parser("align")
    for n in ("maps","source","base","donor","crop","current","out"):a.add_argument("--"+n,required=True,type=Path)
    a.add_argument("--face-box",nargs=4,type=int,required=True)
    for n in ("source-index","base-index","feather","threshold"):a.add_argument("--"+n,type=int,required=True)
    a.add_argument("--binary",action="store_true")
    args=vars(p.parse_args());action=args.pop("action")
    try:
        if action=="map":detect(**args)
        else:aligned(**args)
        return 0
    except Exception as exc:
        print("Makeup Chair:",exc,file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
