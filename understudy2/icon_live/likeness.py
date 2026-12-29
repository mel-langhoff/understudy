"""CPU-only, bounded feature warp of the existing Icon pixels.

MediaPipe maps are positional, not identity recognition. No new painted
features. The before/after detector is heuristic and may not see stylized faces.
"""
from pathlib import Path
import hashlib,json,math,os,subprocess,time,sys
import numpy as np
from PIL import Image,ImageDraw,ImageFilter,ImageChops

OVAL=[10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109]
FEATURES={
    "right_eye":[33,161,159,157,133,154,145,163],
    "left_eye":[263,388,386,384,362,381,374,390],
    "right_brow":[70,63,105,66,107],
    "left_brow":[336,296,334,293,300],
    "nose":[98,97,2,326,327,1],
    "lips":[61,40,37,0,267,270,291,321,314,17,84,91,13,14],
}
KEYS=list(dict.fromkeys(i for seq in FEATURES.values() for i in seq))

def pairs(data):
    n=data.get("source_count")
    if type(n)!=int or not 1<=n<=20 or data.get("base_count")!=n:return {}
    if any(data.get(k) for k in ("rejected","unmatched_source","unmatched_base")):return {}
    rows=data.get("pairs",[])
    if len(rows)!=n:return {}
    result={p["source_index"]:p["base_index"] for p in rows}
    if set(result)!=set(range(n)) or set(result.values())!=set(range(n)):return {}
    return result

def partial_pairs(data):
    n=data.get("source_count");m=data.get("base_count")
    if type(n)!=int or type(m)!=int or not 1<=n<=20 or not 1<=m<=20:return {}
    rows=data.get("pairs",[])
    try:
        result={p["source_index"]:p["base_index"] for p in rows}
        if len(result)!=len(rows) or len(set(result.values()))!=len(rows):return {}
        if not set(result)<=set(range(n)) or not set(result.values())<=set(range(m)):return {}
        return result
    except (KeyError,TypeError):return {}

def load_points(folder,expected):
    folder=Path(folder);meta=json.loads((folder/"face_map.json").read_text("utf8"))
    if meta.get("schema_version")!=1 or meta.get("source")!="source.png":raise ValueError("Unexpected landmark export format.")
    path=folder/"source.png"
    if hashlib.sha256(path.read_bytes()).hexdigest()!=meta["source_sha256"]:raise ValueError("Landmark export checksum mismatch.")
    with Image.open(path) as im,Image.open(expected) as original:
        im=im.convert("RGB");original=original.convert("RGB")
        if im.size!=original.size or ImageChops.difference(im,original).getbbox():raise ValueError("Landmarks do not match artwork.")
        size=im.size
    if list(size)!=meta["image_size_wh"] or len(meta["faces"])!=meta["face_count"]:raise ValueError("Invalid landmark count or dimensions.")
    points=[]
    for face in meta["faces"]:
        rows=face["landmarks"]
        if [r["index"] for r in rows]!=list(range(478)):raise ValueError("Unexpected landmark layout.")
        xy=np.asarray([[r["x"],r["y"]] for r in rows],float)
        if not np.isfinite(xy).all() or np.max(np.abs(xy))>2:raise ValueError("Invalid landmark coordinates.")
        points.append(xy)
    return points,size,meta["model_sha256"]

def stats(a,b):
    width=float(np.ptp(a[OVAL,0]))
    if width<1:raise ValueError("Face width too small.")
    d=np.linalg.norm(a-b,axis=1)/width
    return {"rms":float(np.sqrt(np.mean(d[KEYS]**2))),"features":{k:float(np.sqrt(np.mean(d[v]**2))) for k,v in FEATURES.items()}}

def mask_for(size,a,b):
    def poly(points):
        im=Image.new("L",size,0);ImageDraw.Draw(im).polygon([tuple(p) for p in points[OVAL]],fill=255);return im
    return ImageChops.multiply(poly(a),poly(b))

def warp_face(image,a,b,protected=None,feature=None):
    """a = source geometry in output pixels; b = candidate geometry. Returns
    independently protected RGB patch and mask. Reject extreme/folded warps."""
    w,h=image.size
    a=np.asarray(a,float);b=np.asarray(b,float)
    if a.shape!=(478,2) or b.shape!=(478,2) or not np.isfinite(a).all() or not np.isfinite(b).all():raise ValueError("Invalid geometry.")
    width=float(np.ptp(a[OVAL,0]))
    if width<48:raise ValueError("Face too small for safe correction.")
    keys=KEYS if feature is None else FEATURES[feature]
    displacement=b[keys]-a[keys]
    if np.max(np.linalg.norm(displacement,axis=1))>.18*width:raise ValueError("Face drift too large for bounded warp.")
    mask=mask_for(image.size,a,b)
    if protected is not None:mask=ImageChops.subtract(mask,protected)
    if feature is not None:
        # Restrict both the sampling field and its effect to a feature envelope.
        # Never expand the original two-oval intersection or neighbor protection.
        points=np.vstack((a[keys],b[keys]));margin=max(6,round(width*.10))
        lo=np.floor(points.min(0)-margin).astype(int)
        hi=np.ceil(points.max(0)+margin).astype(int)
        local=Image.new("L",(w,h),0)
        ImageDraw.Draw(local).rectangle((*lo,*hi),fill=255)
        mask=ImageChops.multiply(mask,local)
    erode=max(1,min(5,round(width*.025)))
    soft=ImageChops.multiply(mask.filter(ImageFilter.MinFilter(2*erode+1)).filter(ImageFilter.GaussianBlur(max(1,round(width*.025)))),mask)
    bounds=soft.getbbox()
    if not bounds:raise ValueError("No safe facial region.")
    # Keep all core feature centres well inside the mask, not the boundary.
    def within(point):
        x,y=np.rint(point).astype(int)
        return 0<=x<w and 0<=y<h and soft.getpixel((int(x),int(y)))>=180
    if feature is None:
        for i in (33,133,263,362,1,61,291,13):
            if not within(a[i]):raise ValueError("Essential feature is outside protected interior.")
    else:
        # Use only controls whose old and desired locations are protected.
        eligible=[i for i in keys if within(a[i]) and within(b[i])]
        if len(eligible)<max(4,math.ceil(.65*len(keys))):
            raise ValueError("Insufficient protected feature landmarks.")
        keys=eligible
        displacement=b[keys]-a[keys]
    x0,y0,x1,y1=bounds
    # Local Gaussian displacement field; zero-motion oval anchors prevent dragging hair/jaw.
    anchors=OVAL[::2]
    if feature is not None:anchors=anchors+[i for i in KEYS if i not in keys]
    ctrl=np.vstack((a[keys],a[anchors]));move=np.vstack((displacement,np.zeros((len(anchors),2))))
    center=a[keys].mean(0);ctrl=(ctrl-center)/width
    sigma=.17; delta=ctrl[:,None,:]-ctrl[None,:,:]
    kernel=np.exp(-np.sum(delta*delta,axis=2)/(2*sigma*sigma))
    weights=np.linalg.solve(kernel+np.eye(len(ctrl))*.035,move)
    alpha=np.asarray(soft.crop(bounds),dtype=float)/255
    yy,xx=np.mgrid[y0:y1,x0:x1];dx=np.zeros_like(alpha);dy=np.zeros_like(alpha)
    # Chunk by rows to bound temporary RAM.
    for start in range(0,len(yy),16):
        stop=min(len(yy),start+16)
        coords=(np.stack((xx[start:stop],yy[start:stop]),axis=-1)-center)/width
        d=coords[:,:,None,:]-ctrl
        field=np.exp(-np.sum(d*d,axis=-1)/(2*sigma*sigma))@weights
        dx[start:stop]=field[:,:,0]*alpha[start:stop];dy[start:stop]=field[:,:,1]*alpha[start:stop]
    if np.max(np.hypot(dx,dy))>.20*width:raise ValueError("Warp exceeds displacement budget.")
    px=xx+dx;py=yy+dy
    if min(px.min(),py.min())<0 or px.max()>w-1 or py.max()>h-1:raise ValueError("Warp leaves image.")
    pxy,pxx=np.gradient(px);pyy,pyx=np.gradient(py)
    det=pxx*pyy-pxy*pyx
    if det.min()<.35 or det.max()>2.5:raise ValueError("Warp risks folding or extreme stretching.")
    # Bilinear inverse sample; all outside-mask pixels remain byte identical.
    src=np.asarray(image.convert("RGB"))
    ix=np.floor(px).astype(int);iy=np.floor(py).astype(int);jx=np.minimum(ix+1,w-1);jy=np.minimum(iy+1,h-1)
    fx=(px-ix)[...,None];fy=(py-iy)[...,None]
    sample=(src[iy,ix]*(1-fx)+src[iy,jx]*fx)*(1-fy)+(src[jy,ix]*(1-fx)+src[jy,jx]*fx)*fy
    arr=np.array(src,copy=True);region=arr[y0:y1,x0:x1];ok=alpha>0
    region[ok]=np.rint(sample[ok]).clip(0,255).astype(np.uint8)
    return Image.fromarray(arr),soft,{"max_displacement_px":float(np.max(np.hypot(dx,dy))),"min_jacobian":float(det.min()),"max_jacobian":float(det.max())}

def accept(before,after,changed):
    if not before or before.keys()!=after.keys() or not changed:return False
    # Every changed face improves substantially, and every other face stays stable.
    for i,a in before.items():
        b=after[i]
        if a["features"].keys()!=b["features"].keys():return False
        values=[a["rms"],b["rms"],*a["features"].values(),*b["features"].values()]
        if not all(math.isfinite(v) and v>=0 for v in values):return False
        if i in changed and not (b["rms"]<=a["rms"]-.006 and b["rms"]<=.93*a["rms"]):return False
        if i not in changed and b["rms"]>a["rms"]+.008:return False
        if any(b["features"][k]>v+.015 for k,v in a["features"].items()):return False
    return True

def find_runtime(root):
    """Prefer existing Makeup environment; use local model/MediaPipe fallback."""
    root=Path(root)
    from .correction import locate
    try:
        repo=locate(root)
        return repo/".venv/Scripts/python.exe",repo,repo/"models/face_landmarker.task"
    except FileNotFoundError:
        pass
    dirs=[root/"understudy",root/"backstage",root/"makeup",root/"makeup_department",root/"makeup-department",root/"rehearsal"]
    model_paths=[p/"models/face_landmarker.task" for p in dirs]
    if os.environ.get("UNDERSTUDY_FACE_MODEL"):model_paths.insert(0,Path(os.environ["UNDERSTUDY_FACE_MODEL"]))
    model=next((p for p in model_paths if p.is_file()),None)
    if model is None:raise FileNotFoundError("Existing face_landmarker.task not found; Likeness Lock needs the local Makeup model.")
    pythons=[Path(sys.executable),*[p/".venv/Scripts/python.exe" for p in dirs],root/"rehearsal/.training_venv/Scripts/python.exe"]
    if os.environ.get("UNDERSTUDY_FACE_PYTHON"):pythons.insert(0,Path(os.environ["UNDERSTUDY_FACE_PYTHON"]))
    for python in dict.fromkeys(pythons):
        if not python.is_file():continue
        try:
            check=subprocess.run([str(python),"-B","-c","import importlib.util; assert all(importlib.util.find_spec(x) for x in ('mediapipe','numpy','PIL'))"],capture_output=True,timeout=10,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            if check.returncode==0:return python,None,model
        except (OSError,subprocess.TimeoutExpired):continue
    raise FileNotFoundError("Existing MediaPipe Python environment not found; no software downloaded.")

def local_mapper(runtime,source,cancel,*,portrait29=False):
    """Use existing local Python and model, no dependency downloads."""
    python,makeup,model=runtime
    def call(candidate,out):
        args=[str(python),"-B",str(Path(__file__).with_name("landmark_worker.py")),
              "--model",str(model),"--source",str(source),"--out",str(out)]
        if candidate is not None:args.extend(("--base",str(candidate)))
        elif portrait29:args.append("--portrait29")
        if makeup is not None:args.extend(("--root",str(makeup)))
        with (out.parent/(out.name+".log")).open("wb") as log:
            process=subprocess.Popen(args,cwd=makeup or out.parent,stdout=log,stderr=subprocess.STDOUT,
                env={**os.environ,"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1"},creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            try:
                deadline=time.monotonic()+180
                while process.poll() is None:
                    if cancel():raise InterruptedError("Cancelled during mapping.")
                    if time.monotonic()>deadline:raise TimeoutError("Landmark mapping timed out.")
                    time.sleep(.15)
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:process.wait(timeout=5)
                    except subprocess.TimeoutExpired:process.kill();process.wait()
            if process.returncode:raise RuntimeError("Local landmark mapping failed; see "+out.name+".log")
        return json.loads((out/("proposals.json" if candidate is not None else "face_map.json")).read_text("utf8"))
    return call

def lock(root,folder,raw,emit,cancel,enabled=True,mapper=None):
    if not enabled:return raw,{"status":"disabled"}
    folder=Path(folder);source=folder/"source.png";stage=folder/"likeness";stage.mkdir()
    report={"status":"skipped","note":"Positional human-face geometry, not identity verification."}
    try:
        if mapper is None:
            runtime=find_runtime(root)
            report["landmark_runtime"]={"python":str(runtime[0]),"model":str(runtime[2]),"makeup_repo":str(runtime[1]) if runtime[1] else None}
            mapper=local_mapper(runtime,source,cancel)
        emit("Likeness Lock · mapping original and candidate faces (CPU)",0,0)
        maps=stage/"before";data=mapper(raw,maps);report["before_proposals"]=data
        match=partial_pairs(data)
        if not match:return raw,{**report,"reason":"No unambiguous human-face pairing even after crop recovery; original retained for visual review."}
        aa,asz,sha=load_points(maps/"source",source);bb,bsz,shb=load_points(maps/"base",raw)
        if sha!=shb or len(aa)!=data["source_count"] or len(bb)!=data["base_count"] or abs((asz[0]/asz[1])/(bsz[0]/bsz[1])-1)>.02:raise ValueError("Landmark model, count or framing mismatch.")
        scaled=[p*np.asarray(bsz) for p in aa];cand=[p*np.asarray(bsz) for p in bb]
        prior={i:stats(scaled[i],cand[j]) for i,j in match.items()};report["before"]=prior
        with Image.open(raw) as im:original=im.convert("RGB")
        result=original.copy();used=Image.new("L",bsz,0);changed=set();logs=[]
        for i,j in match.items():
            if cancel():raise InterruptedError("Cancelled during likeness correction.")
            if prior[i]["rms"]<.025:continue
            protected=used.copy();draw=ImageDraw.Draw(protected)
            for k,pts in enumerate(scaled):
                if k!=i:draw.polygon([tuple(p) for p in pts[OVAL]],fill=255)
            for k,pts in enumerate(cand):
                if k!=j:draw.polygon([tuple(p) for p in pts[OVAL]],fill=255)
            try:
                emit(f"Likeness Lock · face {i+1} of {len(match)}",i,len(match))
                try:
                    patch,mask,info=warp_face(result,scaled[i],cand[j],protected)
                except ValueError as first:
                    if "Essential feature is outside protected interior" not in str(first):raise
                    attempts=[]
                    for feature,error in sorted(prior[i]["features"].items(),key=lambda item:-item[1]):
                        if error<.035:continue
                        try:
                            patch,mask,info=warp_face(result,scaled[i],cand[j],protected,feature=feature)
                            if not ImageChops.difference(result,patch).getbbox():
                                raise ValueError("Feature produced no pixel changes.")
                            info.update(feature=feature,feature_attempts=attempts,whole_face_rejected=str(first))
                            break
                        except ValueError as exc:
                            attempts.append({"feature":feature,"reason":str(exc)})
                    else:
                        raise ValueError(str(first)+" Local attempts: "+str(attempts)) from first
                if ImageChops.multiply(mask,protected).getbbox():raise ValueError("Protected pixels overlap.")
                if ImageChops.difference(result,patch).getbbox() is None:continue
                outside=mask.point(lambda p:0 if p else 255)
                if Image.composite(ImageChops.difference(result,patch),Image.new("RGB",bsz),outside).getbbox():raise ValueError("Outside mask changed.")
                result=patch;used=ImageChops.lighter(used,mask);changed.add(i);logs.append({"face":i+1,"status":"warped",**info})
            except ValueError as e:logs.append({"face":i+1,"status":"skipped","reason":str(e)})
        report["patches"]=logs
        if not changed:return raw,{**report,"status":"review_required" if len(match)!=len(aa) else "not_applied","reason":f"{len(match)} of {len(aa)} original faces matched; no safe or necessary warp. Review original."}
        path=stage/"proposed.png";result.save(path);used.save(stage/"mask.png")
        emit("Likeness Lock · checking all faces again",0,0)
        after_dir=stage/"after";after_data=mapper(path,after_dir);after_match=partial_pairs(after_data)
        report["after_proposals"]=after_data
        if not match.keys()<=after_match.keys():return raw,{**report,"status":"rejected","reason":"Face pairing changed after correction."}
        sa,ss,sh1=load_points(after_dir/"source",source);cb,cs,sh2=load_points(after_dir/"base",path)
        if sh1!=sha or sh2!=sha or ss!=asz or cs!=bsz or len(sa)!=len(aa) or len(cb)!=after_data["base_count"] or any(not np.allclose(x,y,atol=.001,rtol=0) for x,y in zip(sa,aa)):
            raise ValueError("Source mapping changed on recheck.")
        after={i:stats(scaled[i],cb[j]*np.asarray(bsz)) for i,j in after_match.items() if i in match};report["after"]=after
        ink=float((np.asarray(result.convert("L"))<128).mean())
        if not .005<ink<.995 or not accept(prior,after,changed):return raw,{**report,"status":"rejected","reason":"Geometry did not improve safely; original retained."}
        return path,{**report,"status":"accepted" if len(after_match)==len(aa) else "partial_review","corrected_faces":len(changed),"matched_faces":len(after_match),"source_faces":len(aa)}
    except Exception as e:
        if cancel() or isinstance(e,InterruptedError):raise
        return raw,{**report,"reason":str(e)}


def prepare_guide(root,folder,source,emit,cancel):
    folder=Path(folder);path=folder/"source.png"
    try:
        emit("Photography First · mapping original faces before generation",0,0)
        runtime=find_runtime(root);mapper=local_mapper(runtime,path,cancel)
        dest=folder/"source-geometry";meta=mapper(None,dest)
        points,size,sha=load_points(dest,path)
        if not points:return None,{"status":"no_faces","source_count":0,"note":"No human faces found; normal Icon generation."}
        with Image.open(dest/"stencil.png") as im:
            guide=im.convert("RGB")
        if guide.size!=source.size or guide.convert("L").getextrema()!=(0,255):raise ValueError("Invalid facial contour guide.")
        guide.save(folder/"face-guide.png")
        return guide,{"status":"prepared","source_count":len(points),"guide":"face-guide.png","model_sha256":sha}
    except Exception as e:
        if cancel() or isinstance(e,InterruptedError):raise
        return None,{"status":"unavailable","reason":str(e)}
