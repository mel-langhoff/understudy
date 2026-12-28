"""Use pre-existing local U2-Net ONNX model only; never use rembg download logic."""
from pathlib import Path
import os
import numpy as np
from PIL import Image,ImageOps,ImageFilter

def locate(root):
    root=Path(root);dirs=[]
    for name in ('U2NET_HOME','XDG_DATA_HOME','USERPROFILE','HOME','LOCALAPPDATA','APPDATA'):
        if os.environ.get(name):
            p=Path(os.environ[name]);dirs += [p,p/'.u2net']
    dirs += [Path.home()/'.u2net', Path.home()/'.fourth_wall/models']
    dirs += [root/p for p in ('understudy/models','understudy/.u2net','backstage/models','makeup_department/models','ComfyUI_windows_portable/ComfyUI/models/rembg')]
    dirs.insert(0, Path.home()/".rembg/models/u2net")
    for d in dirs:
        p=d/'u2net.onnx'
        if p.is_file():return p
    raise FileNotFoundError("Existing u2net.onnx not found. Select a transparent PNG cutout or turn off Remove background. No model downloaded.")

def predict(photo,model):
    import onnxruntime as ort
    opts=ort.SessionOptions();opts.intra_op_num_threads=min(4,os.cpu_count() or 1)
    opts.log_severity_level=3
    session=ort.InferenceSession(str(model),sess_options=opts,providers=['CPUExecutionProvider'])
    data=np.asarray(photo.resize((320,320),Image.Resampling.LANCZOS),dtype=np.float32)/255
    data/=max(float(data.max()),1e-6)
    data=(data-np.float32([.485,.456,.406]))/np.float32([.229,.224,.225])
    raw=np.asarray(session.run(None,{session.get_inputs()[0].name:np.ascontiguousarray(data.transpose(2,0,1)[None])})[0])
    if raw.shape!=(1,1,320,320) or not np.isfinite(raw).all():raise ValueError("Unexpected U²-Net output.")
    a=raw[0,0];lo,hi=float(a.min()),float(a.max())
    if hi-lo<1e-6:raise ValueError("U²-Net did not identify a subject.")
    return Image.fromarray(np.uint8(np.clip((a-lo)/(hi-lo),0,1)*255)).resize(photo.size,Image.Resampling.LANCZOS)

def isolate(path,photo,root,*,predict_fn=predict,locate_fn=locate):
    with Image.open(path) as im:
        rgba=ImageOps.exif_transpose(im).convert("RGBA")
    alpha=rgba.getchannel("A")
    if alpha.getextrema()[0]<250:
        matte=alpha;method="existing transparency"
    else:
        model=locate_fn(root)
        matte=predict_fn(photo,model);method="local U2-Net CPU"
    if matte.size!=photo.size:raise ValueError("Foreground mask dimensions differ")
    if matte.mode!="L":matte=matte.convert("L")
    coverage=sum(matte.histogram()[100:])/(photo.width*photo.height)
    if not .03<=coverage<=.97:raise ValueError("Foreground coverage implausible. No GPU job submitted; use a transparent cutout or disable background removal.")
    # Retain soft boundary and a small margin around hair, but force weak
    # background prediction to white. No crop or geometric shift.
    if method=="existing transparency":
        # The original was already flattened onto white; do not apply alpha twice.
        cutout=photo.copy()
    else:
        matte=matte.point(lambda v:0 if v<65 else 255 if v>185 else round((v-65)*255/120))
        matte=matte.filter(ImageFilter.MaxFilter(3))
        cutout=Image.composite(photo,Image.new("RGB",photo.size,"white"),matte)
    return cutout,matte,{"status":"applied","method":method,"coverage":coverage}
