"""Original-photo landmark projection and bounded rotation recovery, CPU only."""
import json, math, tempfile
from pathlib import Path
from PIL import Image, ImageChops


def bounds(fm, face):
    pts=[face.points[i] for i in fm.OVAL]
    return min(p.x for p in pts),min(p.y for p in pts),max(p.x for p in pts),max(p.y for p in pts)


def overlaps(a,b):
    x0,y0=max(a[0],b[0]),max(a[1],b[1]); x1,y1=min(a[2],b[2]),min(a[3],b[3])
    inter=max(0,x1-x0)*max(0,y1-y0)
    areas=[max(0,v[2]-v[0])*max(0,v[3]-v[1]) for v in (a,b)]
    return inter/max(1e-12,min(areas)) >= .45


def merge(fm, faces, new):
    for face in new:
        if len(faces)>=20: break
        if not any(overlaps(bounds(fm,face),bounds(fm,f)) for f in faces):
            faces.append(face)
    return sorted(faces,key=lambda f:(f.crop_box[0],f.crop_box[1]))


def rebuild(fm, mapped, faces):
    return fm.FaceMap(mapped.image,faces,mapped.model_sha256,mapped.inference_size)


def transform_face(fm, face, size, fn):
    pts=[]; w,h=size
    for p in face.points:
        x,y=fn(p.x,p.y)
        pts.append(fm.Landmark(x/w,y/h,p.z))
    # Reject clipped or implausible proposals rather than inventing geometry.
    if any(not (0<=pts[i].x<=1 and 0<=pts[i].y<=1) for i in fm.OVAL):
        return None
    try: return fm.make_face(pts,size,0)
    except ValueError: return None


def rotate_input(image, angle):
    """Return expanded rotated image and exact output-to-input pixel mapping."""
    w,h=image.size; c=math.cos(math.radians(angle)); s=math.sin(math.radians(angle))
    W=math.ceil(abs(c)*w+abs(s)*h); H=math.ceil(abs(s)*w+abs(c)*h)
    matrix=(c,-s,w/2-c*W/2+s*H/2,s,c,h/2-s*W/2-c*H/2)
    im=image.transform((W,H),Image.Transform.AFFINE,matrix,Image.Resampling.BICUBIC,fillcolor='white')
    def inverse(x,y): return (matrix[0]*x*W+matrix[1]*y*H+matrix[2],matrix[3]*x*W+matrix[4]*y*H+matrix[5])
    return im,inverse


def augmented(fm, mapper, path, model, baseline, angles=(-25,25,-45,45)):
    faces=list(baseline.faces); logs=[]
    with tempfile.TemporaryDirectory(prefix='understudy-face-') as tmp:
        for angle in angles:
            if len(faces)>=20: break
            image=baseline.image.copy(); image.thumbnail((1200,1200),Image.Resampling.LANCZOS)
            rotated,inverse=rotate_input(image,angle)
            file=Path(tmp)/'rotated.png'; rotated.save(file)
            try:
                hit=mapper(file,model,max_faces=20,padding=0,confidence=.35)
                if hit.model_sha256!=baseline.model_sha256: raise ValueError('Landmark model changed')
                def project(x,y):
                    X,Y=inverse(x,y); return X*baseline.image.width/image.width,Y*baseline.image.height/image.height
                recovered=[f for p in hit.faces if (f:=transform_face(fm,p,baseline.image.size,project)) is not None]
                before=len(faces); faces=merge(fm,faces,recovered)
                logs.append({'angle':angle,'detected':len(hit.faces),'added':len(faces)-before})
            except Exception as exc: logs.append({'angle':angle,'error':str(exc)})
    return rebuild(fm,baseline,faces),logs


def source_search(fm,mapper,source,model,baseline):
    """Pre-generation search. Reuse the exact rotation recovery from v27,
    then inspect overlapping source crops if faces are small or still missing.
    Export through the original Makeup geometry so masks and source hashes agree.
    """
    initial=len(baseline.faces); result=baseline; attempts=[]
    if not initial:
        result,logs=augmented(fm,mapper,source,model,result)
        attempts.extend(dict(view="rotation",**row) for row in logs)
    w,h=result.image.size
    faces=list(result.faces)
    def small(face):
        l,t,r,b=face.crop_box
        return min(r-l,b-t)<.20*max(w,h)
    if not faces or any(small(face) for face in faces):
        with tempfile.TemporaryDirectory(prefix="understudy-portrait29-") as tmp:
            for i,(x,y) in enumerate(((0,0),(.38,0),(0,.38),(.38,.38))):
                if len(faces)>=20:break
                l,t=round(x*w),round(y*h)
                r,b=min(w,l+round(.62*w)),min(h,t+round(.62*h))
                if min(r-l,b-t)<32:continue
                crop=result.image.crop((l,t,r,b))
                crop.thumbnail((1000,1000),Image.Resampling.LANCZOS)
                path=Path(tmp)/f"tile-{i}.png";crop.save(path)
                try:
                    hit=mapper(path,model,max_faces=20,padding=0,confidence=.35)
                    if hit.model_sha256!=result.model_sha256:raise ValueError("Landmark model changed")
                    proposals=[]
                    for face in hit.faces:
                        # Refuse proposals with clipped or implausible face ovals.
                        x0,y0,x1,y1=bounds(fm,face)
                        if min(x0,y0)<.025 or max(x1,y1)>.975:continue
                        projected=transform_face(fm,face,(w,h),lambda u,v:(l+u*(r-l),t+v*(b-t)))
                        if projected is None:continue
                        a,c,d,e=projected.crop_box
                        if min(d-a,e-c)<16:continue
                        proposals.append(projected)
                    before=len(faces);faces=merge(fm,faces,proposals)
                    attempts.append(dict(view=f"tile {i+1}",detected=len(hit.faces),added=len(faces)-before))
                except Exception as exc:
                    attempts.append(dict(view=f"tile {i+1}",error=str(exc)))
    result=rebuild(fm,result,faces)
    return result,dict(initial=initial,added=len(faces)-initial,final=len(faces),attempts=attempts)


def original_source_map(fm, mapper, source, model, baseline):
    """Only trust verified Icon Gold run layout and recorded frame transform."""
    source=Path(source); folder=source.parent.parent
    report_file=folder/'report.json'
    if source.parent.name!='face-check' or not report_file.is_file():
        return baseline,{'status':'not_icon_gold'}
    try:
        report=json.loads(report_file.read_text('utf8'))
        with Image.open(folder/'reference.png') as ref:
            if ref.size!=baseline.image.size or ImageChops.difference(ref.convert('RGB'),baseline.image.convert('RGB')).getbbox():
                raise ValueError('Reference does not match the mapped canvas')
        raw=mapper(folder/'source.png',model,max_faces=20,padding=0)
        if raw.model_sha256!=baseline.model_sha256: raise ValueError('Landmark model changed')
        original_count=len(raw.faces)
        raw,rotations=augmented(fm,mapper,folder/'source.png',model,raw)
        w,h=raw.image.size; W,H=baseline.image.size
        framing=report.get('framing',{})
        if framing.get('status')=='applied':
            if framing.get('source_size')!=[w,h]: raise ValueError('Original dimensions differ')
            x,y,X,Y=framing['crop_box']; pad=framing['padding']
            if not (0<=x<X<=w and 0<=y<Y<=h and 0<=pad<=max(w,h)): raise ValueError('Invalid frame')
            fw,fh=X-x+2*pad,Y-y+2*pad
            if framing.get('framed_size')!=[fw,fh]: raise ValueError('Frame dimensions differ')
        elif framing.get('status') in ('disabled','skipped'):
            x=y=pad=0; fw,fh=w,h
        else: raise ValueError('Unknown framing transform')
        with Image.open(folder/'prepared.png') as prepared:
            if prepared.size!=(fw,fh): raise ValueError('Prepared dimensions differ')
        expected=tuple(max(16,round(v*int(report['settings']['edge'])/max(fw,fh)/16)*16) for v in (fw,fh))
        if expected!=(W,H): raise ValueError('Reference resize differs')
        def project(u,v): return (u*w-x+pad)*W/fw,(v*h-y+pad)*H/fh
        projected=[f for p in raw.faces if (f:=transform_face(fm,p,(W,H),project)) is not None]
        faces=merge(fm,list(baseline.faces),projected)
        return rebuild(fm,baseline,faces),{'status':'projected','prepared_count':len(baseline.faces),'original_count':original_count,'original_augmented_count':len(raw.faces),'projected_count':len(projected),'final_count':len(faces),'rotation_attempts':rotations}
    except Exception as exc:
        return baseline,{'status':'skipped','reason':str(exc)}


def crop_mapper(fm, mapper):
    """On a failed source-projected candidate crop, try rotated views first."""
    budget=[8]
    def call(path,model,**kw):
        baseline=mapper(path,model,**kw)
        if baseline.faces or budget[0]<=0: return baseline
        budget[0]-=2
        result,_=augmented(fm,mapper,path,model,baseline,angles=(-25,25))
        return result
    return call
