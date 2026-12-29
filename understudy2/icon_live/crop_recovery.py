"""Recover missed candidate faces from source-projected crops; no extra GPU."""
import numpy as np
from PIL import Image
import math

def bbox(pts):
    return np.array([pts[:,0].min(),pts[:,1].min(),pts[:,0].max(),pts[:,1].max()],float)

def center(b):return (b[:2]+b[2:])/2

def iou(a,b):
    xy=np.maximum(a[:2],b[:2]);XY=np.minimum(a[2:],b[2:]);inter=np.prod(np.maximum(XY-xy,0))
    area=np.prod(a[2:]-a[:2])+np.prod(b[2:]-b[:2])-inter
    return float(inter/area) if area>0 else 0.

def compatible(a,b):
    awh=a[2:]-a[:2];bwh=b[2:]-b[:2]
    if min(*awh,*bwh)<=0:return False
    return (np.linalg.norm(center(a)-center(b))/max(awh)<=.22
            and .65<=bwh[0]/awh[0]<=1.45 and .65<=bwh[1]/awh[1]<=1.45 and iou(a,b)>=.40)

def normalized(face,size,oval):
    return np.array([(face.points[i].x*size[0],face.points[i].y*size[1]) for i in oval])

def recover(fm,fw,a,b,mapper,model,out,max_attempt_faces=8):
    """Augment detector output only with unique, source-consistent detections.
    No guessing face positions from a missing detection. No donor pixels used."""
    from pathlib import Path
    out=Path(out);out.mkdir(exist_ok=True)
    targets=[bbox(normalized(f,b.image.size,fm.OVAL)) for f in a.faces]
    faces=list(b.faces)
    existing=[bbox(normalized(f,b.image.size,fm.OVAL)) for f in faces]
    matched={i for i,j in fw.positional_pairs(a,b)}
    # Do not spend more than 2 crops per missing face or touch already matched faces.
    logs=[]
    for i in [i for i in range(len(targets)) if i not in matched][:max_attempt_faces]:
        expected=targets[i];wh=expected[2:]-expected[:2];w,h=b.image.size
        proposals=[]
        for attempt,margin in enumerate((.25,.48)):
            x0=max(0,math.floor(expected[0]-wh[0]*margin));y0=max(0,math.floor(expected[1]-wh[1]*margin))
            x1=min(w,math.ceil(expected[2]+wh[0]*margin));y1=min(h,math.ceil(expected[3]+wh[1]*margin))
            if min(x1-x0,y1-y0)<20:continue
            crop=b.image.crop((x0,y0,x1,y1));scale=512/max(crop.size)
            crop=crop.resize((max(1,round(crop.width*scale)),max(1,round(crop.height*scale))),Image.Resampling.LANCZOS)
            if attempt:crop=crop.convert("L").point(lambda p:0 if p<128 else 255).convert("RGB")
            path=out/f"face-{i+1}-crop-{attempt+1}.png";crop.save(path)
            try:found=mapper(path,model,max_faces=5,padding=0,confidence=.35)
            except Exception as e:logs.append({"source_face":i+1,"attempt":attempt+1,"error":str(e)});continue
            if found.model_sha256!=b.model_sha256:raise ValueError("Landmark model changed during crop recovery.")
            hits=[]
            for face in found.faces:
                pts=[fm.Landmark((p.x*(x1-x0)+x0)/w,(p.y*(y1-y0)+y0)/h,p.z) for p in face.points]
                try:f=fm.make_face(pts,b.image.size,0)
                except ValueError:continue
                box=bbox(normalized(f,b.image.size,fm.OVAL))
                if not compatible(expected,box):continue
                # Already detected face or another original subject's position: refuse.
                if any(iou(box,ex)>.45 for ex in existing):continue
                if any(k!=i and compatible(t,box) for k,t in enumerate(targets)):continue
                hits.append((f,box))
            logs.append({"source_face":i+1,"attempt":attempt+1,"detections":len(found.faces),"eligible":len(hits)})
            if len(hits)==1:proposals.append(hits[0])
            elif len(hits)>1:proposals=[];break
        if proposals and (len(proposals)==1 or iou(proposals[0][1],proposals[1][1])>=.65):
            # Prefer RGB crop; second attempt is corroboration/fallback.
            f,box=proposals[0];faces.append(f);existing.append(box)
            logs.append({"source_face":i+1,"status":"recovered"})
        else:logs.append({"source_face":i+1,"status":"unresolved"})
    result=fm.FaceMap(b.image,faces,b.model_sha256,b.inference_size)
    return result,logs
