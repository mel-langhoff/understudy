"""Offline face geometry, adapted from Backstage/face_map.py and face_contours.py."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import shutil
import tempfile

from PIL import Image, ImageDraw, ImageOps

# Original Biggie contour definitions, extended with the full oval.
JAW = [234,93,132,58,172,136,150,149,176,148,152,377,400,378,379,365,397,288,361,323,454]
RIGHT_EYE = [33,246,161,160,159,158,157,173,133,155,154,153,145,144,163,7,33]
LEFT_EYE = [263,466,388,387,386,385,384,398,362,382,381,380,374,373,390,249,263]
RIGHT_BROW = [70,63,105,66,107]
LEFT_BROW = [336,296,334,293,300]
NOSE = [98,97,2,326,327]
LIPS = [61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146,61]
MOUTH = [78,191,80,81,82,13,312,311,310,415,308]
OVAL = [10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109,10]
FEATURES = {
    "face_oval": (OVAL, True), "jaw": (JAW, False),
    "right_eye": (RIGHT_EYE, True), "left_eye": (LEFT_EYE, True),
    "right_brow": (RIGHT_BROW, False), "left_brow": (LEFT_BROW, False),
    "nose": (NOSE, False), "lips": (LIPS, True), "mouth_line": (MOUTH, False),
}
MAX_PIXELS = 24_000_000

@dataclass(frozen=True)
class Landmark:
    x: float
    y: float
    z: float

@dataclass(frozen=True)
class Face:
    points: tuple[Landmark, ...]
    crop_box: tuple[int, int, int, int]

@dataclass
class FaceMap:
    image: Image.Image
    faces: list[Face]
    model_sha256: str
    inference_size: tuple[int, int]
    source_name: str = ""

def load_image(path):
    with Image.open(path) as source:
        if source.width * source.height > MAX_PIXELS:
            raise ValueError("Image exceeds 24 megapixels; resize a copy before mapping.")
        frame = ImageOps.exif_transpose(source).convert("RGBA")
        paper = Image.new("RGBA", frame.size, "white")
        return Image.alpha_composite(paper, frame).convert("RGB")

def file_digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

def pixel(point, size):
    # Coordinates refer to original oriented image, not the inference thumbnail.
    return point.x * size[0], point.y * size[1]

def make_face(raw, size, padding=.25):
    if not 0 <= padding <= 1:
        raise ValueError("Padding must be between 0 and 1")
    points = tuple(Landmark(float(p.x), float(p.y), float(p.z)) for p in raw)
    if len(points) != 478 or not all(math.isfinite(v) for p in points for v in (p.x,p.y,p.z)):
        raise ValueError("Expected 478 finite MediaPipe landmarks.")
    w,h = size
    xy = [pixel(points[i], size) for i in OVAL]
    x0,y0 = min(p[0] for p in xy),min(p[1] for p in xy)
    x1,y1 = max(p[0] for p in xy),max(p[1] for p in xy)
    if x1 <= x0 or y1 <= y0:
        raise ValueError("Degenerate face bounds.")
    dx,dy = (x1-x0)*padding,(y1-y0)*padding
    box = (max(0,math.floor(x0-dx)),max(0,math.floor(y0-dy)),
           min(w,math.ceil(x1+dx)),min(h,math.ceil(y1+dy)))
    if box[2]<=box[0] or box[3]<=box[1]:
        raise ValueError("Face lies outside the image.")
    return Face(points,box)

def map_image(path, model_path, max_faces=10, confidence=.5, padding=.25, max_edge=2048):
    """Load local model only. No network, no GPU, no identity matching."""
    if not 1 <= max_faces <= 20 or not .1 <= confidence <= 1 or not 256 <= max_edge <= 8192:
        raise ValueError("Invalid detection settings.")
    model_path=Path(model_path)
    if not model_path.is_file():
        raise FileNotFoundError(f"Missing local model: {model_path}. See docs/MAKEUP-README.md.")
    image=load_image(path)
    inference=image.copy()
    inference.thumbnail((max_edge,max_edge), Image.Resampling.LANCZOS)
    import numpy as np
    import mediapipe as mp
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision
    options=vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(model_path), delegate=python.BaseOptions.Delegate.CPU),
        running_mode=vision.RunningMode.IMAGE, num_faces=max_faces,
        min_face_detection_confidence=confidence, min_face_presence_confidence=confidence,
    )
    sha=file_digest(model_path)
    with vision.FaceLandmarker.create_from_options(options) as detector:
        result=detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB,
                                       data=np.ascontiguousarray(inference)))
    if file_digest(model_path)!=sha:
        raise RuntimeError("Model changed during detection.")
    faces=[make_face(raw,image.size,padding) for raw in result.face_landmarks]
    # Stable reading order; identifiers are per image only.
    faces.sort(key=lambda f: (f.crop_box[0],f.crop_box[1]))
    return FaceMap(image,faces,sha,inference.size,Path(path).name)

def contour_points(face, indices, size, offset=(0,0)):
    return [(round(x-offset[0]),round(y-offset[1])) for x,y in
            (pixel(face.points[i],size) for i in indices)]

def feature_mask(face, feature, size):
    """Binary geometry mask in crop-local coordinates (not semantic segmentation)."""
    indices,filled=FEATURES[feature]
    x0,y0,x1,y1=face.crop_box
    mask=Image.new("L",(x1-x0,y1-y0),0)
    draw=ImageDraw.Draw(mask)
    points=contour_points(face,indices,size,(x0,y0))
    if filled:
        draw.polygon(points,fill=255)
    else:
        draw.line(points,fill=255,width=max(2,round(min(mask.size)*.025)),joint="curve")
    return mask

def render(result, mode="landmarks"):
    if mode not in {"landmarks","contours","guide","stencil"}:
        raise ValueError("Unknown preview mode")
    photo=mode in {"landmarks","contours"}
    image=result.image.copy() if photo else Image.new("RGB",result.image.size,"black" if mode=="guide" else "white")
    draw=ImageDraw.Draw(image)
    color="#ff4ea5" if photo else ("white" if mode=="guide" else "black")
    for n,face in enumerate(result.faces,1):
        scale=max(1,round(min(face.crop_box[2]-face.crop_box[0],face.crop_box[3]-face.crop_box[1])/180))
        if mode=="landmarks":
            for p in face.points:
                x,y=pixel(p,image.size)
                draw.ellipse((x-scale,y-scale,x+scale,y+scale),fill=color)
        else:
            for name,(indices,_) in FEATURES.items():
                if name=="face_oval":continue  # preserve original Biggie contour approach
                draw.line(contour_points(face,indices,image.size),fill=color,width=scale,joint="curve")
        if photo:
            draw.rectangle((face.crop_box[0],face.crop_box[1],face.crop_box[2]-1,face.crop_box[3]-1),outline="#f6cf79",width=scale)
            draw.text((face.crop_box[0]+3,face.crop_box[1]+3),str(n),fill="#f6cf79",stroke_width=1,stroke_fill="black")
    return image

def export(result, destination):
    """Create a self-contained new directory; never overwrite prior results."""
    destination=Path(destination).resolve()
    if destination.exists(): raise FileExistsError(f"Output already exists: {destination}")
    destination.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix=".makeup-",dir=destination.parent))
    try:
        result.image.save(temp/"source.png")
        for mode in ("landmarks","contours","guide","stencil"):
            render(result,mode).save(temp/f"{mode}.png")
        records=[]
        for n,face in enumerate(result.faces,1):
            name=f"face-{n:02d}"; folder=temp/name;folder.mkdir()
            result.image.crop(face.crop_box).save(folder/"crop.png")
            masks={}
            for feature in FEATURES:
                rel=f"{name}/{feature}.png"
                feature_mask(face,feature,result.image.size).save(temp/rel)
                masks[feature]=rel
            records.append({"face_id":name,"crop_box_xyxy":list(face.crop_box),
                            "crop":f"{name}/crop.png","masks":masks,
                            "landmarks":[{"index":i,"x":p.x,"y":p.y,"z":p.z,
                                          "pixel_x":pixel(p,result.image.size)[0],
                                          "pixel_y":pixel(p,result.image.size)[1]}
                                         for i,p in enumerate(face.points)]})
        report={"schema_version":1,"source_filename":result.source_name,"source":"source.png",
                "source_sha256":file_digest(temp/"source.png"),
                "image_size_wh":list(result.image.size),"inference_size_wh":list(result.inference_size),
                "coordinate_space":"EXIF-oriented source; normalized x/y, MediaPipe relative z; crop boxes half-open",
                "model_sha256":result.model_sha256,"face_count":len(records),"faces":records,
                "mask_type":"landmark-derived binary crop-local regions; not semantic segmentation",
                "feature_indices":{n:ids for n,(ids,_) in FEATURES.items()},
                "status":"ok" if records else "no_faces"}
        (temp/"face_map.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
        if destination.exists():raise FileExistsError(destination)
        temp.rename(destination)
    finally:
        if temp.exists():shutil.rmtree(temp)
    return destination


# Recovered Makeup v1 geometry / positional pairing.
import numpy as np
ANCHORS=[33,133,263,362,1,152,61,291,234,454]
def xy(face,size):
    return np.array([(p.x*size[0],p.y*size[1]) for p in face.points],dtype=float)

def fit_similarity(a,b):
    """Return positive-scale non-reflecting transform a -> b; row-vector convention."""
    a,b=np.asarray(a,float),np.asarray(b,float)
    if a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=2 or len(a)<3 or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("Invalid alignment points")
    ac,bc=a.mean(0),b.mean(0); x,y=a-ac,b-bc
    var=float((x*x).sum())
    if var<1e-8 or np.linalg.matrix_rank(x)<2 or np.linalg.matrix_rank(y)<2:raise ValueError("Degenerate alignment")
    u,s,vt=np.linalg.svd(x.T@y); fix=np.eye(2)
    if np.linalg.det(u@vt)<0:fix[-1,-1]=-1
    scale=float(np.sum(s*np.diag(fix))/var)
    if scale<=0 or not math.isfinite(scale):raise ValueError("Degenerate transform")
    m=scale*(u@fix@vt);t=bc-ac@m
    return m,t

def geometry(source,candidate,size_a,size_b):
    a,b=xy(source,size_a),xy(candidate,size_b)
    m,t=fit_similarity(b[ANCHORS],a[ANCHORS])
    fitted=b@m+t
    width=float(np.ptp(a[OVAL,0]))
    if width<2:raise ValueError("Face too small for reliable geometry")
    distances=np.linalg.norm(fitted-a,axis=1)/width
    metrics={n:round(float(np.sqrt(np.mean(distances[list(set(ids))]**2))),5)
             for n,(ids,_) in FEATURES.items()}
    rms=round(float(np.sqrt(np.mean(distances[np.unique(np.concatenate([v[0] for v in FEATURES.values()]))]**2))),5)
    return {"geometry_rms_face_width":rms,"feature_rms_face_width":metrics,
            "heuristic_status":"review" if rms>.08 or max(metrics.values())>.12 else "within_heuristic",
            "candidate_to_source":{"matrix":m.tolist(),"translation":t.tolist()}}

def normalized_box(face,size):
    w,h=size; x0,y0,x1,y1=face.crop_box
    return np.array([x0/w,y0/h,x1/w,y1/h])

def positional_pairs(a,b):
    """Conservative mutual-nearest spatial pairing; ambiguous cases remain unmatched."""
    aa=[normalized_box(f,a.image.size) for f in a.faces]
    bb=[normalized_box(f,b.image.size) for f in b.faces]
    if not aa or not bb:return []
    cost=np.full((len(aa),len(bb)),np.inf)
    for i,x in enumerate(aa):
        for j,y in enumerate(bb):
            cx=(x[:2]+x[2:])/2;cy=(y[:2]+y[2:])/2
            distance=float(np.linalg.norm(cx-cy))
            size_ratio=float(np.sqrt(np.prod(y[2:]-y[:2])/np.prod(x[2:]-x[:2])))
            if distance<=.18 and .45<=size_ratio<=2.2:
                cost[i,j]=distance+.08*abs(math.log(size_ratio))
    pairs=[]
    for i,row in enumerate(cost):
        j=int(np.argmin(row))
        if not np.isfinite(row[j]) or int(np.argmin(cost[:,j]))!=i:continue
        # Don't guess when two faces have nearly equal positional cost.
        if len(row)>1 and np.sort(row)[1]-row[j]<.035:continue
        if len(aa)>1 and np.sort(cost[:,j])[1]-row[j]<.035:continue
        pairs.append((i,j))
    return pairs

