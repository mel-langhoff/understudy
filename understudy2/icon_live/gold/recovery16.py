"""Recover pale ink ridges at several scales before the binary proof."""
import numpy as np
from PIL import Image,ImageFilter

def recover(im):
    gray=im.convert('L')
    a=np.asarray(gray,dtype=np.float32)
    u=min(2,max(.65,max(im.size)/640))
    def blur(r):
        return np.asarray(gray.filter(ImageFilter.GaussianBlur(r*u)),dtype=np.float32)
    fine,mid,far=blur(.52),blur(2.4),blur(10)
    # Favor narrow dark lines against paper. Broad shadows receive less gain.
    ridge=np.maximum(0,mid-fine-2)
    shadow=np.maximum(0,far-mid-4)
    gain=np.minimum(114,4.2*ridge+1.45*shadow)
    confidence=np.clip((a-48)/78,0,1)*np.clip((248-a)/28,0,1)
    tone=a-confidence*gain
    return Image.fromarray(np.clip(tone,0,255).astype('uint8')).convert('RGB')

def finish(im,threshold=128):
    from .quality15 import finish as clean
    return clean(recover(im),threshold,light=True)
