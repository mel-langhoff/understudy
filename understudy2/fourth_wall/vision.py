"""CPU-only ONNX inference. SAM coordinates are relative to the 1024-square encoder."""
from pathlib import Path
import hashlib
import os
import numpy as np
import cv2

WEIGHTS = {
 'depth-small.onnx': ('onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx', 'afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c'),
 'encoder.onnx': ('akiyamanx/sam2.1-hiera-tiny-onnx/resolve/main/sam2.1_hiera_tiny.encoder.onnx','667384d1e686de6828b841ac8a24db0fafa2b3452494225f82eeedac56141230'),
 'decoder.onnx': ('akiyamanx/sam2.1-hiera-tiny-onnx/resolve/main/sam2.1_hiera_tiny.decoder.onnx','c40f5aa7d37b681cd500481a85d44839fd81c93dce1e86271a2c866470d22105')
}
CACHE=Path.home()/'.fourth_wall'/'models'


def locate(name):
    root=Path(__file__).resolve().parents[2]
    projects=root.parent
    for folder in [CACHE,root/'models',root,projects/'fourth_wall'/'models',projects/'fourth-wall'/'models',projects/'Fourth-Wall'/'models']:
        path=folder/name
        if path.is_file():
            with path.open('rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()==WEIGHTS[name][1]:
                    return path
    raise FileNotFoundError(f'{name} unavailable. Choose Cinematic stencil or install verified weights separately; no download attempted.')


def session(name):
    import onnxruntime as ort
    options=ort.SessionOptions()
    options.intra_op_num_threads=min(4,os.cpu_count() or 1)
    options.log_severity_level=3
    return ort.InferenceSession(str(locate(name)),options,providers=['CPUExecutionProvider'])


def tensor(rgb,w,h):
    a=cv2.resize(rgb,(w,h),interpolation=cv2.INTER_CUBIC).astype(np.float32)/255
    a=(a-np.float32([.485,.456,.406]))/np.float32([.229,.224,.225])
    return np.ascontiguousarray(a.transpose(2,0,1)[None])


def depth(rgb):
    h,w=rgb.shape[:2]
    scale=min(518/min(w,h),784/max(w,h))
    x=tensor(rgb,max(14,round(w*scale/14)*14),max(14,round(h*scale/14)*14))
    raw=session('depth-small.onnx').run(None,{'pixel_values':x})[0].squeeze()
    if raw.ndim!=2 or not np.isfinite(raw).all():
        raise ValueError('Invalid depth map')
    low,high=np.percentile(raw,[1,99])
    return cv2.resize(np.clip((raw-low)/max(high-low,1e-6),0,1).astype('float32'),(w,h))


class Segmenter:
    def __init__(self,rgb):
        enc=session('encoder.onnx')
        features=enc.run(None,{'image':tensor(rgb,1024,1024)})
        self.feeds=dict(zip([o.name for o in enc.get_outputs()],features))
        del enc
        self.decoder=session('decoder.onnx')

    def ask(self,xy):
        n=len(xy)
        args=dict(self.feeds,
            point_coords=np.float32(xy).reshape(n,1,2)*1024,
            point_labels=np.ones((n,1),'f'),
            mask_input=np.zeros((n,1,256,256),'f'),
            has_mask_input=np.zeros(n,'f'))
        return self.decoder.run(None,args)
