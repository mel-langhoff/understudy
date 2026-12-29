"""Offline U²-Net foreground masks using an existing local rembg model."""
import os
from pathlib import Path
import numpy as np
from PIL import Image


def locate():
    """Reuse the rembg cache or a model in either sibling project."""
    root=Path(__file__).resolve().parents[2]
    dirs=[]
    for key in ('U2NET_HOME','XDG_DATA_HOME','USERPROFILE','HOME','LOCALAPPDATA','APPDATA'):
        value=os.environ.get(key)
        if value:
            base=Path(value).expanduser()
            dirs.extend([base,base/'.u2net'])
    dirs.extend([Path.home()/'.u2net',
                 Path.home()/'.fourth_wall'/'models',
                 root/'models',root.parent/'understudy'/'models',
                 root.parent/'understudy'/'.u2net',
                 root.parent/'backstage'/'models'])
    for directory in dirs:
        model=directory/'u2net.onnx'
        if model.is_file():
            return model
    raise FileNotFoundError(
        'Existing u2net.onnx not found. Set U2NET_HOME to the folder containing '
        'Understudy’s U²-Net model, or uncheck Remove background. No model was downloaded.')


def foreground(rgb,model=None):
    """Run the standard U2Net 320-square ImageNet-normalized input locally."""
    import onnxruntime as ort
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=min(4,os.cpu_count() or 1)
    opts.log_severity_level=3
    session=ort.InferenceSession(str(model or locate()),sess_options=opts,
                                 providers=['CPUExecutionProvider'])
    im=Image.fromarray(rgb).resize((320,320),Image.Resampling.LANCZOS)
    data=np.asarray(im,dtype=np.float32)
    data/=max(float(data.max()),1.)
    data=(data-np.float32([.485,.456,.406]))/np.float32([.229,.224,.225])
    inp=np.ascontiguousarray(data.transpose(2,0,1)[None])
    raw=np.asarray(session.run(None,{session.get_inputs()[0].name:inp})[0])
    if raw.shape!=(1,1,320,320) or not np.isfinite(raw).all():
        raise ValueError('Unexpected U²-Net output. Check the local u2net.onnx model.')
    raw=raw[0,0]
    lo,hi=float(raw.min()),float(raw.max())
    if hi-lo<1e-6:
        raise ValueError('Background removal could not isolate a subject. Uncheck Remove background to continue.')
    mask=np.uint8(np.clip((raw-lo)/(hi-lo),0,1)*255)
    # Resample the mask only; never crop or rescale the original composition.
    return np.asarray(Image.fromarray(mask).resize((rgb.shape[1],rgb.shape[0]),Image.Resampling.LANCZOS))


def isolate(src,rgb,threshold=128):
    """Preserve original transparency and return a registered white cutout."""
    mask=(foreground(rgb)>=threshold)&(np.asarray(src.getchannel('A'))>64)
    if not mask.any():
        raise ValueError('Background removal found no usable subject. Uncheck Remove background to continue.')
    cutout=np.full_like(rgb,255)
    cutout[mask]=rgb[mask]
    return cutout,mask

def prepare(source, enabled, mask_fn=foreground):
    """Keep the original framing; reject empty or nearly-full masks."""
    if not enabled:
        return source.copy(), {"status":"disabled"}
    try:
        a=np.asarray(source.convert("RGB"))
        mask=np.asarray(mask_fn(a))
        if mask.shape!=a.shape[:2]:raise ValueError("Mask dimensions differ.")
        keep=mask>=100
        coverage=float(keep.mean())
        if not .03<=coverage<=.96:raise ValueError("Foreground coverage is implausible.")
        out=np.full_like(a,255);out[keep]=a[keep]
        return Image.fromarray(out),{"status":"applied","coverage":coverage,"note":"Foreground estimate; review every subject in prepared image."}
    except Exception as e:
        return source.copy(),{"status":"skipped","reason":str(e)}
